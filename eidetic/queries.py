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
