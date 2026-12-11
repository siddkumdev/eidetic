"""Save a person's decision on a request. The only code that adds to the graph after loading."""
from datetime import date

from . import db, seal
from .check import BadInput, check, escalation, find, rehearse, set_embeddings

MAX_DAYS = 365

SAVE = """
MATCH (p:Person {id: $person}), (x:Role {id: $role}), (a:Person {id: $approver})
CREATE (q:Request {id: $request, at: date($asOf), note: $note})-[:BY]->(p), (q)-[:FOR]->(x),
  (d:Decision {id: $decision, outcome: $outcome, reason: $reason, conditions: $conditions,
    decided_at: date($asOf), expires: CASE WHEN $expires IS NULL THEN null ELSE date($expires) END})-[:ON]->(q),
  (d)-[:DECIDED_BY]->(a)
RETURN count(*) AS n
"""
TRIGGERS = ("MATCH (q:Request {id: $request}) UNWIND $ids AS id MATCH (k:Risk {id: id}) "
            "CREATE (q)-[:TRIGGERS]->(k) RETURN count(*) AS n")
CITES = ("MATCH (d:Decision {id: $decision}) UNWIND $ids AS id MATCH (old:Decision {id: id}) "
         "CREATE (d)-[:CITES]->(old) RETURN count(*) AS n")
GRANT = ("MATCH (p:Person {id: $person}), (x:Role {id: $role}) "
         "CREATE (p)-[:HAS_ROLE {since: date($asOf), expires: date($expires), decision_id: $decision}]->(x) "
         "RETURN count(*) AS n")


def next_id(conn, label, prefix):
    last = db.rows(conn, f"MATCH (n:{label}) RETURN max(n.id) AS id")[0]["id"]
    return f"{prefix}-{int(last.split('-')[1]) + 1 if last else 1:04d}"


def write(conn, query, params, expected):
    found = db.rows(conn, query, params)[0]["n"]
    if found != expected:
        raise RuntimeError(f"Wrote {found} of {expected}; nothing was saved")


def rules(conn, person_text, role_text, *, outcome, reason, approver_text, as_of, expires=None, conditions=None, cites=()):
    """Every rule a decision must pass before anything is saved; raises BadInput naming the first one it breaks.
    Used by decide, and by guard to check an agent's proposal without saving it."""
    reason, conditions = reason.strip(), (conditions or "").strip() or None
    if outcome not in ("approved", "denied"):
        raise BadInput("Outcome must be approved or denied.")
    if len(reason) < 10:
        raise BadInput("Give a reason of at least 10 characters.")
    if outcome == "denied" and expires:
        raise BadInput("A denial has no expiry date.")
    if outcome == "approved":
        if not expires:
            raise BadInput("An approval needs an expiry date.")
        if not 0 < (date.fromisoformat(expires) - date.fromisoformat(as_of)).days <= MAX_DAYS:
            raise BadInput(f"Expiry must be after {as_of} and at most {MAX_DAYS} days later.")
    cites = sorted({c.strip().upper() for c in cites if c.strip()})
    found = check(conn, person_text, role_text, as_of, fixes=False)  # never trust the caller about risks
    person, role = found["person"], found["role"]
    approver = find(conn, "person", approver_text)
    risks = [r["risk"] for r in found["risks"]]
    if approver["id"] == person["id"]:
        raise BadInput("People cannot approve or deny their own request.")
    if outcome == "approved" and found["holds_role"] and not found["holds_role"]["expires"]:
        raise BadInput(f"{person['name']} already holds {role['name']} with no expiry.")
    known = {row["id"] for row in db.rows(
        conn, "MATCH (d:Decision) WHERE d.id IN $ids AND d.decided_at <= date($asOf) RETURN d.id AS id",
        {"ids": cites, "asOf": as_of})}
    if set(cites) - known:
        raise BadInput(f"No decision on or before {as_of}: {', '.join(sorted(set(cites) - known))}")
    if outcome == "approved" and risks and not conditions:
        raise BadInput(f"This approval creates {', '.join(risks)}; state the conditions it is approved on.")
    return {"person": person, "role": role, "approver": approver, "risks": risks, "cites": cites, "reason": reason, "conditions": conditions}


