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
  [n IN nodes(path)[0..-1] | n.id] + [held.id] AS route_ids,
  toString(h.since) AS existing_since, toString(h.expires) AS existing_expires, h.decision_id AS granted_by_decision,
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
WITH d, p, r, a, count(DISTINCT citing) AS times_cited, collect(DISTINCT citing.id) AS cited_by,
  collect(DISTINCT cited.id) AS cites,
  CASE WHEN p = requester OR EXISTS { (requester)-[:MEMBER_OF]->(:Team)<-[:MEMBER_OF]-(p) } THEN 1 ELSE 0 END AS same_team,
  CASE WHEN r.id = $role THEN 1 ELSE 0 END AS same_role,
  CASE WHEN p.dept IS NOT NULL AND p.dept = $dept THEN 1 ELSE 0 END AS same_dept
RETURN d.id AS decision, d.outcome AS outcome, d.reason AS reason, d.conditions AS conditions,
  toString(d.decided_at) AS decided_at, toString(d.expires) AS expires,
  p.name AS person, r.name AS role, a.name AS approver,
  same_role, same_team, same_dept, times_cited, cites, cited_by,
  coalesce(d.outcome = 'approved' AND d.expires >= date($asOf), false) AS still_active,
  [(p)<-[:RUN_BY]-(pay:Payment)-[:TO]->(:Vendor)-[:CREATED_BY]->(p)
   WHERE d.outcome = 'approved' AND d.decided_at <= pay.paid_at <= d.expires AND pay.paid_at <= date($asOf)
   | pay.amount] AS self_paid
ORDER BY same_role DESC, same_team DESC, same_dept DESC, times_cited DESC, decided_at DESC, decision DESC
LIMIT 5
"""

Q5_OWNER = "MATCH (:Role {id: $role})-[:OWNED_BY]->(o:Person) RETURN o.id AS id, o.name AS name"

Q6_PERSON = ("MATCH (n:Person) WHERE n.id = $text OR toLower(n.name) = toLower($text) "
             "RETURN n.id AS id, n.name AS name, n.dept AS dept, n.title AS title")
Q6_ROLE = ("MATCH (n:Role) WHERE n.id = $text OR toLower(n.name) = toLower($text) "
           "RETURN n.id AS id, n.name AS name, n.system AS system")
PERMISSIONS = "MATCH (n:Permission) RETURN n.id AS id, n.name AS name, n.system AS system"
ALL_NAMES = {"person": "MATCH (n:Person) RETURN n.name AS name", "role": "MATCH (n:Role) RETURN n.name AS name"}

# Every active route from every person to every role: what each fix would take away, and from whom.
ALL_ROUTES = f"""
MATCH path = (p:Person)-[:MEMBER_OF]->{{0,5}}(holder:Person|Team)-[h:HAS_ROLE]->(r:Role)
WHERE {active('h')}
RETURN p.id AS person, [n IN nodes(path) | n.id] AS ids, [n IN nodes(path) | n.name] AS names
"""
ROLE_GRANTS = "MATCH (r:Role)-[:GRANTS]->(p:Permission) RETURN r.id AS role, p.id AS perm"

# Everyone who holds both halves of a forbidden pair today, with every route to each half.
SCAN = f"""
MATCH (risk:Risk)<-[:PART_OF]-(perm:Permission)
MATCH path = (p:Person)-[:MEMBER_OF]->{{0,5}}(holder:Person|Team)-[h:HAS_ROLE]->(via:Role)-[:GRANTS]->(perm)
WHERE {active('h')}
  AND EXISTS {{ MATCH (p)-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[other:HAS_ROLE]->(:Role)-[:GRANTS]->(half:Permission)-[:PART_OF]->(risk)
               WHERE half <> perm AND {active('other')} }}
OPTIONAL MATCH (gd:Decision {{id: h.decision_id}})
RETURN p.id AS person, p.name AS name, p.title AS title, p.dept AS dept,
  risk.id AS risk, risk.name AS risk_name, risk.why AS why, risk.severity AS severity, perm.id AS perm,
  [n IN nodes(path)[0..-1] | coalesce(n.name, n.id)] + [perm.id] AS route,
  [n IN nodes(path)[0..-1] | n.id] + [perm.id] AS route_ids,
  h.decision_id AS decision, gd.conditions AS conditions, toString(h.expires) AS expires
ORDER BY risk, name, perm, size(route)
"""
ALL_NAMES_IDS = "MATCH (n) WHERE n:Person OR n:Team OR n:Role RETURN n.id AS id, n.name AS name"
ROOT_TEAMS = "MATCH (t:Team) WHERE NOT EXISTS { (t)-[:MEMBER_OF]->() } RETURN t.id AS id"

# Used both halves: the person who released a payment also created the supplier it went to.
SELF_PAID = """
MATCH (p:Person)<-[:RUN_BY]-(pay:Payment)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)
WHERE pay.paid_at <= date($asOf)
WITH p, v, pay ORDER BY pay.paid_at, pay.id
RETURN p.id AS person, p.name AS name, p.title AS title, p.dept AS dept,
  v.id AS vendor, v.name AS vendor_name, toString(v.created_at) AS created_at,
  collect({id: pay.id, amount: pay.amount, paid_at: toString(pay.paid_at)}) AS payments, sum(pay.amount) AS total
ORDER BY total DESC
"""
PAID_TOTAL = "MATCH (pay:Payment) WHERE pay.paid_at <= date($asOf) RETURN count(pay) AS count, sum(pay.amount) AS total"

PAYMENT = """
MATCH (pay:Payment {id: $payment})-[:TO]->(v:Vendor)-[:CREATED_BY]->(maker:Person), (pay)-[:RUN_BY]->(payer:Person)
RETURN pay.id AS id, pay.amount AS amount, toString(pay.paid_at) AS paid_at, v.name AS vendor,
  toString(v.created_at) AS vendor_created, maker.name AS created_by, payer.name AS run_by
"""
