"""Cypher used by check. Every value is a parameter."""

def active(h):
    """Grant `h` is in force on $asOf."""
    return f"({h}.since IS NULL OR {h}.since <= date($asOf)) AND ({h}.expires IS NULL OR {h}.expires >= date($asOf))"

# Risks where the person already holds the other half of what the requested role would give.
Q1_RISKS = f"""
MATCH (p:Person {{id: $person}}), (asked:Role {{id: $role}})
MATCH (asked)-[:GRANTS]->(gain:Permission)-[:PART_OF]->(risk:Risk)<-[:PART_OF]-(held:Permission)
WHERE held <> gain
MATCH path = (p)-[:MEMBER_OF]->{{0,5}}(holder:Person|Team)-[h:HAS_ROLE]->(via:Role)-[:GRANTS]->(held)
WHERE via <> asked AND {active('h')}
OPTIONAL MATCH (gd:Decision {{id: h.decision_id}})
RETURN risk.id AS risk, risk.name AS name, risk.why AS why, risk.severity AS severity,
  gain.id AS would_gain, held.id AS already_has,
  [n IN nodes(path)[0..-1] | coalesce(n.name, n.id)] + [held.id] AS route,
  toString(h.expires) AS existing_expires, h.decision_id AS granted_by_decision,
  gd.reason AS existing_reason, gd.conditions AS existing_conditions,
  EXISTS {{ MATCH (p)-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[other:HAS_ROLE]->(:Role)-[:GRANTS]->(gain)
           WHERE {active('other')} }} AS already_exists
ORDER BY risk, size(route)
"""

# The requested role gives both halves by itself.
Q2_TOXIC_ROLE = """
MATCH (asked:Role {id: $role})-[:GRANTS]->(a:Permission)-[:PART_OF]->(risk:Risk)<-[:PART_OF]-(b:Permission)<-[:GRANTS]-(asked)
WHERE a.id < b.id
RETURN risk.id AS risk, risk.name AS name, risk.why AS why, risk.severity AS severity, a.id AS perm_a, b.id AS perm_b
"""

Q3_HOLDS_ROLE = f"""
MATCH path = (:Person {{id: $person}})-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[h:HAS_ROLE]->(:Role {{id: $role}})
WHERE {active('h')}
RETURN [n IN nodes(path) | coalesce(n.name, n.id)] AS route, toString(h.expires) AS expires,
  CASE WHEN h.expires IS NULL THEN 1 ELSE 0 END AS permanent
ORDER BY permanent DESC, size(route)
LIMIT 1
"""

# Past decisions on the same risk, closest first, with their citation links.
Q4_PRECEDENTS = """
MATCH (requester:Person {id: $person})
MATCH (d:Decision)-[:ON]->(q:Request)-[:TRIGGERS]->(:Risk {id: $risk})
WHERE d.decided_at <= date($asOf)
MATCH (q)-[:BY]->(p:Person), (q)-[:FOR]->(r:Role)
OPTIONAL MATCH (d)-[:DECIDED_BY]->(a:Person)
OPTIONAL MATCH (citing:Decision)-[:CITES]->(d) WHERE citing.decided_at <= date($asOf)
OPTIONAL MATCH (d)-[:CITES]->(cited:Decision)
WITH d, p, r, a, count(DISTINCT citing) AS times_cited, collect(DISTINCT cited.id) AS cites,
  CASE WHEN p = requester OR EXISTS { (requester)-[:MEMBER_OF]->(:Team)<-[:MEMBER_OF]-(p) } THEN 1 ELSE 0 END AS same_team,
  CASE WHEN r.id = $role THEN 1 ELSE 0 END AS same_role,
  CASE WHEN p.dept IS NOT NULL AND p.dept = $dept THEN 1 ELSE 0 END AS same_dept
RETURN d.id AS decision, d.outcome AS outcome, d.reason AS reason, d.conditions AS conditions,
  toString(d.decided_at) AS decided_at, toString(d.expires) AS expires,
  p.name AS person, r.name AS role, a.name AS approver,
  same_role, same_team, same_dept, times_cited, cites,
  coalesce(d.outcome = 'approved' AND d.expires >= date($asOf), false) AS still_active
ORDER BY same_role DESC, same_team DESC, same_dept DESC, times_cited DESC, decided_at DESC, decision DESC
LIMIT 5
"""

Q5_OWNER = "MATCH (:Role {id: $role})-[:OWNED_BY]->(o:Person) RETURN o.id AS id, o.name AS name"

Q6_PERSON = ("MATCH (n:Person) WHERE n.id = $text OR toLower(n.name) = toLower($text) "
             "RETURN n.id AS id, n.name AS name, n.dept AS dept")
Q6_ROLE = ("MATCH (n:Role) WHERE n.id = $text OR toLower(n.name) = toLower($text) "
           "RETURN n.id AS id, n.name AS name")
ALL_NAMES = {"person": "MATCH (n:Person) RETURN n.name AS name", "role": "MATCH (n:Role) RETURN n.name AS name"}
