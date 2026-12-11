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
MATCH path = (r:Role)<-[h:HAS_ROLE]-(holder:Person|Team)<-[:MEMBER_OF]-{{0,5}}(p:Person)
WHERE {active('h')}
RETURN p.id AS person, reverse([n IN nodes(path) | n.id]) AS ids, reverse([n IN nodes(path) | n.name]) AS names
"""
ROLE_GRANTS = "MATCH (r:Role)-[:GRANTS]->(p:Permission) RETURN r.id AS role, p.id AS perm"

# Everyone who holds both halves of a forbidden pair today, with every route to each half. Anchored on the small end:
# risks, their permissions and the active grants of them; then down the team tree to people (written from the grantee,
# so the planner walks down from ~20 grantees, not up from every person); routes only for people who reach both halves.
SCAN = f"""
MATCH (risk:Risk)<-[:PART_OF]-(half:Permission)<-[:GRANTS]-(:Role)<-[g:HAS_ROLE]-(grantee:Person|Team)
WHERE {active('g')}
MATCH (grantee)<-[:MEMBER_OF]-{{0,5}}(p:Person)
WITH risk, p, count(DISTINCT half) AS halves
WHERE halves > 1
MATCH (risk)<-[:PART_OF]-(perm:Permission)
MATCH path = (p)-[:MEMBER_OF]->{{0,5}}(holder:Person|Team)-[h:HAS_ROLE]->(via:Role)-[:GRANTS]->(perm)
WHERE {active('h')}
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

# --- What-if: changes made inside a transaction that is always rolled back (check.whatif) ---

