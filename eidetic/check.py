"""What would this role combine with, and how was that decided before? Reads only."""
import difflib
import itertools
import re
import time

from . import db, queries


class BadInput(Exception):
    pass


def find(conn, kind, text):
    """One person or role by id or exact name (any case)."""
    matches = db.rows(conn, queries.Q6_PERSON if kind == "person" else queries.Q6_ROLE, {"text": text})
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise BadInput(f"'{text}' matches several {kind}s; use an id: {', '.join(m['id'] for m in matches)}")
    names = {r["name"].lower(): r["name"] for r in db.rows(conn, queries.ALL_NAMES[kind])}
    close = [names[n] for n in difflib.get_close_matches(text.lower(), names, n=3)]
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise BadInput(f"No {kind} '{text}'.{hint}")


def check(conn, person_text, role_text, as_of, fixes=True):
    """fixes=True tries each fix in a transaction that is rolled back."""
    person, role = find(conn, "person", person_text), find(conn, "role", role_text)
    ask = {"person": person["id"], "role": role["id"], "asOf": as_of}
    risks = {}

    def entry(row):
        return risks.setdefault(row["risk"], {
            "risk": row["risk"], "name": row["name"], "why": row["why"], "severity": row["severity"],
            "toxic_role": False, "already_exists": False, "would_gain": [], "routes": []})

    for row in db.rows(conn, queries.Q2_TOXIC_ROLE, {"role": role["id"]}):
        risk = entry(row)
        risk["toxic_role"] = True
        risk["would_gain"] = [row["perm_a"], row["perm_b"]]
    for row in db.rows(conn, queries.Q1_RISKS, ask):
        risk = entry(row)
        risk["already_exists"] = risk["already_exists"] or row["already_exists"]
        if row["would_gain"] not in risk["would_gain"]:
            risk["would_gain"].append(row["would_gain"])
        risk["routes"].append({
            "already_has": row["already_has"], "route": row["route"], "since": row["existing_since"],
            "expires": row["existing_expires"],
            "decision": row["granted_by_decision"], "reason": row["existing_reason"],
            "conditions": row["existing_conditions"], "ids": row["route_ids"]})
    for risk in risks.values():
        risk["precedents"] = db.rows(conn, queries.Q4_PRECEDENTS,
                                     dict(ask, risk=risk["risk"], dept=person["dept"]))
        for past in risk["precedents"]:
            past["cites"].sort()  # collect() has no fixed order
            past["cited_by"].sort()

    if risks and fixes:
        add_fixes(conn, list(risks.values()), role, ask)
    climbs = escalation(conn, person["id"], as_of, role["id"]) if fixes else None
    holds = db.rows(conn, queries.Q3_HOLDS_ROLE, ask)
    owner = db.rows(conn, queries.Q5_OWNER, {"role": role["id"]})
    return {
        "person": person, "role": role, "as_of": as_of,
        "owner": owner[0] if owner else None,
        "holds_role": {"route": holds[0]["route"], "expires": holds[0]["expires"]} if holds else None,
        "risks": [risks[key] for key in sorted(risks)],
        "permissions": {p["id"]: {"name": p["name"], "system": p["system"]}
                        for p in db.rows(conn, queries.PERMISSIONS)},
        **({"escalation": climbs} if climbs and climbs["new"] else {}),
    }


def holdings(conn, as_of):
    """Who holds which roles and permissions on as_of, through any team."""
    return {r["person"]: (set(r["roles"]), set(r["perms"])) for r in db.rows(conn, queries.HOLDS, {"asOf": as_of})}


