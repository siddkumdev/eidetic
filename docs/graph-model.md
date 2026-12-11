# The graph model

Eidetic keeps one company's access in a Relate graph. That covers who belongs to which team, which roles each person or team holds, and what each role allows. Alongside it sit the separation-of-duties rules and every past decision about access. The committed store is `data/seed`. To query it, see [explore.md](explore.md).

```mermaid
flowchart LR
  Person -- MEMBER_OF --> Team
  Team -- "MEMBER_OF (nested)" --> Team
  Person -- HAS_ROLE --> Role
  Team -- HAS_ROLE --> Role
  Role -- GRANTS --> Permission
  Permission -- PART_OF --> Risk
  Role -- OWNED_BY --> Person
  Request -- BY --> Person
  Request -- FOR --> Role
  Request -- TRIGGERS --> Risk
  Decision -- ON --> Request
  Decision -- DECIDED_BY --> Person
  Decision -- CITES --> Decision
  Vendor -- CREATED_BY --> Person
  Payment -- TO --> Vendor
  Payment -- RUN_BY --> Person
```

## What is in the committed store

There are 645 nodes and 987 relationships.

| Node | Count | Properties |
|---|---|---|
| Person | 300 | `id`, `name`, `title`, `dept` |
| Team | 40 | `id`, `name`, `level` (0 is the company, 3 the smallest teams) |
| Role | 18 | `id`, `name`, `system` |
| Permission | 22 | `id` (an SAP transaction code such as `FK01`, or a system right such as `okta.groups.manage`), `name`, `system` |
| Risk | 6 | `id`, `name`, `severity` (`high` or `medium`), `why` |
| Request | 10 | `id`, `at` (date), and `note` (the ticket) on requests recorded through Eidetic |
| Decision | 10 | `id`, `outcome` (`approved` or `denied`), `reason`, `conditions`, `decided_at`, `expires`, `seal` (SHA-256 chain, see `eidetic/seal.py`), `embedding` (256 numbers from `check.embed`, in the `decision_vec` vector index; full-text search uses `decision_text`) |
| Vendor | 25 | `id`, `name`, `created_at` (date): a supplier set up in SAP with FK01 |
| Payment | 214 | `id`, `amount` (whole dollars), `paid_at` (date): one line of a weekly F110 payment run |

| Relationship | Count | Meaning |
|---|---|---|
| `MEMBER_OF` | 360 | A person is in a team, or a team sits inside a larger one. A person is at most 4 steps from the company |
| `HAS_ROLE` | 59 | A person or a whole team holds a role. Carries `since`, `expires`, and `decision_id` when a decision granted it |
| `GRANTS` | 35 | A role includes a permission |
| `PART_OF` | 12 | A permission is one half of a forbidden pair. Each of the 6 risks has exactly two |
| `OWNED_BY` | 18 | Who is responsible for a role |
| `BY`, `FOR` | 10 each | Who asked, and for which role |
| `TRIGGERS` | 7 | The risks a request would have created |
| `ON` | 10 | The request a decision answers |
| `DECIDED_BY` | 10 | Who decided |
| `CITES` | 3 | An earlier decision this one relied on |
| `CREATED_BY` | 25 | Who set up the supplier |
| `TO`, `RUN_BY` | 214 each | Which supplier was paid, and who released the payment |

## Why it is shaped this way

**Teams hold roles, not just people.** This is how most companies grant access: everyone in Accounts Payable gets Vendor Admin. It is also why risks hide. A person can get one half of a forbidden pair through a team three levels up and the other half through a different team. No single grant looks risky, which is why a list of each person's own grants misses it. The query follows `MEMBER_OF` up to five levels (`-[:MEMBER_OF]->{0,5}`), so it finds both halves wherever they come from. In the comparison in [eval/RESULTS.md](../eval/RESULTS.md), the only requests Claude missed when reading the same data as files were these nested cases.

**Risks are nodes, linked to the two permissions they forbid.** Adding a rule is one node and two `PART_OF` relationships. Checking a request is one path: from what the person holds, through the risk, back to what the role would add.

**Decisions are nodes, not log lines.** A decision connects to the request it answers, and through that to the person, the role and the risks. So "what was decided before on this risk" is a query, not a search through notes. `CITES` records which earlier decisions a reviewer relied on. The next reviewer can follow the reasoning back (`-[:CITES]->+`), and decisions that are often relied on rank higher.

**An approval writes the access it grants.** Approving creates the `HAS_ROLE` relationship with `decision_id` on it, in the same transaction as the decision. Every grant made through Eidetic therefore points to why it exists and when it ends. Expired grants stay in the graph with their dates, and every query asks what was in force on a given day.

**Why a stamp and not an edge.** A relationship cannot point at another relationship, so linking the decision to the grant it made would need a `Grant` node between holder and role, and every route query would gain a hop. The grant carries the decision's id instead. Queries that follow it start from the decision's request and its role (`CUT["decision"]` in `eidetic/queries.py`), so they look at that role's few grants rather than every `HAS_ROLE` in the store.

**Transactions sit next to access.** A `Payment` points to its supplier and to who released it, and the supplier points to who created it. "Used both halves" is then a closed loop, `(p)<-[:RUN_BY]-(:Payment)-[:TO]->(:Vendor)-[:CREATED_BY]->(p)`, and "who could have made this payment alone" is the company-wide scan run on the payment's date. Only supplier and payment records are loaded, so this covers RISK-01; journal, payroll or Okta logs would cover the others the same way.

**Dates are dates.** `since`, `expires` and `decided_at` are stored as Cypher `date` values and compared with `date($asOf)`. That makes the sample company's "today", 10 December 2026, a parameter, so the same question gives the same answer whenever it is asked.

## Why Relate, and why a directory store

Relate runs inside the Python process, so it needs no server, account or API key. `pip install -r requirements.txt` is the whole setup.

The store is a directory, not a single `.rl` file, for two reasons:

- **It can be read while it is being written.** `.mcp.json` starts Relate's own MCP server on `data/work` with `--read-only=live`. Claude can explore the graph while the page or `decide` records new decisions, and it sees them without a restart. A single file would be locked by the writer.
- **It is plain JSON.** `RELATE_SNAPSHOT_FORMAT=json` makes `data/seed/graph.json` a JSON file (one 186 KB line, so use a JSON viewer or `python -m json.tool`), and `git diff` shows what a change did to the graph.

The source data is in `data/csv`. `python -m eidetic build --force` rebuilds the store from it, and `python -m eidetic reset` copies `data/seed` to `data/work`, the copy the page and commands write to.