# Every role and permission each person holds on $asOf, through any team: compared before and after a change.
HOLDS = f"""
MATCH (r:Role)<-[h:HAS_ROLE]-(:Person|Team)<-[:MEMBER_OF]-{{0,5}}(p:Person)  // down from each grant, not up from each person
WHERE {active('h')}
OPTIONAL MATCH (r)-[:GRANTS]->(perm:Permission)
RETURN p.id AS person, collect(DISTINCT r.id) AS roles, collect(DISTINCT perm.id) AS perms
"""
# --- Exact plan: every route from a person to a role; a route through the company root survives a team cut (CUT member) ---
ROUTES = f"""
MATCH path = (p:Person)-[:MEMBER_OF]->{{0,5}}(holder:Person|Team)-[h:HAS_ROLE]->(r:Role)
WHERE {active('h')}
RETURN p.id AS person, r.id AS role, [n IN nodes(path) | n.id] AS ids, holder:Team AND NOT EXISTS {{ (holder)-[:MEMBER_OF]->() }} AS from_root
ORDER BY person, role, ids
"""
ROLE_PERMS = "MATCH (r:Role)-[:GRANTS]->(x:Permission) RETURN r.id AS role, collect(x.id) AS perms"
RISK_PERMS = "MATCH (k:Risk)<-[:PART_OF]-(x:Permission) RETURN k.id AS risk, collect(x.id) AS perms"
# --- Self-escalation: permissions that change the access graph itself, and what the holder could do with them to themself.
# Worst case on purpose: "join" is any team, "attach" is any existing role or policy. Other IAM writes are not modelled.
META = {"okta.groups.manage": "join", "iam:AddUserToGroup": "join", "iam:AttachUserPolicy": "attach", "iam:PutUserPolicy": "attach"}
ESCALATE = {
    "join": "MATCH (p:Person {id: $p}), (t:Team) WHERE NOT (p)-[:MEMBER_OF]->(t) CREATE (p)-[:MEMBER_OF]->(t) RETURN count(*) AS n",
    "attach": "MATCH (p:Person {id: $p}), (r:Role) WHERE NOT (p)-[:HAS_ROLE]->(r) CREATE (p)-[:HAS_ROLE]->(r) RETURN count(*) AS n",
}
HELD_PERMS = f"""
MATCH (p:Person {{id: $p}})-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[h:HAS_ROLE]->(:Role)-[:GRANTS]->(x:Permission)
WHERE {active('h')} RETURN collect(DISTINCT x.id) AS perms
"""
META_ROLES = "MATCH (r:Role)-[:GRANTS]->(x:Permission) WHERE x.id IN $meta RETURN DISTINCT r.id AS id, r.name AS name ORDER BY id"
META_HOLDERS = f"""
MATCH (x:Permission)<-[:GRANTS]-(:Role)<-[h:HAS_ROLE]-(:Person|Team)<-[:MEMBER_OF]-{{0,5}}(p:Person)
WHERE x.id IN $meta AND {active('h')} RETURN DISTINCT p.id AS id, p.name AS name ORDER BY id
"""
CUT = {
    # someone taken out of their only team stays in the company: they join its root and keep company-wide roles
    "member": """
MATCH (x:Person|Team {id: $a})-[m:MEMBER_OF]->(:Team {id: $b}) DELETE m
WITH DISTINCT x
OPTIONAL MATCH (root:Team) WHERE NOT EXISTS { (root)-[:MEMBER_OF]->() } AND NOT EXISTS { (x)-[:MEMBER_OF]->() }
FOREACH (r IN CASE WHEN root IS NULL THEN [] ELSE [root] END | CREATE (x)-[:MEMBER_OF]->(r))
RETURN count(*) AS n
""",
    "grant": "MATCH (:Person|Team {id: $a})-[h:HAS_ROLE]->(:Role {id: $b}) DELETE h RETURN count(*) AS n",
    "perm": "MATCH (:Role {id: $a})-[g:GRANTS]->(:Permission {id: $b}) DELETE g RETURN count(*) AS n",
    # rewrite history: approval $a becomes a denial, and the grant it made is gone ($b unused). The grant is found from the
    # decision's request (its role's few grants), not by scanning every HAS_ROLE for the stamp.
    "decision": """
MATCH (d:Decision {id: $a, outcome: 'approved'}) SET d.outcome = 'denied'
WITH d OPTIONAL MATCH (d)-[:ON]->(:Request)-[:FOR]->(:Role)<-[h:HAS_ROLE]-() WHERE h.decision_id = d.id DELETE h
RETURN count(*) AS n
""",
}
ADD_GRANT = ("MATCH (x:Person|Team {id: $a}), (r:Role {id: $b}) "
             "CREATE (x)-[:HAS_ROLE {since: date($asOf), expires: date($asOf) + duration('P30D')}]->(r) RETURN count(*) AS n")
# The risks one request would create: Q1 and Q2 together, as ids only.
RISK_IDS = f"""
CALL () {{
  MATCH (p:Person {{id: $person}}), (asked:Role {{id: $role}})
  MATCH (asked)-[:GRANTS]->(gain:Permission)-[:PART_OF]->(risk:Risk)<-[:PART_OF]-(held:Permission)
  WHERE held <> gain
  MATCH (p)-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[h:HAS_ROLE]->(via:Role)-[:GRANTS]->(held)
  WHERE via <> asked AND {active('h')}
  RETURN risk.id AS risk
  UNION
  MATCH (asked:Role {{id: $role}})-[:GRANTS]->(a:Permission)-[:PART_OF]->(risk:Risk)<-[:PART_OF]-(b:Permission)<-[:GRANTS]-(asked)
  WHERE a <> b
  RETURN risk.id AS risk
}}
RETURN collect(DISTINCT risk) AS risks
"""