def whatif(conn, as_of, cuts=(), grants=(), probe=None, before=None, diff=True, joins=()):
    """Make the changes inside a transaction, measure what they do, then roll back: nothing is ever saved.

    joins: (a, team) a joins the team; made first, so a move (join, then cut the old team) never passes through the root.
    cuts: (kind, a, b) with kind member (a leaves team b), grant (a loses role b) or perm (role a loses permission b).
    grants: (holder, role) given for 30 days. Works on a read-only connection too: Relate lets a read-only
    transaction see its own changes and refuses to commit them, so a what-if can never be saved."""
    before = before or (holdings(conn, as_of) if diff else {})  # diff=False: only the probe matters, skip the company-wide holdings
    was = conn.autocommit
    conn.autocommit = False
    started = time.perf_counter()
    try:
        for a, b in joins:
            if db.rows(conn, queries.ADD_MEMBER, {"a": a, "b": b})[0]["n"] != 1:
                raise BadInput(f"Cannot put {a} in team {b}")
        for kind, a, b in cuts:
            if db.rows(conn, queries.CUT[kind], {"a": a, "b": b})[0]["n"] == 0:
                raise BadInput(f"Nothing to change: {kind} {a} -> {b}")
        for holder, role in grants:
            if db.rows(conn, queries.ADD_GRANT, {"a": holder, "b": role, "asOf": as_of})[0]["n"] != 1:
                raise BadInput(f"Cannot grant {role} to {holder}")
        after = holdings(conn, as_of) if diff else {}
        seen = probe(conn) if probe else None
    finally:
        conn.rollback()
        conn.autocommit = was
    ms = round((time.perf_counter() - started) * 1000, 2)
    empty = (set(), set())
    changed = lambda x, y: {p: (sorted(x[p][0] - y.get(p, empty)[0]), sorted(x[p][1] - y.get(p, empty)[1]))
                         for p in x if x[p][0] - y.get(p, empty)[0] or x[p][1] - y.get(p, empty)[1]}
    return {"lost": changed(before, after), "gained": changed(after, before), "probe": seen, "ms": ms, "rolled_back": True}


def add_fixes(conn, risks, role, ask):
    """For each risk, the single changes that would remove it, each tried in Relate and rolled back."""
    as_of = ask["asOf"]
    names = {p["id"]: p["name"] for p in db.rows(conn, queries.ALL_NAMES_IDS)}
    before = holdings(conn, as_of)
    still = lambda c: set(db.rows(c, queries.RISK_IDS, ask)[0]["risks"])

    def people(ids):
        shown = [names[i] for i in sorted(ids, key=lambda i: names[i])[:3]]
        more = len(ids) - len(shown)
        return ", ".join(shown) + (f" and {more} more" if more else "")

    def lose_text(lose, what, nobody):
        if not lose:
            return nobody
        return f"{len(lose)} {'person loses' if len(lose) == 1 else 'people lose'} {what}: {people(lose)}"

    tried = {}
    for risk in risks:
        # change the role itself only when it is risky by itself: otherwise that removes the very access requested
        keys = [("perm", role["id"], perm) for perm in risk["would_gain"]] if risk["toxic_role"] else []
        for route in risk["routes"]:
            ids = route["ids"]  # person, teams..., role, permission
            if len(ids) > 3:
                keys.append(("member", ids[0], ids[1]))
            keys += [("grant", ids[-3], ids[-2]), ("perm", ids[-2], ids[-1])]
        fixes = []
        for key in dict.fromkeys(keys):
            if key not in tried:
                tried[key] = whatif(conn, as_of, cuts=[key], probe=still, before=before)
            run = tried[key]
            kind, a, b = key
            label = role["name"] if a == role["id"] else names.get(a, a)
            if kind == "member":
                lost = sorted(run["lost"].get(a, ([], []))[0], key=names.get)
                fix = {"cut": [names[a], names[b]], "change": f"Take {names[a]} out of {names[b]}", "count": 1,
                       "effect": f"Only {names[a]}, who loses every role that comes through {names[b]}: "
                                 + ", ".join(names[r] for r in lost) if lost else
                                 f"Only {names[a]}, and nothing is lost: every role also comes through another team"}
            elif kind == "grant":
                lose = [p for p, (roles, _) in run["lost"].items() if b in roles]
                decision = next((r["decision"] for r in risk["routes"] if r["ids"][-3] == a and r["ids"][-2] == b and r["decision"]), None)
                fix = {"cut": [names[a], names[b]], "change": f"Take {names[b]} away from {names[a]}"
                       + (f" (granted by {decision})" if decision else ""), "count": len(lose),
                       "effect": lose_text(lose, names[b], f"Nobody loses {names[b]}: everyone who has it this way also has it another way")}
            else:
                lose = [p for p, (_, perms) in run["lost"].items() if b in perms]
                nobody = (f"Nobody holds {role['name']} today, so no one's access changes" if a == role["id"]
                          else f"Nobody loses {b}: everyone who has it this way also has it another way")
                fix = {"cut": [label, b], "change": f"Take {b} out of the {label} role", "count": len(lose),
                       "effect": lose_text(lose, b, nobody)}
            fixes.append(dict(fix, key=list(key), removes=risk["risk"] not in run["probe"],
                              proof={"ms": run["ms"], "rolled_back": True}))
        risk["fixes"] = sorted(fixes, key=lambda f: (not f["removes"], f["count"]))


