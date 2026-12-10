# Eidetic

Before you grant access, see what it combines with and what you decided last time. After you grant
it, see whether anyone used both halves.

**[Try it in your browser](https://siddkumdev.github.io/eidetic/demo/)**: no install. Relate runs in the
tab, compiled to WebAssembly (`@relate/relate-wasm`), with the same Cypher as the Python version below.

## Use case

**Who it is for:** the finance controller or IT lead who approves access at a company of a few
hundred people, without a dedicated identity-governance product, working from tickets and chat
messages. Two things go wrong there. A person already gets half of a forbidden pair through a team
two or three levels up, so the request looks harmless. And the reasons and conditions of last
quarter's decision on the same risk are in someone's inbox, so each reviewer starts from nothing.

It matters because the loss is real and slow to surface. Fraud examiners put the median occupational
fraud at $104,000, running about 12 months before anyone finds it, and fake-supplier and false-invoice
schemes are about a fifth of cases (ACFE, *Report to the Nations*, 2026). A city comptroller in Dixon,
Illinois, who controlled both sides of its money, took $53.7 million over two decades; it surfaced only
when a colleague covered the work during a leave
([US Department of Justice](https://www.justice.gov/usao-ndil/pr/former-dixon-comptroller-rita-crundwell-sentenced-nearly-20-years-federal-prison-537)).

Eidetic answers both from one graph. It uses [Relate](https://github.com/relatedb/relate), an
embedded graph database, to find the risky combinations a new role would create, including ones
inherited through nested teams, and keeps every decision, who made it and why, in the same graph.
The reviewer still decides; Eidetic never recommends an outcome. Built for the Relate by Neo4j
Hackathon (December 2026).

## How it uses Relate

**Mode: directory, saved as JSON** (Python, `relate-db`). The live demo also runs in-memory in the
browser on `@relate/relate-wasm`, loaded from the same seed.

**Why this mode:**
- **It can be read while it is written.** A directory store lets Relate's own MCP server keep
  running read-only and live (`--read-only=live` in `.mcp.json`) while the page or `decide` writes
  new decisions; Claude sees each one without a restart. A single `.rl` file is locked by its writer.
- **You can inspect it without running anything.** With `RELATE_SNAPSHOT_FORMAT=json`, the
  committed graph is `data/seed/graph.json`, plain JSON you can open on GitHub or with any JSON
  tool.

**What the graph models**

```
(Person)-[:MEMBER_OF]->(Team)-[:MEMBER_OF]->(Team)
(Person or Team)-[:HAS_ROLE {since, expires}]->(Role)-[:GRANTS]->(Permission)-[:PART_OF]->(Risk)
(Decision)-[:ON]->(Request)-[:TRIGGERS]->(Risk)
(Request)-[:BY]->(Person)   (Request)-[:FOR]->(Role)
(Decision)-[:CITES]->(Decision)   (Decision)-[:DECIDED_BY]->(Person)   (Role)-[:OWNED_BY]->(Person)
(Vendor)-[:CREATED_BY]->(Person)   (Payment)-[:TO]->(Vendor)   (Payment)-[:RUN_BY]->(Person)
```

`check` walks team membership to find where a right really comes from, then reads past decisions
on the same risk and the links between them. The queries are in `eidetic/queries.py`.

**Explore it yourself:** [docs/explore.md](docs/explore.md) has ten copy-paste queries with their
answers, from "where does Priya's access come from" to "who already holds both halves today".
[docs/graph-model.md](docs/graph-model.md) has the diagram, counts, properties and why the graph is
shaped this way.

**Tests:** `python -m unittest`

All people, the company and the data are invented. The systems (SAP S/4HANA, Workday, Okta,
Salesforce, Kyriba) and SAP transaction codes are named only so the sample reads like a real
company's access data; nothing here comes from those products. The risk pairs are examples of separation of duties.

## Setup and run

Needs Python 3.11 or newer. No API key.

```
pip install -r requirements.txt
python -m eidetic check "Priya Nair" "Payment Approver"
```

Part of the output:

```
RISK  RISK-01 Fake supplier  (high)
      One person could create a supplier and pay it
      Would gain: F110 (Run automatic payments)
      Already has: FK01 (Create vendor)
      Route: Priya Nair -> AP Processing -> Accounts Payable -> Vendor Admin -> FK01

WAYS TO REMOVE RISK-01
  removes it  Take Priya Nair out of AP Processing
               Only Priya Nair, who loses every role that comes through AP Processing: AP Clerk, Vendor Admin
  removes it  Take Vendor Admin away from Accounts Payable
               42 people lose Vendor Admin: Aisha Ito, Aisha Singh, Amara Ito and 39 more

PAST DECISIONS ON RISK-01
  DEC-0002  approved  2026-09-14  Omar Reyes, Payment Approver  (same role, same team, same department)  [cited 1x | cites DEC-0001]
      reason: Month-end cover during leave
```

Other things to try: `check "Marcus Bell" "Buyer"` (a conflict that already exists),
`check "Olga Petrov" "Journal Approver"` (two routes to one risk) and
`check "Quinn Parker" "AP Superuser"` (a role that is risky by itself).
Add `--json` for machine-readable output.

Each risk also lists the single changes that would remove it, and who else each change takes access
from. A change counts only if every route runs through it, so for Olga, who reaches the risk through
two teams, taking her out of one team is marked "not enough".

To find everyone who **already** holds both halves of a forbidden pair, across the whole company:

```
python -m eidetic scan --as-of 2026-12-10
```

It finds Marcus Bell (one half granted by an earlier decision) and Ibrahim Nasser, who gets each
half through a different team. Give an earlier `--as-of` to see who held both halves on that day.

## Catch the money that already moved

Holding both halves is a risk; using them is a loss. The sample company also has 25 suppliers and 214
payments (invented, $4.99 million in all), linked in the graph to who created each supplier and who
released each payment. `scan` puts first the people who did both:

```
USED BOTH HALVES  Lena Fischer created Brightwater Freight Services on 2026-03-12 and paid it 6 times, 29,375 in all
```

Lena was approved as Payment Approver in March (DEC-0001) on condition of a second approver on payments
over 5,000. All six payments were under it. And when Priya asks for the same role today, the ledger of
past decisions says so beside DEC-0001: *Afterwards: 6 payments to a supplier Lena created, $29,375,
the largest $4,990*, and beside DEC-0002, which relied on it: *Relied on DEC-0001, which went wrong*.

An investigator's question, answered from the dates on every grant:

```
python -m eidetic payment PAY-0043
```

lists everyone who could have created a supplier and paid it alone on the day that payment went out,
and how each held both halves. For a payment in September it finds Omar Reyes, covering under DEC-0002,
who held both halves but paid a supplier someone else created.

This is the fraud Lena's case was planted to show; the check in
[eval/RESULTS.md](eval/RESULTS.md#whole-company-checked-against-plain-python) is that a plain-Python
reference, which never touches the graph, finds the same people holding both halves as Relate does for
all 300 people on all 46 payment dates, and the same six payments.

## See it in your browser

The [live demo](https://siddkumdev.github.io/eidetic/demo/) is this same page built as static files by
`python -m eidetic site` into `docs/demo`: the seed graph as JSON, the queries from `eidetic/queries.py`,
and `eidetic/static/api.js`, which answers the page's calls on relate-wasm instead of the Python server.
Decisions recorded there last until you reload. Locally:

```
python -m eidetic ui
```

Then open http://127.0.0.1:8457/. On the left are twelve access requests waiting at the sample
company. Pick one and a single screen shows:

- **The request and a one-line verdict**: what approving it would let the person do.
- **The routes**: how they would end up holding both halves of the forbidden pair, through nested
  teams and roles. Each line is labelled (member of, part of, has role, includes), and the same
  routes are written out in plain sentences underneath. Click a line to see where that step comes from.
  **Show the query** displays the Cypher that found them, and **Replay** draws the routes again step by
  step, lighting up the matching line of the query.
- **Ways to remove the conflict**: each single change that would remove it, marked "removes it" or
  "not enough alone", with how many other people would lose access. Point at one to see the line it cuts.
- **Decided before on this risk**: past decisions by id, closest first, with who decided, why, and
  why each ranks where it does (same role, same team, how often it was relied on). Cite the ones you rely on.
- **Your decision**: approve or deny with a reason. It is saved in the graph with the decisions you cited,
  you get a receipt with its id, and the next request on the same risk shows it above.

- **Under the hood**: how Relate answered, from its own `PROFILE` of the query. The time to answer,
  the plan step by step (index seeks, the walk up the team tree, the decision lookup) with rows,
  database hits and time for each, and every record in the store drawn as a constellation, grouped
  by kind, with the ones on the returned routes lit and joined. **Whole company** shows the same for
  the company-wide scan.

**Check anyone** at the bottom of the list checks any person and role. **Conflicts today** opens with
the money that already moved (payments to a supplier the payer created), each payment with a
**Who could have done this alone?** look-back, then everyone who holds a forbidden pair, with their
routes, on any date you pick; approve a risky request and today's count goes up. **Whole company graph** shows everyone, faded, then zooms into the open request.

![Priya's request in the browser view](docs/screen.jpg)

The page uses only Python's standard library and works on `data/work`, like the commands. It
listens on 127.0.0.1 only. The company graph tab loads
[force-graph](https://github.com/vasturiano/force-graph) (MIT) from a CDN, so it needs an internet
connection; the rest works offline. The page uses IBM Plex Sans and Mono (SIL Open Font License,
included in `eidetic/static/fonts`). Use `--port` if 8457 is taken.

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

In the demo video, Claude Code answers "Does Ibrahim Nasser hold both halves of any forbidden pair
today?" with one Cypher query through this MCP server, walking two nested team chains, and gets the
same routes as `scan`. The query and answer are in [eval/agent_run.md](eval/agent_run.md).

**Claude Desktop** can explore the graph (without the skill). Run `reset`, then add this to its
configuration with your own absolute path (on Windows, use `/` in the path, or write each `\` as `\\`):

```json
{ "mcpServers": { "eidetic": { "command": "relate",
  "args": ["serve", "--database", "/absolute/path/to/eidetic/data/work", "--mcp", "stdio", "--read-only=live"] } } }
```

## Measured against Claude alone

24 test requests, answered by Eidetic's query, by Claude reading the same CSV files, and by Claude
allowed to write and run code. Full table and warnings: [eval/RESULTS.md](eval/RESULTS.md).

**Eidetic and Claude with code got all 24 right; Claude reading the files got 22.** Its two misses
(E08, E17) both answered "no risk" where the conflicting permission was inherited through three
levels of nested teams. That is one run of one model, so treat it as a hint, not a finding. What
differed every time was the cost of an answer: the query took a few milliseconds and used no
language model; Claude took about 8 seconds and 21,000 tokens reading the files, and about 18
seconds and 69,000 tokens with code. That compares the `check` command, not asking through Claude
Code, which uses Claude too. (The token counts include cached input, which is billed at a lower
rate, so the code runs used more tokens but cost less.)

Why the two misses matter:
- **They are the case the tool exists for.** Nested-team inheritance is where a request looks
  harmless and is not, for a person reading the records as much as for a model.
- **They failed in the unsafe direction.** Both answers said "no risk", which is the answer that
  gets an approval through. A false alarm costs a second look; a missed conflict lets the
  fraud the rule exists to stop go through.
- **A company has more than 24 questions.** `scan` checks all 300 people against every rule in one
  query, in about a tenth of a second, offline. Asking Claude about each person instead, at about 18 seconds
  each, would take an hour and a half, and the answers could differ between runs.

```
python -m eidetic eval
```

re-scores Eidetic offline and rewrites the table from the saved Claude answers. To ask Claude again,
delete `eval/out/files` or `eval/out/code` and add `--claude files` or `--claude code` (uses your
Claude allowance).

## Where the data lives
- `data/seed/` is the committed store. `data/seed/graph.json` holds the graph.
- `data/work/` is your working copy, made on first use. `python -m eidetic reset` restores it.
- `data/csv/` is the source data. `python -m eidetic generate` and
  `python -m eidetic build --force` recreate the CSV files and the store.

## Tools

Built during the hackathon with Relate 1.5.0, Python and, in the browser view,
force-graph 1.52.1 and the IBM Plex typefaces, with substantial help from Claude Code
(Anthropic), which wrote much of the code under my direction.

The demo video is real footage of the page, driven by `video/record.mjs` (Playwright) and edited
in Remotion, with a music bed synthesised by `video/music.py`. Its outro and easing are adapted from
[video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) by Wei Yihao (Apache-2.0); see
`video/NOTICE.md`. How to remake it is in `video/SCRIPT.md`.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
