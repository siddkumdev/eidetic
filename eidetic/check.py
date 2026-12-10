"""What would this role combine with, and how was that decided before? Reads only."""
import difflib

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


def check(conn, person_text, role_text, as_of):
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

    if risks:
        add_fixes(conn, list(risks.values()), role, as_of)
    holds = db.rows(conn, queries.Q3_HOLDS_ROLE, ask)
    owner = db.rows(conn, queries.Q5_OWNER, {"role": role["id"]})
    return {
        "person": person, "role": role, "as_of": as_of,
        "owner": owner[0] if owner else None,
        "holds_role": {"route": holds[0]["route"], "expires": holds[0]["expires"]} if holds else None,
        "risks": [risks[key] for key in sorted(risks)],
        "permissions": {p["id"]: {"name": p["name"], "system": p["system"]}
                        for p in db.rows(conn, queries.PERMISSIONS)},
    }


def add_fixes(conn, risks, role, as_of):
    """For each risk, the single changes that would remove it, and who else each one takes access from."""
    routes, names = {}, {}
    for row in db.rows(conn, queries.ALL_ROUTES, {"asOf": as_of}):
        routes.setdefault(row["person"], []).append(row["ids"])
        names.update(zip(row["ids"], row["names"]))
    gives = {}
    for row in db.rows(conn, queries.ROLE_GRANTS):
        gives.setdefault(row["role"], set()).add(row["perm"])
    names.update({p["id"]: p["name"] for p in db.rows(conn, queries.ALL_NAMES_IDS)})
    roots = {r["id"] for r in db.rows(conn, queries.ROOT_TEAMS)}

    def losers(cut):  # people for whom every route to what is cut runs through the cut
        out = []
        for person, held in routes.items():
            reach = [ids for ids in held if cut["reaches"](ids)]
            if reach and all(cut["through"](ids) for ids in reach):
                out.append(person)
        return out

    def lose_text(lose, what, nobody):
        if not lose:
            return nobody
        return f"{len(lose)} {'person loses' if len(lose) == 1 else 'people lose'} {what}: {people(lose)}"

    def people(ids):
        shown = [names[i] for i in sorted(ids, key=lambda i: names[i])[:3]]
        more = len(ids) - len(shown)
        return ", ".join(shown) + (f" and {more} more" if more else "")

    for risk in risks:
        fixes = {}
        if risk["toxic_role"]:
            for perm in risk["would_gain"]:
                lose = losers({"reaches": lambda ids, p=perm: p in gives.get(ids[-1], ()),
                               "through": lambda ids: ids[-1] == role["id"]})
                fixes[("perm", role["id"], perm)] = {"cut": [role["name"], perm],
                    "change": f"Take {perm} out of the {role['name']} role", "count": len(lose),
                    "effect": lose_text(lose, perm, f"Nobody holds {role['name']} today, so no one's access changes")}
        for route in risk["routes"]:
            ids = route["ids"]  # person, teams..., role, permission
            person, holder, via, perm = ids[0], ids[-3], ids[-2], ids[-1]
            if len(ids) > 3:
                team = ids[1]
                mine = routes.get(person, [])
                # roles every one of whose routes runs through this team; company-wide roles come back with any team
                lost = sorted({x[-1] for x in mine if all(len(y) > 2 and y[1] == team for y in mine if y[-1] == x[-1])
                               and not any(y[-2] in roots for y in mine if y[-1] == x[-1])}, key=names.get)
                fixes.setdefault(("member", person, team), {"cut": [names[person], names[team]],
                    "change": f"Take {names[person]} out of {names[team]}", "count": 1,
                    "effect": f"Only {names[person]}, who loses every role that comes through {names[team]}: "
                              + ", ".join(names[r] for r in lost) if lost else
                              f"Only {names[person]}, and nothing is lost: every role also comes through another team"})
            lose = losers({"reaches": lambda ids, v=via: ids[-1] == v, "through": lambda ids, h=holder: ids[-2] == h})
            granted = f" (granted by {route['decision']})" if route["decision"] else ""
            fixes.setdefault(("grant", holder, via), {"cut": [names[holder], names[via]],
                "change": f"Take {names[via]} away from {names[holder]}{granted}", "count": len(lose),
                "effect": lose_text(lose, names[via], f"Nobody loses {names[via]}: everyone who has it this way also has it another way")})
            lose = losers({"reaches": lambda ids, p=perm: p in gives.get(ids[-1], ()),
                           "through": lambda ids, v=via: ids[-1] == v})
            fixes.setdefault(("perm", via, perm), {"cut": [names[via], perm],
                "change": f"Take {perm} out of the {names[via]} role", "count": len(lose),
                "effect": lose_text(lose, perm, f"Nobody loses {perm}: everyone who has it this way also has it another way")})
        for key, fix in fixes.items():  # a change removes the conflict only if every route runs through it
            fix["removes"] = risk["toxic_role"] or all(_crosses(key, r["ids"]) for r in risk["routes"])
        risk["fixes"] = sorted(fixes.values(), key=lambda f: (not f["removes"], f["count"]))


def _crosses(key, ids):
    kind, a, b = key
    if kind == "member":
        return ids[0] == a and len(ids) > 3 and ids[1] == b
    if kind == "grant":
        return ids[-3] == a and ids[-2] == b
    return ids[-2] == a and ids[-1] == b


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