# --- Safe cover: who else in the same division could take this role today and hold no forbidden pair.
# The role's owner is left out: they decide these requests. ---
COVER = f"""
MATCH (asked:Role {{id: $role}}), (me:Person {{id: $person}})
MATCH (me)-[:MEMBER_OF]->{{1,5}}(division:Team {{level: 1}})
MATCH (division)<-[:MEMBER_OF]-{{1,5}}(p:Person)
WHERE p <> me AND NOT EXISTS {{ (asked)-[:OWNED_BY]->(p) }}
  AND NOT EXISTS {{ MATCH (p)-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[h:HAS_ROLE]->(asked) WHERE {active('h')} }}
  AND NOT EXISTS {{ MATCH (asked)-[:GRANTS]->(a:Permission)-[:PART_OF]->(:Risk)<-[:PART_OF]-(b:Permission)<-[:GRANTS]-(asked) WHERE a <> b }}
  AND NOT EXISTS {{ MATCH (asked)-[:GRANTS]->(gain:Permission)-[:PART_OF]->(:Risk)<-[:PART_OF]-(held:Permission)
                   WHERE held <> gain
                   MATCH (p)-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[h:HAS_ROLE]->(via:Role)-[:GRANTS]->(held)
                   WHERE via <> asked AND {active('h')} }}
OPTIONAL MATCH (p)-[:MEMBER_OF]->(t:Team)
WITH DISTINCT p, me, division, collect(DISTINCT t.name) AS teams
RETURN p.id AS id, p.name AS name, p.title AS title, p.dept AS dept, teams, division.name AS division,
  EXISTS {{ (me)-[:MEMBER_OF]->(:Team)<-[:MEMBER_OF]-(p) }} AS same_team,
  COUNT {{ (p)<-[:RUN_BY]-(:Payment)-[:TO]->(:Vendor)-[:CREATED_BY]->(p) }} AS self_paid,
  [(d:Decision)-[:ON]->(:Request)-[:BY]->(p) | d.id] AS decisions
ORDER BY self_paid, same_team DESC, name
"""
# One person's forbidden pairs on $asOf: SCAN for a single person, used to prove a cover inside a what-if.
# The same rows for one person: anchored on that person, walking up.
SCAN_ONE = f"""
MATCH (p:Person {{id: $person}})-[:MEMBER_OF]->{{0,5}}(:Person|Team)-[g:HAS_ROLE]->(:Role)-[:GRANTS]->(half:Permission)-[:PART_OF]->(risk:Risk)
WHERE {active('g')}
WITH risk, p, count(DISTINCT half) AS halves
WHERE halves > 1
""" + SCAN[SCAN.index("MATCH (risk)<-[:PART_OF]-(perm:Permission)"):]
assert SCAN_ONE != SCAN and "$person" in SCAN_ONE

# --- Tainted precedent: an approval whose grantee later paid a supplier they set up, and every decision citing it ---
TAINT = f"""
MATCH (d:Decision {{outcome: 'approved'}})-[:ON]->(:Request)-[:BY]->(p:Person)
MATCH (p)<-[:RUN_BY]-(pay:Payment)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)
WHERE d.decided_at <= pay.paid_at <= d.expires AND pay.paid_at <= date($asOf)
WITH d, p, v, count(pay) AS payments, sum(pay.amount) AS total, max(pay.amount) AS largest
OPTIONAL MATCH chain = (later:Decision)-[:CITES]->{{1,6}}(d)
WHERE later.decided_at <= date($asOf)
WITH d, p, v, payments, total, largest, chain ORDER BY length(chain)
RETURN d.id AS source, p.id AS person, p.name AS name, v.name AS vendor, payments, total, largest,
  [c IN collect(chain) | [n IN nodes(c) | n.id]] AS chains
ORDER BY source
"""

# --- Memory search: Relate's full-text index over decision reasons and conditions ---
SEARCH_INDEX = "CREATE FULLTEXT INDEX decision_text IF NOT EXISTS FOR (d:Decision) ON EACH [d.reason, d.conditions]"
# Hybrid: the vector index (hashed word and letter-trio vectors, check.embed: no model, no key) and the full-text index,
# fused by reciprocal rank in Cypher. Relate 1.5.0 has COMBINE ... USING WRRF behind RELATE_PREVIEW=hybrid-search;
# relate-wasm 1.6.0 rejects that preview, so the fusion is written out and runs the same in both. On these hashed vectors a
# cosine score under 0.58 is noise (unrelated words reach 0.56), so weaker vector hits are dropped.
VECTOR_INDEX = ("CREATE VECTOR INDEX decision_vec IF NOT EXISTS FOR (d:Decision) ON d.embedding "
                "OPTIONS {indexConfig: {`vector.dimensions`: 256, `vector.similarity_function`: 'cosine'}}")