# shortcut: only supplier and payment records are loaded, so "used both halves" covers RISK-01 alone;
# load journal, payroll or Okta logs to cover the other risks.
FAKE_SUPPLIER = "RISK-01"


def scan_rows(conn, as_of):
    return db.rows(conn, queries.SCAN, {"asOf": as_of})


def payment(conn, payment_id):
    """Who could have made this payment alone: everyone holding both halves of RISK-01 on the day it went out."""
    found = db.rows(conn, queries.PAYMENT, {"payment": payment_id})
    if not found:
        raise BadInput(f"No payment '{payment_id}'")
    pay = found[0]
    day = scan(conn, pay["paid_at"])
    pay["could"] = [c for c in day["conflicts"] if c["risk"] == FAKE_SUPPLIER]
    pay["permissions"] = day["permissions"]
    return pay


def scan(conn, as_of):
    """Everyone who already holds both halves of a forbidden pair."""
    found = {}
    for row in scan_rows(conn, as_of):
        hit = found.setdefault((row["person"], row["risk"]), {
            "person": {k: row[k] for k in ("name", "title", "dept")} | {"id": row["person"]},
            "risk": row["risk"], "name": row["risk_name"], "why": row["why"], "severity": row["severity"],
            "toxic_role": False, "already_exists": True, "would_gain": [], "routes": []})
        hit["routes"].append({"already_has": row["perm"], "route": row["route"], "ids": row["route_ids"], "decision": row["decision"],
                              "conditions": row["conditions"], "expires": row["expires"]})
    order = {"high": 0, "medium": 1}
    used = db.rows(conn, queries.SELF_PAID, {"asOf": as_of})
    for case in used:  # how they held both halves on the day of the first payment
        then = scan_rows(conn, case["payments"][0]["paid_at"])
        case["routes"] = [{"already_has": r["perm"], "route": r["route"], "decision": r["decision"],
                           "conditions": r["conditions"], "expires": r["expires"]} for r in then if r["person"] == case["person"] and r["risk"] == FAKE_SUPPLIER]
    return {"as_of": as_of, "used": used, "paid": db.rows(conn, queries.PAID_TOTAL, {"asOf": as_of})[0], "conflicts": sorted(found.values(), key=lambda h: (order.get(h["severity"], 2), h["person"]["name"])),
            "permissions": {p["id"]: {"name": p["name"], "system": p["system"]} for p in db.rows(conn, queries.PERMISSIONS)}}


def render(result):
    person, role = result["person"], result["role"]

    def named(ids):
        return ", ".join(f"{p} ({result['permissions'][p]['name']})" for p in ids)

    out = [f"Request: {person['name']} ({person['id']}, {person['dept']}) asks for {role['name']} ({role['id']})",
           f"As of: {result['as_of']}    Role owner: {result['owner']['name'] if result['owner'] else 'none'}"]
    held = result["holds_role"]
    if held:
        until = f"until {held['expires']}" if held["expires"] else "with no expiry"
        out += ["", f"ALREADY HAS THIS ROLE, {until}", "  Route: " + " -> ".join(held["route"])]

    for risk in result["risks"]:
        out += ["", f"RISK  {risk['risk']} {risk['name']}  ({risk['severity']})", f"      {risk['why']}"]
        if risk["already_exists"]:
            out.append("      ALREADY EXISTS: this person holds both halves today")
        if risk["toxic_role"]:
            out.append(f"      The role gives both halves by itself: {named(risk['would_gain'])}")
        else:
            label = "Role also gives" if risk["already_exists"] else "Would gain"
            out.append(f"      {label}: {named(risk['would_gain'])}")
        for route in risk["routes"]:
            out.append(f"      Already has: {named([route['already_has']])}")
            out.append("      Route: " + " -> ".join(route["route"]))
            if route["decision"]:
                out.append(f"      Granted by {route['decision']}: {route['reason']} "
                           f"({route['conditions']}; until {route['expires']})")
        if len(risk["routes"]) > 1:
            out.append(f"      Reached by {len(risk['routes'])} routes: check every one before removing anything.")
        out += ["", f"WAYS TO REMOVE {risk['risk']}"]
        for fix in risk["fixes"]:
            out.append(f"  {'removes it  ' if fix['removes'] else 'not enough  '}{fix['change']}")
            out.append(f"               {fix['effect']}")

        out += ["", f"PAST DECISIONS ON {risk['risk']}"]
        if not risk["precedents"]:
            out.append("  none recorded")
        for past in risk["precedents"]:
            tags = [text for flag, text in (("same_role", "same role"), ("same_team", "same team"),
                                            ("same_dept", "same department")) if past[flag]]
            links = ([f"cited {past['times_cited']}x"] if past["times_cited"] else []) + (
                [f"cites {', '.join(past['cites'])}"] if past["cites"] else [])
            out.append(f"  {past['decision']}  {past['outcome']}  {past['decided_at']}  {past['person']}, "
                       f"{past['role']}" + (f"  ({', '.join(tags)})" if tags else "")
                       + (f"  [{' | '.join(links)}]" if links else ""))
            out.append(f"      reason: {past['reason']}")
            if past["approver"]:
                out.append(f"      decided by: {past['approver']}")
            if past["conditions"]:
                out.append(f"      conditions: {past['conditions']}")
            if past["outcome"] == "approved":
                state = "still active until" if past["still_active"] else "expired on"
                out.append(f"      {state} {past['expires']}")
            if past["self_paid"]:
                out.append(f"      AFTERWARDS: {len(past['self_paid'])} payments to a supplier {past['person']} created, "
                           f"{sum(past['self_paid']):,} in all, the largest {max(past['self_paid']):,}")

    count = len(result["risks"])
    out += ["", f"Result: {count} risk{'' if count == 1 else 's'} found."
            + (" A person must decide." if count else "")]
    return "\n".join(out)


