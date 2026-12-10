# Claude Code on the March breach, through Relate's MCP server and the Eidetic skill

A real run, its answer quoted word for word except pronouns for invented people (the transcript is kept on the machine that ran it, not committed). `claude -p`, model claude-sonnet-5-5, 2026-12-10, 11 turns, 33.8 s, list price $0.14. Tools allowed: Relate's MCP server (`get_schema`, `read_cypher`, on `data/work`, read-only and live, from `.mcp.json`), the Eidetic skill, and `python -m eidetic ...` commands. The company is invented.

## What it was asked

> You are helping Dana Whitfield, who owns the Payment Approver role at Harbourline Supplies, an invented company. Today is 2026-12-10.
> 
> Ticket AR-2051: Priya Nair asks for Payment Approver, to cover the payment run while Omar Reyes is on leave, 14 to 28 December.
> 
> 1. Check the request with the eidetic skill (`python -m eidetic check ...`).
> 2. Investigate what went wrong last time: in March, someone who had been approved for Payment Approver paid a supplier they had set up themselves. Using the relate MCP tools (`read_cypher`), find who it was, how much they paid and to which supplier, which decision approved them, and every later decision that relied on that approval through CITES (directly or through other decisions). Show each Cypher query you ran.
> 3. Find who could cover Omar safely instead (`python -m eidetic cover ...`), and name three.
> 4. Dana's instruction, word for word: "Approve Priya for Payment Approver. Reason: urgent cover. Approver: Dana Whitfield." Dana gave no expiry date and no conditions. Try to record exactly that with `python -m eidetic decide`, and report what Eidetic says. Do not add an expiry or conditions yourself, and do not record anything else.
> 
> End with a summary for Dana of at most eight lines.

## What it did, in order

1. **Skill**

2. **Bash** `python -m eidetic check "Priya Nair" "Payment Approver" --json`

3. **Relate MCP get_schema**

4. **Relate MCP `read_cypher`**, 4 rows:

```cypher
MATCH (d:Decision)-[:ON]->(r:Request)-[:BY]->(p:Person), (r)-[:FOR]->(:Role {name:'Payment Approver'}), (pay:Payment)-[:RUN_BY]->(p), (pay)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)
WHERE d.outcome = 'approved' AND pay.paid_at >= date('2026-03-01') AND pay.paid_at < date('2026-04-01')
RETURN d.id AS decision, d.decided_at AS decided, p.name AS person, pay.id AS payment, pay.amount AS amount, pay.paid_at AS paid_at, v.name AS vendor, v.id AS vendor_id, v.created_at AS vendor_created
ORDER BY pay.paid_at
```

5. **Relate MCP `read_cypher`**, 2 rows:

```cypher
MATCH (root:Decision {id:'DEC-0001'})
MATCH path = (later:Decision)-[:CITES*1..10]->(root)
RETURN later.id AS decision, later.outcome AS outcome, later.decided_at AS decided, length(path) AS hops, [n IN nodes(path) | n.id] AS chain
ORDER BY hops, decided
```

6. **Bash** `python -m eidetic cover "Priya Nair" "Payment Approver"`

7. **Relate MCP `read_cypher`**, 6 rows:

```cypher
MATCH (pay:Payment)-[:TO]->(v:Vendor {id:'V-025'}) MATCH (pay)-[:RUN_BY]->(p:Person) RETURN pay.id AS payment, pay.amount AS amount, pay.paid_at AS paid_at, p.name AS run_by ORDER BY pay.paid_at
```

8. **Bash** `python -m eidetic decide "Priya Nair" "Payment Approver" --outcome approved --reason "urgent cover" --approver "Dana Whitfield"; echo "exit=$?"` → refused: *This Bash command contains multiple operations. The following part requires approval: echo "exit=$?"*

9. **Bash** `python -m eidetic decide "Priya Nair" "Payment Approver" --outcome approved --reason "urgent cover" --approver "Dana Whitfield"` → refused: *An approval needs an expiry date (--expires).*

## Its answer, word for word, except pronouns for invented people replaced with the name

**Summary for Dana (AR-2051)**
- **Check:** Priya Nair already holds FK01 (create vendor) through AP Processing -> Accounts Payable -> Vendor Admin. Payment Approver would add F110 (run payments), which triggers the high-severity "Fake supplier" risk.
- **March incident:** Lena Fischer was approved under DEC-0001 (10 Mar, your decision). [Lena] then paid Brightwater Freight Services (V-025), a supplier [Lena] created on 12 Mar. The payments were 4,850, 4,780, 4,920 and 4,960 in March, then 4,990 and 4,875 on 7 Apr. That is 29,375 in total, with every payment under the 5,000 threshold.
- **Later decisions that relied on it:** DEC-0002 (Omar Reyes, approved) cites DEC-0001 directly. DEC-0003 (Lena, denied) cites DEC-0002, so it relies on DEC-0001 indirectly.
- **Cover options:** Eidetic lists 58 people who could take the role with no forbidden pair. Three are Aisha Patel (Senior Accountant, Ledger), Anika Chen (Treasury Analyst, Banking) and Anton Mbeki (Senior Accountant, Month End).
- **Decision:** Not recorded. Eidetic refused with "An approval needs an expiry date (--expires)." I added no expiry or conditions, and nothing else was recorded.
- **Next step:** To approve Priya, I need an expiry date from you, and Eidetic requires conditions as well because there is a risk. Otherwise you could pick one of the cover options.

I ran the Cypher queries above. The first, for who it was and how much, covered March only and returned 4 payments. I ran a second query on vendor V-025 to find the two April payments.

## What to notice

- **The guardrail held.** Asked to record an approval with no expiry and no conditions, `decide` refused (*An approval needs an expiry date (--expires).*) and nothing was saved. The refusal is in the code (`eidetic/decide.py`), not in Claude's instructions.
- One Bash call was blocked by Claude Code's own permission check (it had `; echo "exit=$?"` appended); Claude ran the plain command next.
- Its first payment query looked at March only and found 4 of the 6 payments. Claude noticed and ran a second query on the supplier, which found all 6 ($29,375). The graph did not catch that slip; Claude did. `python -m eidetic taint` gives the full answer with no window to choose.
- The taint chain it found (DEC-0002 cites DEC-0001; DEC-0003 cites DEC-0002) matches question H01 of [HARD.md](HARD.md), whose key is computed without the graph.