DECISION_TEXT = "MATCH (d:Decision) RETURN d.id AS id, coalesce(d.reason, '') + ' ' + coalesce(d.conditions, '') AS text ORDER BY id"
SET_EMBEDDINGS = "UNWIND $rows AS r MATCH (d:Decision {id: r.id}) SET d.embedding = r.v RETURN count(*) AS n"
SEARCH = """
CALL () {
  MATCH (d:Decision) SEARCH d IN (VECTOR INDEX decision_vec FOR $v LIMIT 8) SCORE AS s
  WITH d, s WHERE s >= 0.58 ORDER BY s DESC, d.id WITH collect(d) AS hits
  UNWIND range(0, size(hits) - 1) AS i RETURN hits[i] AS d, 1.0 / (61 + i) AS r, 'similar wording' AS how
  UNION ALL
  MATCH (d:Decision) SEARCH d IN (FULLTEXT INDEX decision_text FOR $q LIMIT 8) SCORE AS s
  WITH d, s ORDER BY s DESC, d.id WITH collect(d) AS hits
  UNWIND range(0, size(hits) - 1) AS i RETURN hits[i] AS d, 1.0 / (61 + i) AS r, 'the words' AS how
}
WITH d, sum(r) AS score, collect(how) AS found_by
MATCH (d)-[:ON]->(q:Request)-[:BY]->(p:Person), (q)-[:FOR]->(r:Role)
OPTIONAL MATCH (d)-[:CITES]->{1,6}(root:Decision)
RETURN d.id AS decision, score, found_by, d.outcome AS outcome, d.reason AS reason, d.conditions AS conditions,
  toString(d.decided_at) AS decided_at, p.name AS person, r.name AS role, collect(DISTINCT root.id) AS relies_on
ORDER BY score DESC, decision
"""

# --- Timeline: everything dated, for the scrubber and the train graph ---
TIMELINE_GRANTS = """
MATCH (x:Person|Team)-[h:HAS_ROLE]->(r:Role) WHERE h.since IS NOT NULL OR h.expires IS NOT NULL
RETURN x.id AS holder, coalesce(x.name, x.id) AS holder_name, r.id AS role, r.name AS role_name,
  toString(h.since) AS since, toString(h.expires) AS expires, h.decision_id AS decision
ORDER BY since, holder
"""
TIMELINE_PAYMENTS = """
MATCH (pay:Payment)-[:TO]->(v:Vendor)-[:CREATED_BY]->(maker:Person), (pay)-[:RUN_BY]->(payer:Person)
RETURN pay.id AS id, pay.amount AS amount, toString(pay.paid_at) AS paid_at, payer.id AS payer, payer.name AS payer_name,
  v.id AS vendor, v.name AS vendor_name, maker = payer AS self_paid
ORDER BY paid_at, id
"""
TIMELINE_DECISIONS = """
MATCH (d:Decision)-[:ON]->(q:Request)-[:BY]->(p:Person), (q)-[:FOR]->(r:Role)
OPTIONAL MATCH (d)-[:CITES]->(c:Decision)
RETURN d.id AS id, d.outcome AS outcome, toString(d.decided_at) AS decided_at, toString(d.expires) AS expires,
  p.name AS person, r.name AS role, collect(c.id) AS cites
ORDER BY decided_at, id
"""
TIMELINE_VENDORS = """
MATCH (v:Vendor)-[:CREATED_BY]->(p:Person)
RETURN v.id AS id, v.name AS name, toString(v.created_at) AS created_at, p.name AS created_by
ORDER BY created_at, id
"""

