# Eidetic

Before you grant access, see what it combines with and what you decided last time.

Eidetic is being built for the Relate by Neo4j Hackathon (December 2026). It uses
[Relate](https://github.com/relatedb/relate), an embedded graph database, to find risky permission
combinations that a new role would create, including ones inherited through nested teams.

**Status: work in progress.** `check`, `decide`, the Claude Code integration and the measured
comparison work. The user interface is not written yet.

## Try it

Needs Python 3.11 or newer. No API key.

```
pip install -r requirements.txt
python -m eidetic check "Priya Nair" "Payment Approver"
```

Part of the output:

```
RISK  RISK-01 Fake supplier  (high)
      One person could create a supplier and pay it
      Would gain: approve_payment
      Already has: create_supplier
      Route: Priya Nair -> AP Processing -> Accounts Payable -> Vendor Admin -> create_supplier

PAST DECISIONS ON RISK-01
  DEC-0002  approved  2026-09-14  Omar Reyes, Payment Approver  (same role, same team, same department)  [cited 1x | cites DEC-0001]
      reason: Month-end cover during leave
```

Other things to try: `check "Marcus Bell" "Buyer"` (a conflict that already exists),
`check "Olga Petrov" "Journal Approver"` (two routes to one risk) and
`check "Quinn Parker" "AP Superuser"` (a role that is risky by itself).
Add `--json` for machine-readable output.

## Decide, then recall

A person makes the decision; `decide` saves it with the reason, conditions, expiry and the past
decisions it relied on. Set the expiry to a date within the next year.

```
python -m eidetic decide "Priya Nair" "Payment Approver" --outcome approved --approver "Dana Whitfield" --reason "Cover for two weeks of leave" --conditions "Second approver over 5000" --expires 2026-12-24 --cites DEC-0002
python -m eidetic check "Priya Nair" "Payment Approver"
```

The second `check` lists the new decision. `python -m eidetic reset` removes it again.

`decide` repeats the risk check itself and saves everything in one transaction, or nothing. It refuses:
- people deciding their own request, or a reason under 10 characters
- an approval without an expiry within 365 days
- an approval that creates a risk but states no conditions
- citing a decision that does not exist, or a role already held with no expiry

**Limits:** there is no login, so the approver's name is not verified. A request that raises no risk
is saved, but later checks list past decisions only under a risk. Each check shows at most five
past decisions per risk, closest first.

## Use it with Claude Code

Ask in plain English; Claude runs the check, asks for your decision and saves it.

1. Install the `relate` program from [relatedb.ai](https://relatedb.ai). `pip` does not include it.
2. In the project folder, with the Python environment that has the requirements active:
   ```
   python -m eidetic reset
   claude
   ```
3. Approve the `relate` MCP server when Claude Code asks.
4. Ask, for example, "Should Priya Nair get Payment Approver?" and then "Could anyone else in
   that team take the role without the same risk?"

`.claude/skills/eidetic/SKILL.md` tells Claude how to run `check` and `decide`. `.mcp.json` starts
Relate's MCP server on `data/work`, read-only and live, so Claude can explore the graph and sees
new decisions without a restart. Run `reset` first: the server does not start without that folder.
Claude writes only through `decide`. "Never choose the outcome" is an instruction to Claude, not
something the code can enforce.

**Claude Desktop** can explore the graph (without the skill). Run `reset`, then add this to its
configuration with your own absolute path (on Windows, write each `\` as `\`):

```json
{ "mcpServers": { "eidetic": { "command": "relate",
  "args": ["serve", "--database", "/absolute/path/to/eidetic/data/work", "--mcp", "stdio", "--read-only=live"] } } }
```

## Measured against Claude alone

24 test requests, answered by Eidetic's query, by Claude reading the same CSV files, and by Claude
allowed to write and run code. Full table and warnings: [eval/RESULTS.md](eval/RESULTS.md).

**All three got every request right.** At this size (300 people, written rules) the graph was not
more accurate than Claude. What differed was the cost of an answer: the query took a few
milliseconds and used no language model; Claude took about 9 seconds and 21,000 tokens reading the
files, and about 20 seconds and 64,000 tokens with code. That compares the `check` command, not
asking through Claude Code, which uses Claude too.

```
python -m eidetic eval
```

re-scores Eidetic offline and rewrites the table from the saved Claude answers. To ask Claude again,
delete `eval/out/files` or `eval/out/code` and add `--claude files` or `--claude code` (uses your
Claude allowance).

## How it uses Relate

**Mode: directory.** A directory store lets a read-only Relate MCP server keep running while new
decisions are written, whereas a single file is locked. In JSON format, the saved graph is also
readable on GitHub.

**Where the data lives**
- `data/seed/` is the committed store. `data/seed/graph.json` holds the graph.
- `data/work/` is your working copy, made on first use. `python -m eidetic reset` restores it.
- `data/csv/` is the source data. `python -m eidetic generate` and
  `python -m eidetic build --force` recreate the CSV files and the store.

**What the graph holds**

```
(Person)-[:MEMBER_OF]->(Team)-[:MEMBER_OF]->(Team)
(Person or Team)-[:HAS_ROLE {since, expires}]->(Role)-[:GRANTS]->(Permission)-[:PART_OF]->(Risk)
(Decision)-[:ON]->(Request)-[:TRIGGERS]->(Risk)
(Request)-[:BY]->(Person)   (Request)-[:FOR]->(Role)
(Decision)-[:CITES]->(Decision)   (Decision)-[:DECIDED_BY]->(Person)   (Role)-[:OWNED_BY]->(Person)
```

`check` walks team membership to find where a right really comes from, then reads past decisions
on the same risk and the links between them. The queries are in `eidetic/queries.py`.

**Tests:** `python -m unittest`

All people, the company and the data are invented. The risk pairs are examples of separation of duties.

## Tools

Built during the hackathon with Relate 1.5.0 and Python, with substantial help from Claude Code
(Anthropic), which wrote much of the code under my direction.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
