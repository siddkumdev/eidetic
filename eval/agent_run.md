# Claude Code asking the graph through Relate's MCP server

The run shown in the demo video. `claude -p` with `.mcp.json` (Relate's MCP server on `data/work`,
read-only and live), allowed tools `get_schema` and `read_cypher` only, model claude-sonnet-5-5,
2026-12-10. Claude read the schema, then ran one query; the run took 12.6 s.
`python -m eidetic scan --as-of 2026-12-10` gives the same two routes for Ibrahim Nasser.

**Asked:** Using only the relate MCP tools on this company's access graph: does Ibrahim Nasser hold
both halves of any forbidden pair (a Risk with two Permissions PART_OF it) today, 2026-12-10? Team
membership is nested (Person-[:MEMBER_OF]->Team-[:MEMBER_OF]->Team), and roles can be held by a team
(HAS_ROLE with since/expires). Answer in 3 short lines: yes or no, the risk, and each route.

**Query Claude wrote:**

```cypher
MATCH (p:Person {name:'Ibrahim Nasser'})
MATCH path=(p)-[:MEMBER_OF*0..]->(h)-[hr:HAS_ROLE]->(r:Role)-[:GRANTS]->(pm:Permission)-[:PART_OF]->(k:Risk)
WHERE hr.since <= date('2026-12-10') AND (hr.expires IS NULL OR hr.expires > date('2026-12-10'))
RETURN p.id AS pid, k.name AS risk, k.id AS rid, pm.name AS perm, r.name AS role, [n IN nodes(path) | coalesce(n.name,'')] AS route, hr.since AS since, hr.expires AS expires
ORDER BY risk, perm
```

**Answer** (its closing caveat line left out):

**Yes.** Ibrahim Nasser (P-0164) holds both halves of "Self-granted access" (RISK-06) today, 2026-12-10.

1. **Manage group membership** comes from Ibrahim Nasser → MEMBER_OF → Infrastructure, which has HAS_ROLE IT Admin (since 2026-02-01, no expiry) → GRANTS it.
2. **Release bank payments** comes from Ibrahim Nasser → MEMBER_OF → Cash Desk → MEMBER_OF → Treasury, which has HAS_ROLE Treasury Operator (since 2026-02-01, no expiry) → GRANTS it.
