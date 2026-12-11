"""Tamper-evident decisions: each Decision carries a SHA-256 seal over its own facts and the seal before it (id order).
Relate's Cypher has no hash function, so the seal is computed here and in api.js (sha256 there), and stored as d.seal.
Anyone who edits a decision outside Eidetic breaks its seal and every one after it, unless they re-seal the whole chain;
README publishes the seed chain's head so that is caught too."""
import hashlib
import json

from . import db

START = "0" * 64
FACTS = """
MATCH (d:Decision)
OPTIONAL MATCH (d)-[:ON]->(q:Request)
OPTIONAL MATCH (q)-[:BY]->(p:Person)
OPTIONAL MATCH (q)-[:FOR]->(x:Role)
OPTIONAL MATCH (d)-[:DECIDED_BY]->(a:Person)
RETURN d.id AS id, d.outcome AS outcome, d.reason AS reason, d.conditions AS conditions,
  toString(d.decided_at) AS decided_at, toString(d.expires) AS expires, p.id AS person, x.id AS role, a.id AS approver,
  COLLECT { MATCH (d)-[:CITES]->(c:Decision) RETURN c.id ORDER BY c.id } AS cites,
  COLLECT { MATCH (q)-[:TRIGGERS]->(k:Risk) RETURN k.id ORDER BY k.id } AS risks, d.seal AS seal
ORDER BY id
"""
SET = "UNWIND $rows AS r MATCH (d:Decision {id: r.id}) SET d.seal = r.seal RETURN count(*) AS n"


def digest(prev, facts):
    body = json.dumps({k: v for k, v in facts.items() if k != "seal"}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev + "\n" + body).encode("utf-8")).hexdigest()


def chain(conn):
    """Every decision with the seal it should carry."""
    prev, out = START, []
    for facts in db.rows(conn, FACTS):
        prev = digest(prev, facts)
        out.append((facts, prev))
    return out


def seal(conn, only=None):
    """Write the seal on every decision (only: just these ids, the ones being saved now)."""
    rows = [{"id": f["id"], "seal": s} for f, s in chain(conn) if only is None or f["id"] in only]
    if rows:
        db.rows(conn, SET, {"rows": rows})
    return len(rows)


def verify(conn):
    """ok when every stored seal matches; broken names the first decision whose seal does not (or that has none)."""
    found = chain(conn)
    broken = next((f["id"] for f, s in found if f["seal"] != s), None)
    return {"ok": broken is None, "decisions": len(found), "broken": broken, "head": found[-1][1] if found else START}