def profile(conn, query, params, runs=5):
    """How Relate ran a query: its plan in execution order with each step's measured work, and the median time."""
    cursor = conn.execute("PROFILE " + query, params)
    rows = cursor.fetchall()
    summary = cursor.consume()
    steps = []

    def walk(node):  # children run first
        for child in node.get("children") or []:
            walk(child)
        done = node.get("actual") or {}
        steps.append({"operator": node["operator"], "details": node["details"], "rows": done.get("rows"),
                      "db_hits": done.get("db_hits") or 0, "time_ms": done.get("time_ms") or 0,
                      "hops": done.get("hops") or 0, "walks": done.get("neighbor_walks") or 0})

    walk(summary.plan["root"])
    times = []
    for _ in range(runs):
        cursor = conn.execute(query, params)
        cursor.fetchall()
        times.append(cursor.consume().elapsed_ms)
    store = db.rows(conn, "MATCH (n) RETURN count(n) AS nodes")[0] | db.rows(conn, "MATCH ()-[r]->() RETURN count(r) AS rels")[0]
    nodes = db.rows(conn, "MATCH (n) RETURN n.id AS id, labels(n)[0] AS label")
    return {"steps": steps, "rows": len(rows), "nodes_list": nodes,
            "parse_ms": summary.parse_ms, "plan_ms": summary.plan_ms, "execute_ms": summary.execute_ms,
            "median_ms": sorted(times)[len(times) // 2], "runs": runs, "query": query.strip(), **store}


def cover(conn, person_text, role_text, as_of, prove=True):
    """Who else in the requester's division could take the role today with no forbidden pair.

    Found by one Cypher query, then each candidate is proved: grant the role inside a rolled-back transaction
    and scan that person for forbidden pairs."""
    person, role = find(conn, "person", person_text), find(conn, "role", role_text)
    found = db.rows(conn, queries.COVER, {"person": person["id"], "role": role["id"], "asOf": as_of})
    if prove:
        for c in found:
            run = whatif(conn, as_of, grants=[(c["id"], role["id"])],
                         probe=lambda k, i=c["id"]: db.rows(k, queries.SCAN_ONE, {"person": i, "asOf": as_of}), diff=False)
            new = [r for r in run["probe"] if role["id"] in r["route_ids"]]
            c["proof"] = {"conflicts": len(new), "existing": sorted({r["risk"] for r in run["probe"]} - {r["risk"] for r in new}),
                          "ms": run["ms"], "rolled_back": True}
        found.sort(key=lambda c: (c["proof"]["conflicts"], len(c["proof"]["existing"]), c["self_paid"], not c["same_team"], c["name"]))
    return {"person": person, "role": role, "as_of": as_of, "candidates": found}


def rehearse(conn, ask, cuts=(), grants=(), joins=()):
    """A what-if on the whole company: who loses or gains what, the request's risks, the company's conflicts,
    and every (person, risk) pair the change would create."""
    names = {p["id"]: p["name"] for p in db.rows(conn, queries.ALL_NAMES_IDS)}
    for kind, a, b in cuts:
        if kind not in queries.CUT:
            raise BadInput(f"Unknown change '{kind}'")
    def measure(c):
        pairs = sorted({(r["person"], r["risk"]) for r in db.rows(c, queries.SCAN, {"asOf": ask["asOf"]})})
        return {"risks": sorted(db.rows(c, queries.RISK_IDS, ask)[0]["risks"]), "conflicts": len(pairs), "pairs": pairs}
    now = measure(conn)
    run = whatif(conn, ask["asOf"], cuts=[tuple(c) for c in cuts], grants=[tuple(g) for g in grants], probe=measure,
                 joins=[tuple(j) for j in joins])
    who = lambda d: [{"id": p, "name": names.get(p, p), "roles": [names.get(r, r) for r in roles], "perms": perms}
                     for p, (roles, perms) in sorted(d.items(), key=lambda kv: names.get(kv[0], kv[0]))]
    fresh = [{"person": p, "name": names.get(p, p), "risk": k} for p, k in run["probe"]["pairs"] if (p, k) not in set(now["pairs"])]
    for side in (now, run["probe"]):
        side["pairs"] = [list(x) for x in side["pairs"]]
    return {"before": now, "after": run["probe"], "new": fresh, "lost": who(run["lost"]), "gained": who(run["gained"]),
            "ms": run["ms"], "rolled_back": True}


def route_keys(ids):
    """The links on one route that a cut could remove: ids are person, teams..., role, permission."""
    return ([("member", ids[0], ids[1])] if len(ids) > 3 else []) + [("grant", ids[-3], ids[-2]), ("perm", ids[-2], ids[-1])]


def change_text(key, names):
    kind, a, b = key
    return {"member": f"Take {names.get(a, a)} out of {names.get(b, b)}", "grant": f"Take {names.get(b, b)} away from {names.get(a, a)}",
            "perm": f"Take {b} out of the {names.get(a, a)} role"}[kind]


def plan(routes, role_perms, risk_perms, budget=200_000):
    """The cheapest set of cuts that clears every forbidden pair in the company, by branch and bound: fewest people who lose
    any role or permission, then fewest cuts. Pure Python on the routes, so tests can check it against brute force; Relate
    then scores the answer in a rolled-back transaction (solve). proved: the search finished inside the budget."""
    reach = {}  # (person, ("role"|"perm", id)) -> one frozenset of cuttable links per route
    for r in routes:
        ids = r["ids"]
        base = ([("member", ids[0], ids[1])] if len(ids) > 2 and not r["from_root"] else []) + [("grant", ids[-2], ids[-1])]
        reach.setdefault((r["person"], ("role", r["role"])), set()).add(frozenset(base))
        for x in role_perms.get(r["role"], ()):
            reach.setdefault((r["person"], ("perm", x)), set()).add(frozenset(base + [("perm", r["role"], x)]))
    reach = {k: sorted(v, key=sorted) for k, v in reach.items()}
    touches = {}
    for item, rs in reach.items():
        for ks in rs:
            for key in ks:
                touches.setdefault(key, set()).add(item)
    held = {}
    for person, (kind, x) in reach:
        if kind == "perm":
            held.setdefault(person, set()).add(x)
    conflicts = sorted((p, k, sorted(x for x in perms if x in held[p])) for p in held for k, perms in risk_perms.items()
                       if sum(x in held[p] for x in perms) >= 2)

    def alive(item, cut):
        return any(not ks & cut for ks in reach[item])

    def lost(cut):
        return {item[0] for key in cut for item in touches.get(key, ()) if not alive(item, cut)}

    best, nodes = {"cut": None, "score": None}, 0

    def search(cut):
        nonlocal nodes
        nodes += 1
        if nodes > budget:
            return
        gone = lost(cut)
        open_ = [(p, k, live) for p, k, xs in conflicts if len(live := [x for x in xs if alive((p, ("perm", x)), cut)]) >= 2]
        # clearing a conflict takes a permission from its holder, so each untouched holder costs one more person; conflicts
        # whose remaining links are all different need one cut each
        used, apart = set(), 0
        for p, k, xs in open_:
            links = {key for x in xs for ks in reach[(p, ("perm", x))] if not ks & cut for key in ks}
            if not links & used:
                apart, used = apart + 1, used | links
        if best["score"] and (len(gone | {c[0] for c in open_}), len(cut) + apart) >= best["score"]:
            return
        if not open_:
            best["cut"], best["score"] = sorted(cut), (len(gone), len(cut))
            return
        p, k, xs = min(open_, key=lambda c: len(c[2]))
        tried = set()
        for x in xs:  # all but one half must go: cut a link on a live route of each half in turn
            route = next(ks for ks in reach[(p, ("perm", x))] if not ks & cut)
            for key in sorted(route, key=lambda key: (len(lost(cut | {key})), key)):
                if key not in tried:
                    tried.add(key)
                    search(cut | {key})

    search(frozenset())
    return {"cuts": best["cut"] or [], "people": best["score"][0] if best["score"] else 0, "conflicts": len(conflicts),
            "nodes": min(nodes, budget), "proved": nodes <= budget}


def exact(conn, as_of, names, held):
    """plan() on today's routes, then the answer made inside a rolled-back Relate transaction and the company re-scanned."""
    started = time.perf_counter()
    found = plan(db.rows(conn, queries.ROUTES, {"asOf": as_of}), {r["role"]: r["perms"] for r in db.rows(conn, queries.ROLE_PERMS)},
                 {r["risk"]: r["perms"] for r in db.rows(conn, queries.RISK_PERMS)})
    cuts = [tuple(k) for k in found["cuts"]]
    lost = whatif(conn, as_of, cuts=cuts, before=held)["lost"] if cuts else {}
    after = whatif(conn, as_of, cuts=cuts, diff=False, probe=lambda c: len({(r["person"], r["risk"]) for r in scan_rows(c, as_of)}))["probe"] \
        if cuts else found["conflicts"]
    return {"cuts": [{"key": list(k), "change": change_text(k, names)} for k in cuts], "people": sorted(names.get(p, p) for p in lost),
            "conflicts_after": after, "nodes": found["nodes"], "proved": found["proved"], "ms": round((time.perf_counter() - started) * 1000, 1)}


def climb(conn, person, as_of):
    """Inside an open transaction: the person uses every graph-changing permission they hold on themself, round after round,
    until nothing new opens up. Returns the permissions used in each round; the caller rolls back."""
    rounds, done = [], set()
    for _ in range(6):
        held = set(db.rows(conn, queries.HELD_PERMS, {"p": person, "asOf": as_of})[0]["perms"])
        used = sorted(x for x in held if queries.META.get(x) and queries.META[x] not in done)
        if not used:
            break
        for act in sorted({queries.META[x] for x in used}):
            db.rows(conn, queries.ESCALATE[act], {"p": person, "asOf": as_of})
            done.add(act)
        rounds.append(used)
    return rounds


def escalation(conn, person, as_of, role=None):
    """What a person could reach by changing access themself (after being given `role`, for a request), rolled back.
    None when they hold no graph-changing permission; else the rounds and the forbidden pairs only that path reaches."""
    risk_ids = lambda: {r["risk"] for r in db.rows(conn, queries.SCAN_ONE, {"person": person, "asOf": as_of})}
    was = conn.autocommit
    conn.autocommit = False
    started = time.perf_counter()
    try:
        before = risk_ids()
        if role:
            db.rows(conn, queries.ADD_GRANT, {"a": person, "b": role, "asOf": as_of})
            before |= risk_ids()
        rounds = climb(conn, person, as_of)
        reached = risk_ids() if rounds else before
    finally:
        conn.rollback()
        conn.autocommit = was
    if not rounds:
        return None
    return {"rounds": rounds, "new": sorted(reached - before), "reached": sorted(reached), "rolled_back": True,
            "ms": round((time.perf_counter() - started) * 1000, 1)}


def escalations(conn, as_of):
    """Everyone holding a graph-changing permission, and the forbidden pairs they could hand themselves."""
    out = []
    for holder in db.rows(conn, queries.META_HOLDERS, {"meta": list(queries.META), "asOf": as_of}):
        found = escalation(conn, holder["id"], as_of)
        if found and found["new"]:
            out.append(dict(found, person=holder["id"], name=holder["name"]))
    return out


def solve(conn, as_of, ask=None, most=3, shown=5):
    """The sets of cuts that clear every forbidden pair (for one request, or everyone holding one today), ranked by
    how many people lose access, then by how many changes. Every set of up to `most` links on the routes is tried
    in a rolled-back transaction; a set that contains a smaller clearing set is skipped (cuts only take access away,
    and the final full re-scan of each answer checks that)."""
    names = {p["id"]: p["name"] for p in db.rows(conn, queries.ALL_NAMES_IDS)}
    started = time.perf_counter()
    if ask:
        found = check(conn, ask["person"], ask["role"], as_of, fixes=False)
        keys = [k for r in found["risks"] for k in ([("perm", ask["role"], p) for p in r["would_gain"]] if r["toxic_role"] else [])
                + [k for route in r["routes"] for k in route_keys(route["ids"])]]
        cleared = lambda c: not db.rows(c, queries.RISK_IDS, ask)[0]["risks"]
        before = {"risks": sorted(r["risk"] for r in found["risks"])}
    else:
        rows = scan_rows(conn, as_of)
        people = sorted({r["person"] for r in rows})
        keys = [k for r in rows for k in route_keys(r["route_ids"])]
        cleared = lambda c: not any(db.rows(c, queries.SCAN_ONE, {"person": p, "asOf": as_of}) for p in people)
        before = {"conflicts": len({(r["person"], r["risk"]) for r in rows})}
        best = exact(conn, as_of, names, holdings(conn, as_of))
        # cuts only remove links, so clearing a conflict needs a cut on one of its own links: conflicts that share
        # no link need one cut each, and more of them than `most` proves no set is small enough, before any search
        apart, used = 0, set()
        for pair in sorted({(r["person"], r["risk"]) for r in rows}):
            own = {k for r in rows if (r["person"], r["risk"]) == pair for k in route_keys(r["route_ids"])}
            if not own & used:
                apart, used = apart + 1, used | own
        if apart > most:
            return {"scope": "company", "as_of": as_of, "before": before, "links": len(set(keys)), "tried": 0, "most": most,
                    "found": 0, "answers": [], "apart": apart, "exact": best, "ms": round((time.perf_counter() - started) * 1000, 1)}
    keys = sorted(set(keys))
    sets, tried = [], 0
    for size in range(1, most + 1):
        for combo in itertools.combinations(keys, size):
            if any(set(s) <= set(combo) for s in sets):
                continue
            tried += 1
            if whatif(conn, as_of, cuts=combo, probe=cleared, diff=False)["probe"]:
                sets.append(combo)
    held = holdings(conn, as_of)
    answers = []
    for combo in sets:
        lost = whatif(conn, as_of, cuts=combo, before=held)["lost"]
        answers.append({"cuts": [{"key": list(k), "change": change_text(k, names)} for k in combo],
                        "people": sorted(names.get(p, p) for p in lost)})
    answers.sort(key=lambda a: (len(a["people"]), len(a["cuts"]), [c["key"] for c in a["cuts"]]))
    shown = answers[:shown]
    for a in shown:  # the whole company re-scanned with these cuts made: no forbidden pair left anywhere?
        a["conflicts_after"] = whatif(conn, as_of, cuts=[tuple(c["key"]) for c in a["cuts"]], diff=False,
                                      probe=lambda c: len({(r["person"], r["risk"]) for r in scan_rows(c, as_of)}))["probe"]
    return {"scope": "request" if ask else "company", "as_of": as_of, "before": before, "links": len(keys), "tried": tried,
            "most": most, "found": len(answers), "answers": shown, **({} if ask else {"exact": best}),
            "ms": round((time.perf_counter() - started) * 1000, 1)}


def replay(conn, as_of):
    """For every payment run by the person who set up its supplier: did that person hold both halves of the fake-supplier
    pair on the day? And which decisions rest on a tainted precedent, and how many conflicts stand on as_of."""
    out = []
    for case in db.rows(conn, queries.SELF_PAID, {"asOf": as_of}):
        for pay in case["payments"]:
            alone = any(r["risk"] == FAKE_SUPPLIER for r in db.rows(conn, queries.SCAN_ONE, {"person": case["person"], "asOf": pay["paid_at"]}))
            out.append(dict(pay, person=case["name"], vendor=case["vendor_name"], alone=alone))
    found = db.rows(conn, queries.TAINT, {"asOf": as_of})
    return {"payments": out, "tainted": sorted({t["source"] for t in found} | {d for t in found for c in t["chains"] for d in c}),
            "conflicts": len({(r["person"], r["risk"]) for r in scan_rows(conn, as_of)})}


def rewrite(conn, decision, as_of):
    """What if an approval had been denied? In one rolled-back transaction the decision becomes a denial and the grant
    it made disappears; then the year is replayed. Payments are recorded facts: the question is only whether one person
    could still have set up the supplier and released the payment alone."""
    found = db.rows(conn, "MATCH (d:Decision {id: $d}) RETURN d.outcome AS outcome, toString(d.decided_at) AS decided_at", {"d": decision})
    if not found or found[0]["outcome"] != "approved" or found[0]["decided_at"] > as_of:
        raise BadInput(f"{decision} is not an approval made on or before {as_of}")
    before = replay(conn, as_of)
    run = whatif(conn, as_of, cuts=[("decision", decision, "")], probe=lambda c: replay(c, as_of), diff=False)
    after = run["probe"]
    stopped = [p for p, q in zip(before["payments"], after["payments"]) if p["alone"] and not q["alone"]]
    return {"decision": decision, "as_of": as_of, "before": before, "after": after, "stopped": stopped,
            "stopped_total": sum(p["amount"] for p in stopped), "untainted": [d for d in before["tainted"] if d not in after["tainted"]],
            "ms": run["ms"], "rolled_back": True}


def limit(conn, amount, as_of):
    """A second-approver line at `amount`: how many payments it would send to a second approver, how many of the
    payments people made to suppliers they set up it would have stopped for a second look, and any payer who sent three
    or more payments to one supplier in the 10% just under it. A pattern to look at, not proof of anything."""
    params = {"limit": int(amount), "asOf": as_of}
    for row in (out := db.rows(conn, queries.LIMIT_BUNCHED, params)):
        row["ids"].sort()
    return dict(db.rows(conn, queries.LIMIT_TOTALS, params)[0], limit=int(amount), as_of=as_of, bunched=out)


def trace(conn, decision, as_of):
    """One query from an approval that went wrong to everything that followed: who decided, the supplier the person
    set up, the payments to it while the approval was in force, and every later decision that relied on it."""
    started = time.perf_counter()
    found = db.rows(conn, queries.TRACE, {"decision": decision, "asOf": as_of})
    if not found:
        raise BadInput(f"{decision}: no approval followed by payments to a supplier the same person set up, on or before {as_of}")
    return dict(found[0], as_of=as_of, total=sum(p["amount"] for p in found[0]["payments"]), query=queries.TRACE.strip(),
                ms=round((time.perf_counter() - started) * 1000, 2))


def taint(conn, as_of):
    """Approvals whose grantee then paid a supplier they set up, and every later decision that relied on them."""
    return db.rows(conn, queries.TAINT, {"asOf": as_of})


def words(text):
    """What a person typed, as plain search words: quotes, brackets and AND/OR/NOT would be full-text syntax.
    A trailing * (prefix) or ~ (fuzzy) is kept; lower case keeps 'and' or 'not' a word, not an operator."""
    return " ".join(re.findall(r"\w+[*~]?", text.lower()))


def embed(text, dims=256):
    """A decision's text as a fixed vector, with no model and no key: each word and each three-letter piece of a word
    (so 'approver' and 'approval' overlap) is hashed (FNV-1a) to a position and a sign. api.js embed() is the same."""
    feats = []
    for w in re.findall(r"\w+", text.lower()):
        feats.append(w)
        padded = f"#{w}#"
        feats += [padded[i:i + 3] for i in range(len(padded) - 2)]
    v = [0.0] * dims
    for f in feats:
        h = 0x811C9DC5
        for byte in f.encode("utf-8"):
            h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
        v[h % dims] += 1.0 if (h >> 16) & 1 else -1.0
    norm = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / norm for x in v]


def set_embeddings(conn, only=None):
    """Store embed(reason + conditions) on every decision (only: just these ids)."""
    rows = [{"id": r["id"], "v": embed(r["text"])} for r in db.rows(conn, queries.DECISION_TEXT) if only is None or r["id"] in only]
    if rows:
        db.rows(conn, queries.SET_EMBEDDINGS, {"rows": rows})


def search(conn, text):
    q = words(text)
    return db.rows(conn, queries.SEARCH, {"q": q, "v": embed(text)}) if q else []


def timeline(conn):
    return {k: db.rows(conn, q) for k, q in (("grants", queries.TIMELINE_GRANTS), ("payments", queries.TIMELINE_PAYMENTS),
                                              ("decisions", queries.TIMELINE_DECISIONS), ("vendors", queries.TIMELINE_VENDORS))}
