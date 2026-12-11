# Explore the graph yourself

Every query below runs as written against the committed store, `data/seed`, and the answers shown are what it returns. The store opens read-only, so you can't change it by accident. To see decisions you recorded yourself, use `data/work` instead.

What each node and relationship means is in [graph-model.md](graph-model.md).

## Two ways to run a query

**With the `relate` program** (from [relatedb.ai](https://relatedb.ai); `pip` does not include it):

```
relate -d data/seed --read-only -c "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label"
```

Run `relate -d data/seed --read-only` with no query to get an interactive shell.

**With Python only**, using the project's requirements:

```
python -c "from eidetic import db; c = db.connect(db.SEED, read_only=True); print(db.rows(c, 'MATCH (n) RETURN count(n) AS nodes'))"
```

The sample company's "today" is 10 December 2026. Queries that depend on dates use `date('2026-12-10')`, so they match what the page and `python -m eidetic check` show.

## 1. Where does Priya's access really come from?

Priya Nair was never given Vendor Admin. The parent of Priya's team was. This query walks up the team tree (`{0,5}` means zero to five `MEMBER_OF` steps) to every role Priya ends up with that is half of a forbidden pair.

```cypher
MATCH path = (p:Person {name: 'Priya Nair'})-[:MEMBER_OF]->{0,5}(holder)-[:HAS_ROLE]->(r:Role)
             -[:GRANTS]->(perm:Permission)-[:PART_OF]->(risk:Risk)
RETURN [n IN nodes(path) | n.name] AS route, perm.id AS permission, risk.id AS risk
```

| route | permission | risk |
|---|---|---|
| Priya Nair → AP Processing → Accounts Payable → Vendor Admin → Create vendor → Fake supplier | FK01 | RISK-01 |

## 2. What would the request add?

Priya has asked for Payment Approver. This query finds any forbidden pair where Priya already holds one half and the requested role gives the other.

```cypher
MATCH (p:Person {name: 'Priya Nair'})-[:MEMBER_OF]->{0,5}(holder)-[:HAS_ROLE]->(:Role)
      -[:GRANTS]->(held:Permission)-[:PART_OF]->(risk:Risk)
      <-[:PART_OF]-(gain:Permission)<-[:GRANTS]-(:Role {name: 'Payment Approver'})
RETURN DISTINCT risk.id AS risk, risk.name AS name, held.id AS already_has, gain.id AS would_add
```

| risk | name | already_has | would_add |
|---|---|---|---|
| RISK-01 | Fake supplier | FK01 | F110 |

Eidetic's real version, with dates and every route, is `Q1_RISKS` in [eidetic/queries.py](../eidetic/queries.py).

## 3. Who already holds both halves today?

This checks all 300 people in one query. Both grants must be in force on the date.

```cypher
MATCH (p:Person)-[:MEMBER_OF]->{0,5}()-[h1:HAS_ROLE]->()-[:GRANTS]->(a:Permission)-[:PART_OF]->(risk:Risk),
      (p)-[:MEMBER_OF]->{0,5}()-[h2:HAS_ROLE]->()-[:GRANTS]->(b:Permission)-[:PART_OF]->(risk)
WHERE a.id < b.id
  AND all(h IN [h1, h2] WHERE h.since <= date('2026-12-10')
                          AND (h.expires IS NULL OR h.expires >= date('2026-12-10')))
RETURN DISTINCT p.name AS person, risk.id AS risk, risk.name AS name ORDER BY person
```

| person | risk | name |
|---|---|---|
| Ibrahim Nasser | RISK-06 | Self-granted access |
| Marcus Bell | RISK-02 | Self-approved purchase |

Ibrahim gets one half through Cash Desk → Treasury and the other through Infrastructure. Neither team's grant looks risky on its own. Drop the date check and Hugo Marin, Lena Fischer and Omar Reyes appear as well: their approvals have expired.

## 4. What was decided before on this risk, and what did each decision rely on?

```cypher
MATCH (d:Decision)-[:ON]->(q:Request)-[:TRIGGERS]->(:Risk {id: 'RISK-01'}),
      (q)-[:BY]->(p:Person), (d)-[:DECIDED_BY]->(a:Person)
OPTIONAL MATCH (d)-[:CITES]->(c:Decision)
RETURN d.id AS decision, p.name AS person, d.outcome AS outcome, d.reason AS reason,
       a.name AS decided_by, collect(c.id) AS relied_on ORDER BY decision
```

| decision | person | outcome | reason | decided_by | relied_on |
|---|---|---|---|---|---|
| DEC-0001 | Lena Fischer | approved | Cover while the AP lead was on leave | Dana Whitfield | |
| DEC-0002 | Omar Reyes | approved | Month-end cover during leave | Dana Whitfield | DEC-0001 |
| DEC-0003 | Lena Fischer | denied | No second approver available this period | Dana Whitfield | DEC-0002 |

## 5. Follow a chain of reasoning back

`->+` follows `CITES` one or more steps back.

```cypher
MATCH path = (:Decision {id: 'DEC-0003'})-[:CITES]->+(older:Decision)
RETURN [d IN nodes(path) | d.id] AS chain
```

| chain |
|---|
| DEC-0003, DEC-0002 |
| DEC-0003, DEC-0002, DEC-0001 |

## 6. Before you change a team's access, who does it reach?

This counts everyone who gets Vendor Admin through Accounts Payable, at any depth below it.

```cypher
MATCH (p:Person)-[:MEMBER_OF]->{1,5}(:Team {name: 'Accounts Payable'})-[:HAS_ROLE]->(:Role {name: 'Vendor Admin'})
RETURN count(DISTINCT p) AS people
```

The answer is **43**, Priya included. The page's "ways to remove the conflict" goes further and counts only the people who have no other route to the role.

## 7. Which roles break a rule all by themselves?

```cypher
MATCH (r:Role)-[:GRANTS]->(a:Permission)-[:PART_OF]->(risk:Risk)<-[:PART_OF]-(b:Permission)<-[:GRANTS]-(r)
WHERE a.id < b.id
RETURN r.name AS role, risk.id AS risk, a.id AS one_half, b.id AS other_half
```

| role | risk | one_half | other_half |
|---|---|---|---|
| AP Superuser | RISK-01 | F110 | FK01 |

## 8. Which access exists because of a decision?

An approval writes the grant with the decision's id on it, so every grant made through Eidetic leads back to the decision behind it.

```cypher
MATCH (holder)-[h:HAS_ROLE]->(r:Role) WHERE h.decision_id IS NOT NULL
RETURN holder.name AS holder, r.name AS role, h.decision_id AS granted_by, toString(h.expires) AS until
ORDER BY until
```

| holder | role | granted_by | until |
|---|---|---|---|
| Lena Fischer | Payment Approver | DEC-0001 | 2026-04-10 |
| Hugo Marin | Purchase Order Approver | DEC-0009 | 2026-09-30 |
| Omar Reyes | Payment Approver | DEC-0002 | 2026-10-14 |
| Marcus Bell | Purchase Order Approver | DEC-0010 | 2027-07-31 |
| Tara Nguyen | Purchase Order Approver | DEC-0005 | 2027-07-31 |
| Dana Whitfield | Journal Approver | DEC-0006 | 2027-07-31 |
| Sven Aalto | Treasury Operator | DEC-0004 | 2027-07-31 |

## 9. How deep does the team tree go?

```cypher
MATCH path = (:Team {name: 'AP Processing'})-[:MEMBER_OF]->+(top:Team)
WHERE NOT (top)-[:MEMBER_OF]->()
RETURN [t IN nodes(path) | t.name] AS up_the_tree
```

| up_the_tree |
|---|
| AP Processing, Accounts Payable, Finance, Harbourline Supplies |

## 10. Who paid a supplier they created themselves, and on whose approval?

```cypher
MATCH (p:Person)<-[:RUN_BY]-(pay:Payment)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)
MATCH (p)-[h:HAS_ROLE]->(:Role)-[:GRANTS]->(:Permission {id: 'F110'})
WHERE h.since <= pay.paid_at <= h.expires
RETURN p.name AS person, v.name AS supplier, count(pay) AS payments, sum(pay.amount) AS total,
  max(pay.amount) AS largest, h.decision_id AS paying_allowed_by
```

| person | supplier | payments | total | largest | paying_allowed_by |
|---|---|---|---|---|---|
| Lena Fischer | Brightwater Freight Services | 6 | 29375 | 4990 | DEC-0001 |

## See your own decisions

Record a decision in the page (`python -m eidetic ui`) or with `python -m eidetic decide`, then run query 4 or 8 on `data/work` instead of `data/seed`. Your decision is there, with its reason and whatever you cited. `python -m eidetic reset` puts `data/work` back to the committed state.
