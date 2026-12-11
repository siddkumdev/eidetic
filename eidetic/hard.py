"""The hard eval: forensic and what-if questions over the whole company, where reading files gets hard.

Each question has three answers:
- truth: plain Python over the generated rows (eidetic.generate), never the graph;
- graph: Eidetic's own functions on a fresh Relate store (taint, payment, scan, cover, rehearse);
- files / code: Claude, given the same CSV files and rules (eval/hard_prompt.md), as in `eidetic eval`.
"""
import copy
import json
import tempfile
import time
from pathlib import Path

from . import db
from .build import build
import itertools

from . import check as engine
from .check import cover, payment, rehearse, scan_rows, taint
from .decide import guard
from .generate import build_rows, conflicts, holdings, role_permissions, solve

OUT = db.ROOT / "eval" / "out" / "hard"
PROMPT = db.ROOT / "eval" / "hard_prompt.md"
RESULTS = db.ROOT / "eval" / "HARD.md"
TODAY = "2026-12-10"
SHAPES = {
    "taint": '{"tainted": [{"decision": "DEC-0000", "relied_on_by": ["DEC-0000"]}]}',
    "payment": '{"runner": "P-0000", "created_supplier": true, "both_halves": ["RISK-00"]}',
    "scan": '{"conflicts": [["P-0000", "RISK-00"]]}',
    "cover": '{"people": ["P-0000"]}',
    "cut": '{"lose": ["P-0000"], "risks_after": ["RISK-00"]}',
}
QUESTIONS = [
    {"id": "H01", "kind": "taint", "as_of": TODAY, "text":
        "Find every approved decision during which the person it was granted to ran a payment to a supplier that the "
        "same person created (paid on or after `decided_at` and on or before `expires`). For each such decision, list "
        "every later decision that relies on it through `cites`, directly or through a chain of other decisions."},
    *[{"id": f"H0{i}", "kind": "payment", "payment": pay, "text":
        f"Payment {pay}: who ran it (person id), did that person create the supplier it paid, and on the day it was "
        "paid, which risks did that person hold both halves of (through every role in force that day)?"}
      for i, pay in ((2, "PAY-0043"), (3, "PAY-0056"), (4, "PAY-0001"))],
    *[{"id": f"H0{i}", "kind": "scan", "as_of": day, "text":
        f"On {day}, list every person (id) who holds both permissions of a risk pair, with the risk id. Check all "
        "people. Count roles held directly, through every team above them, and through approved decisions in force."}
      for i, day in ((5, "2026-03-17"), (6, "2026-04-08"), (7, "2026-04-11"), (8, TODAY))],
    {"id": "H09", "kind": "cover", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": TODAY},
    {"id": "H10", "kind": "cover", "person": "P-0085", "role": "ROLE-CONTROLLER", "as_of": TODAY},
    {"id": "H11", "kind": "cut", "cut": ["grant", "T-003", "ROLE-VENDOR-ADMIN"], "lose": "FK01", "person": "P-0219",
     "role": "ROLE-PAY-APPROVER", "as_of": TODAY, "text":
        "Suppose team T-003 no longer held role ROLE-VENDOR-ADMIN (that grants.csv row removed)."},
    {"id": "H12", "kind": "cut", "cut": ["member", "P-0219", "T-004"], "lose": "FK01", "person": "P-0219",
     "role": "ROLE-PAY-APPROVER", "as_of": TODAY, "text":
        "Suppose person P-0219 were no longer a member of team T-004 (that memberships.csv row removed; if they "
        "were then in no team at all, they would belong to the top team T-001 instead)."},
    {"id": "H13", "kind": "cut", "cut": ["perm", "ROLE-VENDOR-ADMIN", "FK01"], "lose": "FK01", "person": "P-0219",
     "role": "ROLE-PAY-APPROVER", "as_of": TODAY, "text":
        "Suppose role ROLE-VENDOR-ADMIN no longer gave permission FK01 (that role_permissions.csv row removed)."},
]
for q in QUESTIONS:
    if q["kind"] == "cover":
        q["text"] = (
            f"On {q['as_of']}, {q['person']} asks for role {q['role']}. Find their division: the level-1 team above "
            "their teams. List every other person (id) in that division (a member of any team under it) who could be "
            "given the role instead without creating a new risk: not the requester, not the role's owner, not anyone "
            "who already holds the role, and nobody who already holds, through another role in force, a permission "
            "that forms a risk pair with a permission of this role. (If the role holds both halves of a pair by "
            "itself, nobody qualifies.)")
    if q["kind"] == "cut":
        q["text"] += (f" Nothing else changes. On {q['as_of']}: which people (ids) would no longer hold permission "
                      f"{q['lose']}, and which risks would {q['person']}'s request for {q['role']} raise then?")


def held_perms(data, person, as_of):
    permissions = role_permissions(data)
    return set().union(*(permissions.get(role, set()) for _, role in holdings(data, person, as_of)))


def truth(data, q):
    """The answer key, in plain Python over the rows."""
    if q["kind"] == "taint":
        made = {v["id"]: v["created_by"] for v in data["vendors"]}
        cites = {h["decision_id"]: set(filter(None, h["cites"].split(";"))) for h in data["history"] if h["decided_at"] <= q["as_of"]}
        out = []
        for h in data["history"]:
            if h["outcome"] != "approved" or h["decided_at"] > q["as_of"]:
                continue
            if any(p["run_by"] == h["person_id"] == made[p["vendor_id"]] and h["decided_at"] <= p["paid_at"] <= (h["expires"] or "9999")
                   and p["paid_at"] <= q["as_of"] for p in data["payments"]):
                later, grew = set(), True
                while grew:
                    found = {d for d, c in cites.items() if c & (later | {h["decision_id"]})} - later
                    later |= found
                    grew = bool(found)
                out.append({"decision": h["decision_id"], "relied_on_by": sorted(later)})
        return {"tainted": sorted(out, key=lambda x: x["decision"])}
    if q["kind"] == "payment":
        p = next(x for x in data["payments"] if x["id"] == q["payment"])
        made = next(v for v in data["vendors"] if v["id"] == p["vendor_id"])["created_by"]
        return {"runner": p["run_by"], "created_supplier": made == p["run_by"],
                "both_halves": sorted(k for who, k in conflicts(data, p["paid_at"]) if who == p["run_by"])}
    if q["kind"] == "scan":
        return {"conflicts": sorted([list(x) for x in conflicts(data, q["as_of"])])}
    if q["kind"] == "cover":
        parents = {t["id"]: t["parent_id"] for t in data["teams"]}
        level = {t["id"]: int(t["level"]) for t in data["teams"]}

        def above(team):
            while team:
                yield team
                team = parents[team]
        teams_of = {}
        for m in data["memberships"]:
            teams_of.setdefault(m["person_id"], set()).update(above(m["team_id"]))
        division = {t for t in teams_of[q["person"]] if level[t] == 1}
        permissions = role_permissions(data)
        gain = permissions[q["role"]]
        pairs = [{k["perm_a"], k["perm_b"]} for k in data["risks"]]
        if any(pair <= gain for pair in pairs):
            return {"people": []}
        owner = next(r["owner_id"] for r in data["roles"] if r["id"] == q["role"])
        out = []
        for person in sorted(teams_of):
            if person in (q["person"], owner) or not teams_of[person] & division:
                continue
            held = holdings(data, person, q["as_of"])
            if any(role == q["role"] for _, role in held):
                continue
            other = set().union(*(permissions[role] for _, role in held if role != q["role"]))
            if any(pair & gain and (pair - gain) & other for pair in pairs):
                continue
            out.append(person)
        return {"people": out}
    if q["kind"] == "cut":
        after = cut_rows(data, [q["cut"]])
        lose = sorted(p["id"] for p in data["people"] if q["lose"] in held_perms(data, p["id"], q["as_of"])
                      and q["lose"] not in held_perms(after, p["id"], q["as_of"]))
        return {"lose": lose, "risks_after": sorted(solve(after, q["person"], q["role"], q["as_of"]))}
    raise ValueError(q["kind"])


def cut_rows(data, keys):
    """The rows with some links removed: (member, person, team), (grant, holder, role) or (perm, role, permission)."""
    after = dict(data)
    for kind, a, b in keys:
        if kind == "grant":
            after["grants"] = [g for g in after["grants"] if (g["holder_id"], g["role_id"]) != (a, b)]
            after["history"] = [h for h in after["history"] if not (h["outcome"] == "approved" and (h["person_id"], h["role_id"]) == (a, b))]
        elif kind == "member":
            after["memberships"] = [m for m in after["memberships"] if (m["person_id"], m["team_id"]) != (a, b)]
            if not any(m["person_id"] == a for m in after["memberships"]):
                root = next(t["id"] for t in after["teams"] if not t["parent_id"])
                after["memberships"] = after["memberships"] + [{"person_id": a, "team_id": root}]
        elif kind == "perm":
            after["role_permissions"] = [r for r in after["role_permissions"] if (r["role_id"], r["permission_id"]) != (a, b)]
    return after


# --- Checks on the newer answers (Solve, ...): graph against a plain-Python key, not asked of Claude, so the
# 13-question eval above and its published results stay as they were. ---
CHECKS = [
    {"id": "S1", "kind": "solve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "as_of": TODAY},
    {"id": "S2", "kind": "solve", "person": "P-0085", "role": "ROLE-CONTROLLER", "as_of": TODAY},
    {"id": "S3", "kind": "solve", "person": "P-0062", "role": "ROLE-PAY-APPROVER", "as_of": TODAY},
    {"id": "S4", "kind": "solve", "person": "P-0064", "role": "ROLE-AP-SUPERUSER", "as_of": TODAY},
    {"id": "S5", "kind": "solve", "person": None, "as_of": TODAY},
    {"id": "S6", "kind": "solve", "person": None, "as_of": "2026-03-24"},
    {"id": "L1", "kind": "limit", "amount": 5000, "as_of": TODAY},
    {"id": "L2", "kind": "limit", "amount": 4700, "as_of": TODAY},
    {"id": "L3", "kind": "limit", "amount": 4500, "as_of": TODAY},
    {"id": "L4", "kind": "limit", "amount": 4400, "as_of": "2026-06-30"},
    {"id": "T1", "kind": "trace", "decision": "DEC-0001", "as_of": TODAY},
    {"id": "T2", "kind": "trace", "decision": "DEC-0001", "as_of": "2026-03-25"},
    {"id": "G1", "kind": "guard", "proposal": {"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave"}},
    {"id": "G2", "kind": "guard", "proposal": {"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave", "expires": "2026-12-28"}},
    {"id": "G3", "kind": "guard", "proposal": {"kind": "approve", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave", "expires": "2026-12-28", "conditions": "Second approver over 5000"}},
    {"id": "G4", "kind": "guard", "proposal": {"kind": "team_grant", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "team": "T-004"}},
    {"id": "G5", "kind": "guard", "proposal": {"kind": "approve", "person": "P-0099", "role": "ROLE-PAY-APPROVER", "approver": "P-0247", "reason": "Cover for Omar while on leave", "expires": "2026-12-28"}},
    {"id": "G6", "kind": "guard", "proposal": {"kind": "move", "person": "P-0219", "role": "ROLE-PAY-APPROVER", "team": "T-002"}},
    {"id": "R1", "kind": "rewrite", "decision": "DEC-0001", "as_of": TODAY},
    {"id": "R2", "kind": "rewrite", "decision": "DEC-0002", "as_of": TODAY},
    {"id": "R3", "kind": "rewrite", "decision": "DEC-0001", "as_of": "2026-04-01"},
]


def check_truth(data, q):
    if q["kind"] == "guard":
        p, as_of = q["proposal"], TODAY
        after = dict(data)
        if p["kind"] == "move":
            after["memberships"] = data["memberships"] + [{"person_id": p["person"], "team_id": p["team"]}]
        else:
            after["grants"] = data["grants"] + [{"holder_id": p["team"] if p["kind"] == "team_grant" else p["person"], "role_id": p["role"], "since": as_of, "expires": ""}]
        if p["kind"] == "approve":
            if not p.get("expires"):
                return {"verdict": "refused", "new": []}
            if any(who == p["person"] for who, _ in conflicts(after, as_of)) and not p.get("conditions"):
                return {"verdict": "refused", "new": []}
        new = sorted(set(conflicts(after, as_of)) - set(conflicts(data, as_of)))
        return {"verdict": "blocked" if new else "allowed", "new": [list(x) for x in new]}
    if q["kind"] == "trace":
        made = {v["id"]: v["created_by"] for v in data["vendors"]}
        h = next(x for x in data["history"] if x["decision_id"] == q["decision"])
        pays = sorted(p["id"] for p in data["payments"] if p["run_by"] == h["person_id"] == made[p["vendor_id"]]
                      and h["decided_at"] <= p["paid_at"] <= (h["expires"] or "9999") and p["paid_at"] <= q["as_of"])
        tainted = next((x["relied_on_by"] for x in truth(data, {"kind": "taint", "as_of": q["as_of"]})["tainted"] if x["decision"] == q["decision"]), [])
        return {"payments": pays, "followed": tainted}
    if q["kind"] == "limit":
        made = {v["id"]: v["created_by"] for v in data["vendors"]}
        pays = [p for p in data["payments"] if p["paid_at"] <= q["as_of"]]
        own = [p for p in pays if made[p["vendor_id"]] == p["run_by"]]
        near = [p for p in pays if q["amount"] * 0.9 <= p["amount"] < q["amount"]]
        groups = {}
        for p in near:
            groups.setdefault((p["run_by"], p["vendor_id"]), []).append(p["id"])
        return {"second_approvals": sum(p["amount"] >= q["amount"] for p in pays), "near": len(near),
                "own_caught": sum(p["amount"] >= q["amount"] for p in own),
                "own_caught_total": sum(p["amount"] for p in own if p["amount"] >= q["amount"]),
                "bunched": sorted(sorted(ids) for ids in groups.values() if len(ids) >= 3)}
    if q["kind"] == "rewrite":
        after = dict(data, history=[dict(h, outcome="denied") if h["decision_id"] == q["decision"] else h for h in data["history"]])
        made = {v["id"]: v["created_by"] for v in data["vendors"]}
        pairs = [{k["perm_a"], k["perm_b"]} for k in data["risks"] if k["id"] == "RISK-01"]
        alone = lambda d, p: any(pair <= held_perms(d, p["run_by"], p["paid_at"]) for pair in pairs)
        mine = [p for p in data["payments"] if made[p["vendor_id"]] == p["run_by"] and p["paid_at"] <= q["as_of"]]
        stopped = sorted(p["id"] for p in mine if alone(data, p) and not alone(after, p))
        tainted = lambda d: {x["decision"] for x in truth(d, {"kind": "taint", "as_of": q["as_of"]})["tainted"]} | {
            y for x in truth(d, {"kind": "taint", "as_of": q["as_of"]})["tainted"] for y in x["relied_on_by"]}
        return {"stopped": stopped, "untainted": sorted(tainted(data) - tainted(after)),
                "conflicts": [len(conflicts(data, q["as_of"])), len(conflicts(after, q["as_of"]))]}
    if q["kind"] == "solve":
        # every link that touches the people's holdings, a superset of the graph's route links: a link off every
        # route never helps, so the smallest clearing sets are the same
        permissions = role_permissions(data)
        in_pair = {p for k in data["risks"] for p in (k["perm_a"], k["perm_b"])}
        targets = [q["person"]] if q["person"] else sorted({p for p, _ in conflicts(data, q["as_of"])})
        keys = set()
        for person in targets:
            for path, role in holdings(data, person, q["as_of"]):
                if len(path) > 1:
                    keys.add(("member", person, path[1]))
                keys.add(("grant", path[-1], role))
                keys |= {("perm", role, x) for x in permissions.get(role, set()) & in_pair}
        if q["person"]:
            if any({k["perm_a"], k["perm_b"]} <= permissions[q["role"]] for k in data["risks"]):  # the role itself only when risky by itself
                keys |= {("perm", q["role"], x) for x in permissions[q["role"]] & in_pair}
            clear = lambda d: not solve(d, q["person"], q["role"], q["as_of"])
        else:
            pairs = [{k["perm_a"], k["perm_b"]} for k in data["risks"]]
            clear = lambda d: not any(pair <= held_perms(d, x, q["as_of"]) for x in targets for pair in pairs)
        keys, sets = sorted(keys), []
        for size in (1, 2, 3):
            for combo in itertools.combinations(keys, size):
                if not any(set(s) <= set(combo) for s in sets) and clear(cut_rows(data, combo)):
                    sets.append(combo)
        state = lambda d: {p["id"]: ({r for _, r in holdings(d, p["id"], q["as_of"])}, held_perms(d, p["id"], q["as_of"])) for p in data["people"]}
        now = state(data)
        def lost(combo):
            then = state(cut_rows(data, combo))
            return sum(1 for p in now if now[p][0] - then[p][0] or now[p][1] - then[p][1])
        scored = [(lost(s), len(s), s) for s in sets]
        best = min((n, size) for n, size, _ in scored)
        return {"people": best[0], "best": sorted(sorted(list(k) for k in s) for n, size, s in scored if (n, size) == best)}
    raise ValueError(q["kind"])


def check_graph(conn, q):
    if q["kind"] == "guard":
        r = guard(conn, q["proposal"], TODAY)
        return {"verdict": r["verdict"], "new": sorted([x["person"], x["risk"]] for x in r.get("new", []))}
    if q["kind"] == "trace":
        r = engine.trace(conn, q["decision"], q["as_of"])
        return {"payments": sorted(p["id"] for p in r["payments"]), "followed": sorted(f["id"] for f in r["followed"])}
    if q["kind"] == "limit":
        r = engine.limit(conn, q["amount"], q["as_of"])
        return {k: r[k] for k in ("second_approvals", "near", "own_caught", "own_caught_total")} | {"bunched": sorted(b["ids"] for b in r["bunched"])}
    if q["kind"] == "rewrite":
        r = engine.rewrite(conn, q["decision"], q["as_of"])
        return {"stopped": sorted(p["id"] for p in r["stopped"]), "untainted": r["untainted"],
                "conflicts": [r["before"]["conflicts"], r["after"]["conflicts"]]}
    if q["kind"] == "solve":
        s = engine.solve(conn, q["as_of"], {"person": q["person"], "role": q["role"], "asOf": q["as_of"]} if q["person"] else None)
        n, size = len(s["answers"][0]["people"]), len(s["answers"][0]["cuts"])
        best = [a for a in s["answers"] if (len(a["people"]), len(a["cuts"])) == (n, size)]
        assert all(a["conflicts_after"] == 0 for a in best if not q["person"]), "a company answer left a conflict"
        return {"people": n, "best": sorted(sorted(c["key"] for c in a["cuts"]) for a in best)}
    raise ValueError(q["kind"])


def check_answers():
    """Each check: the graph's answer, the plain-Python key's, and whether they agree."""
    data, out = build_rows(), {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        build(Path(tmp, "store"))
        conn = db.connect(Path(tmp, "store"), read_only=True)
        try:
            for q in CHECKS:
                got, want = check_graph(conn, q), check_truth(data, q)
                out[q["id"]] = {"graph": got, "truth": want, "right": got == want}
        finally:
            conn.close()
    return out


def graph(conn, q):
    """Eidetic's answer, from the graph."""
    if q["kind"] == "taint":
        return {"tainted": [{"decision": t["source"], "relied_on_by": sorted({d for c in t["chains"] for d in c} - {t["source"]})}
                            for t in taint(conn, q["as_of"])]}
    if q["kind"] == "payment":
        p = payment(conn, q["payment"])
        runner = db.rows(conn, "MATCH (:Payment {id: $id})-[:RUN_BY]->(p:Person) RETURN p.id AS id", {"id": q["payment"]})[0]["id"]
        return {"runner": runner, "created_supplier": p["created_by"] == p["run_by"],
                "both_halves": sorted(k["risk"] for k in p["could"] if k["person"]["id"] == runner)}
    if q["kind"] == "scan":
        return {"conflicts": sorted([[r["person"], r["risk"]] for r in {(r["person"], r["risk"]): r for r in scan_rows(conn, q["as_of"])}.values()])}
    if q["kind"] == "cover":
        found = cover(conn, q["person"], q["role"], q["as_of"])
        return {"people": sorted(c["id"] for c in found["candidates"] if c["proof"]["conflicts"] == 0)}
    if q["kind"] == "cut":
        r = rehearse(conn, {"person": q["person"], "role": q["role"], "asOf": q["as_of"]}, [q["cut"]])
        return {"lose": sorted(x["id"] for x in r["lost"] if q["lose"] in x["perms"]), "risks_after": r["after"]["risks"]}
    raise ValueError(q["kind"])


def canon(answer):
    """Order-free form for comparing answers: lists sorted, ids as given."""
    if isinstance(answer, dict):
        return {k: canon(v) for k, v in sorted(answer.items())}
    if isinstance(answer, list):
        return sorted((canon(v) for v in answer), key=lambda v: json.dumps(v, sort_keys=True))
    return answer


def graph_answers():
    data, out = build_rows(), {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        build(Path(tmp, "store"))
        conn = db.connect(Path(tmp, "store"), read_only=True)
        try:
            for q in QUESTIONS:
                started = time.perf_counter()
                answer = graph(conn, q)
                out[q["id"]] = {"seconds": round(time.perf_counter() - started, 4), "answer": answer,
                                "right": canon(answer) == canon(truth(data, q))}
        finally:
            conn.close()
    return out


def run_claude(side, only=None):
    """Claude on each question, one fresh folder each; saved answers are not asked again."""
    from .evaluate import ask_claude
    data = build_rows()
    folder = OUT / side
    folder.mkdir(parents=True, exist_ok=True)
    template = PROMPT.read_text(encoding="utf-8")
    for q in QUESTIONS:
        target = folder / f"{q['id']}.json"
        if (only and q["id"] not in only) or target.exists():
            continue
        prompt = template.replace("{question}", q["text"]).replace("{shape}", SHAPES[q["kind"]])
        record = ask_claude(side, {"case": f"hard-{q['id']}"}, None, prompt=prompt)
        record["right"] = canon(record["answer"]) == canon(truth(data, q)) if record["answer"] is not None else False
        target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{side} {q['id']} {q['kind']}: right={record['right']} {record['seconds']}s tools={record['tool_calls']}", flush=True)


def report():
    data = build_rows()
    graphs = graph_answers()
    sides = {"graph": graphs}
    for side in ("files", "code"):
        saved = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((OUT / side).glob("*.json"))}
        if saved:
            sides[side] = saved
    names = {"graph": "Eidetic (graph)", "files": "Claude reading the files", "code": "Claude with files and code"}
    lines = ["# Hard eval: forensic and what-if questions", "",
             "Written by `python -m eidetic eval --hard`. Each answer is compared with a plain-Python answer key that "
             "never touches the graph (eidetic/hard.py, `truth`).", "",
             "Claude can answer these too: in the run below, reading the files, it got them all. What the graph adds is "
             "the same answer every time, offline, in under a second, for no tokens, with every what-if proved in a "
             "rolled-back Relate transaction and every decision written back where the next check reads it.", "",
             "| Question | Kind | " + " | ".join(names[s] for s in sides) + " |", "|---|---|" + "---|" * len(sides)]
    for q in QUESTIONS:
        cells = []
        for s in sides:
            r = sides[s].get(q["id"])
            cells.append("–" if r is None else ("right" if r["right"] else "**wrong**") + (f" ({r['seconds']:.0f} s)" if s != "graph" else ""))
        lines.append(f"| {q['id']} | {q['kind']} | " + " | ".join(cells) + " |")
    lines.append("| **Right** | | " + " | ".join(f"**{sum(r['right'] for r in sides[s].values())}/{len(sides[s])}**" for s in sides) + " |")
    mean = lambda s, f: sum(f(r) for r in sides[s].values()) / len(sides[s])
    lines.append("| Average seconds | | " + " | ".join(f"{mean(s, lambda r: r['seconds']):.2f}" if s == "graph" else f"{mean(s, lambda r: r['seconds']):.0f}" for s in sides) + " |")
    lines.append("| Average tokens | | " + " | ".join("0" if s == "graph" else f"{mean(s, lambda r: r['tokens_in'] + r['tokens_out']):,.0f}" for s in sides) + " |")
    strayed = sorted(f"{s} {q}" for s in sides for q, r in sides[s].items() if r.get("left_folder"))
    lines += ["", "## The questions", ""] + [f"- **{q['id']}** ({q['kind']}): {q['text']}" for q in QUESTIONS]
    stamps = sorted({f"{r['model']} on {r['date']}" for s in ("files", "code") if s in sides for r in sides[s].values()})
    lines += ["", "## Read before quoting these numbers", "",
              "- The company and its records are invented, and the same author wrote the data, the questions, the "
              "answer key and the tool. The key is computed without the graph, but not by an independent person.",
              "- Eidetic's answers are checked against the key here and in the tests; Eidetic was built knowing these "
              "kinds of question.",
              f"- Claude runs: {', '.join(stamps) or 'none yet'}. One run per question, so each Claude result is a single "
              "sample; answers can differ between runs.",
              "- Eidetic's seconds are the graph work alone, with no language model. Claude's include reading the files.",
              f"- Runs that looked outside their folder: {', '.join(strayed) or 'none'}.",
              f"- Prompt: [hard_prompt.md](hard_prompt.md). Answers: [out/hard/](out/hard/).", ""]
    RESULTS.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return sides