def decide(conn, person_text, role_text, *, outcome, reason, approver_text, as_of,
           expires=None, conditions=None, cites=(), note=None):
    """Validate, re-check the risks, then save everything in one transaction or nothing."""
    conn.autocommit = False
    try:
        ok = rules(conn, person_text, role_text, outcome=outcome, reason=reason, approver_text=approver_text, as_of=as_of,
                   expires=expires, conditions=conditions, cites=cites)
        person, role, approver, risks, cites = ok["person"], ok["role"], ok["approver"], ok["risks"], ok["cites"]
        reason, conditions = ok["reason"], ok["conditions"]
        ids = {"request": next_id(conn, "Request", "REQ"), "decision": next_id(conn, "Decision", "DEC")}
        params = {"person": person["id"], "role": role["id"], "approver": approver["id"], "asOf": as_of,
                  "outcome": outcome, "reason": reason, "conditions": conditions, "expires": expires,
                  "note": note, **ids}
        write(conn, SAVE, params, 1)
        if risks:
            write(conn, TRIGGERS, {"request": ids["request"], "ids": risks}, len(risks))
        if cites:
            write(conn, CITES, {"decision": ids["decision"], "ids": cites}, len(cites))
        if outcome == "approved":
            write(conn, GRANT, params, 1)
        set_embeddings(conn, {ids["decision"]})
        seal.seal(conn, {ids["decision"]})
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {**ids, "person": person, "role": role, "approver": approver, "outcome": outcome,
            "expires": expires, "risks": risks, "cites": cites}


def guard(conn, proposal, as_of):
    """An agent's proposed change, checked before anything is saved. An approval must pass every rule decide
    enforces; then the change is made inside a Relate transaction, the whole company is scanned, and the
    transaction is rolled back. Any new (person, forbidden pair) blocks it. Nothing is ever saved here."""
    kind, grants, joins = proposal.get("kind"), [], []
    if kind == "approve":
        try:
            ok = rules(conn, proposal["person"], proposal["role"], outcome="approved", reason=proposal.get("reason") or "",
                       approver_text=proposal["approver"], as_of=as_of, expires=proposal.get("expires"),
                       conditions=proposal.get("conditions"), cites=proposal.get("cites") or ())
        except BadInput as error:
            return {"verdict": "refused", "rule": str(error), "proposal": proposal}
        ask = {"person": ok["person"]["id"], "role": ok["role"]["id"], "asOf": as_of}
        grants = [(ok["person"]["id"], ok["role"]["id"])]
    elif kind == "team_grant":
        ask = {"person": proposal["person"], "role": proposal["role"], "asOf": as_of}
        grants = [(proposal["team"], proposal["role"])]
    elif kind == "move":
        ask = {"person": proposal["person"], "role": proposal["role"], "asOf": as_of}
        joins = [(proposal["person"], proposal["team"])]
    else:
        raise BadInput(f"Unknown proposal '{kind}'")
    run = rehearse(conn, ask, grants=grants, joins=joins)
    # an approval that adds no forbidden pair today can still hand over a right to change access: climb it, rolled back
    climb = escalation(conn, ask["person"], as_of, ask["role"]) if kind == "approve" and not run["new"] else None
    climb = climb if climb and climb["new"] else None
    return {"verdict": "blocked" if run["new"] or climb else "allowed", "proposal": proposal, "new": run["new"],
            "conflicts": [run["before"]["conflicts"], run["after"]["conflicts"]], "ms": run["ms"], "rolled_back": True,
            **({"escalation": climb} if climb else {})}