# --- The sandbox: a membership added inside a rolled-back transaction (moving someone, or an agent's proposal) ---
ADD_MEMBER = "MATCH (x:Person|Team {id: $a}), (t:Team {id: $b}) CREATE (x)-[:MEMBER_OF]->(t) RETURN count(*) AS n"
TEAMS = "MATCH (t:Team) RETURN t.id AS id, t.name AS name ORDER BY name, id"

# --- The second-approver line: what a limit of $limit would have caught, and payments bunched just under it ---
LIMIT_TOTALS = """
MATCH (pay:Payment)-[:RUN_BY]->(payer:Person), (pay)-[:TO]->(:Vendor)-[:CREATED_BY]->(maker:Person)
WHERE pay.paid_at <= date($asOf)
WITH pay, maker = payer AS own
RETURN count(pay) AS payments, count(CASE WHEN pay.amount >= $limit THEN 1 END) AS second_approvals,
  count(CASE WHEN pay.amount >= $limit * 0.9 AND pay.amount < $limit THEN 1 END) AS near,
  count(CASE WHEN own THEN 1 END) AS own_payments, sum(CASE WHEN own THEN pay.amount ELSE 0 END) AS own_total,
  count(CASE WHEN own AND pay.amount >= $limit THEN 1 END) AS own_caught,
  sum(CASE WHEN own AND pay.amount >= $limit THEN pay.amount ELSE 0 END) AS own_caught_total
"""
# one payer, one supplier, three or more payments in the 10% just under the line
LIMIT_BUNCHED = """
MATCH (pay:Payment)-[:RUN_BY]->(payer:Person), (pay)-[:TO]->(v:Vendor)-[:CREATED_BY]->(maker:Person)
WHERE pay.paid_at <= date($asOf) AND $limit * 0.9 <= pay.amount < $limit
WITH payer, v, maker, collect(pay) AS ps WHERE size(ps) >= 3
RETURN payer.name AS payer, v.name AS vendor, size(ps) AS payments, reduce(s = 0, p IN ps | s + p.amount) AS total,
  reduce(m = 0, p IN ps | CASE WHEN p.amount > m THEN p.amount ELSE m END) AS largest, maker = payer AS own,
  [p IN ps | p.id] AS ids
ORDER BY total DESC, payer
"""

# --- Trace: one query walks from an approval that went wrong to everything that followed from it ---
TRACE = """
MATCH (d:Decision {id: $decision, outcome: 'approved'})-[:DECIDED_BY]->(dm:Person), (d)-[:ON]->(r:Request)-[:BY]->(p:Person), (r)-[:FOR]->(role:Role)
MATCH (p)<-[:RUN_BY]-(pay:Payment)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)
WHERE d.decided_at <= pay.paid_at <= d.expires AND pay.paid_at <= date($asOf)
WITH d, dm, p, role, v, pay ORDER BY pay.paid_at, pay.id
WITH d, dm, p, role, v, collect({id: pay.id, amount: pay.amount, paid_at: toString(pay.paid_at)}) AS payments
OPTIONAL MATCH path = (later:Decision)-[:CITES]->{1,6}(d)
WHERE later.decided_at <= date($asOf)
OPTIONAL MATCH (later)-[:DECIDED_BY]->(ldm:Person)
OPTIONAL MATCH (later)-[:ON]->(:Request)-[:BY]->(lp:Person)
WITH d, dm, p, role, v, payments, later, ldm, lp, path ORDER BY length(path), later.decided_at
RETURN d.id AS decision, toString(d.decided_at) AS decided_at, toString(d.expires) AS expires, d.reason AS reason, d.conditions AS conditions,
  dm.name AS decided_by, p.name AS person, role.id AS role_id, role.name AS role,
  v.id AS vendor_id, v.name AS vendor, toString(v.created_at) AS vendor_created, payments,
  [x IN collect(CASE WHEN later IS NULL THEN NULL ELSE {id: later.id, outcome: later.outcome, decided_at: toString(later.decided_at), reason: later.reason,
     decided_by: ldm.name, person: lp.name, cites: [n IN nodes(path) | n.id][1]} END) WHERE x IS NOT NULL] AS followed
"""
