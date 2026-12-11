# Eidetic

[![tests](https://github.com/siddkumdev/eidetic/actions/workflows/ci.yml/badge.svg)](https://github.com/siddkumdev/eidetic/actions/workflows/ci.yml)

**Before you grant access, see what it combines with and what you decided last time.** A
separation-of-duties checker with a memory, on [Relate](https://github.com/relatedb/relate), Neo4j's embedded graph database.

**Try it live, nothing to install** (Relate runs in your browser tab):
**[Live demo](https://siddkumdev.github.io/eidetic/demo/)** · **[Video (1:44)](https://youtu.be/BbFthOAnzTw)** · [Guided tour](https://siddkumdev.github.io/eidetic/demo/?step=0) · [Real AWS IAM lab](https://siddkumdev.github.io/eidetic/demo/?world=iam-vulnerable&ticket=IAM-100) ·
[Agent firewall](https://siddkumdev.github.io/eidetic/demo/?step=5) · **[Judges: 1, 5 or 15 minutes](JUDGES.md)**

[Graph model](docs/graph-model.md) · [Eval](eval/RESULTS.md) · [Hard eval](eval/HARD.md) · [10,000 people](eval/FRONTIER.md) · [Agent run](eval/agent_incident.md)

![Priya's request for Payment Approver: two routes meet at a red lock on RISK-01 Fake supplier, with CUT switches on each link and the year's payments along the bottom](docs/hero.png)

| | |
|---|---|
| [![The trace of DEC-0001: approved, supplier set up, paid six times for $29,375, cited by two later decisions, with the one Cypher query in the terminal](docs/shots/trace.png)](https://siddkumdev.github.io/eidetic/demo/?step=1) **The breach, traced.** One query follows DEC-0001 to the $29,375 paid to a supplier the same person set up, and to the two decisions that cited it. | [![Solve proves one change clears RISK-01, and the second-approver line is moved to $4,700](docs/shots/solve.png)](https://siddkumdev.github.io/eidetic/demo/?step=4) **Rehearsed, then rolled back.** Solve proves the smallest change that clears the risk; the $4,700 line shows six more payments would have needed a second approver. |
| [![The agent firewall: four proposals refused, blocked, blocked, allowed for a person to sign](docs/shots/agent.png)](https://siddkumdev.github.io/eidetic/demo/?step=5) **An agent, checked.** Four proposals go through the same rules and a rolled-back scan of the company: refused, blocked, blocked, allowed for a person to sign. | [![The AWS lab: an escalation pair on the board and the company audit's 12-change plan, proved 12 to 0](docs/shots/aws.png)](https://siddkumdev.github.io/eidetic/demo/?world=iam-vulnerable&ticket=IAM-101&tab=survey) **Real AWS IAM.** On BishopFox/iam-vulnerable, the company audit proves a 12-change plan clears all 12 escalation pairs. |

**One embedded graph, six jobs.** Times are from `python -m eidetic benchmark` on one laptop ([eval/FRONTIER.md](eval/FRONTIER.md)).

| Job | Relate feature | Measured |
|---|---|---|
| Find a conflict inherited through nested teams | Quantified path `-[:MEMBER_OF]->{0,5}` from one person and one role | 2.3 ms at 300 people, 12 ms at 10,000 |
| Recall what was decided, and what it led to | `CITES` paths between decisions, payments linked to suppliers | Tainted precedents in 0.7 ms |
| Rehearse a change before making it | Explicit transactions, always rolled back (a read-only connection refuses to commit) | Every fix on Priya's routes proved in 38 ms at 300 people |
| Clear the whole company | Exact search, then one rolled-back transaction that re-scans everyone | 0.5 s at 300 people; 12 → 0 on the AWS lab |
| Find past reasons in other words | Vector index and full-text index, fused by `SEARCH` in one Cypher query | Same hits in Python and the browser ([tests](tests/test_web.py)) |
| Let an agent read, but not decide | `relate serve --mcp --read-only=live`; writes only through `decide`'s rules | [A real Claude Code run](eval/agent_incident.md); [24 requests against Claude alone](eval/RESULTS.md) |

```
pip install -r requirements.txt
python -m eidetic ui
```

Then open http://127.0.0.1:8457/. Python 3.11+, no API key. Harbourline Supplies, the sample company, is invented.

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

**One embedded graph holds the whole context:** who belongs to which team and holds which role, the
payments that already went out, and every decision with its reason, its conditions and the older
decisions it `CITES`. The route walk, the precedent search (vector and full-text), the rolled-back
what-ifs and the decision history are all Cypher on that one store, in Python or in the browser, with
no server and no second database. Because decisions are written back, the next reviewer, and an AI
agent reading the graph through Relate's MCP server, start from what was decided last time instead of
from nothing. An agent can also propose: its proposals go through the same checks as a person's, and
on the page four of them are refused, blocked or sent to a person to sign
([the agent firewall](https://siddkumdev.github.io/eidetic/demo/?step=5)).

**Why not paste the CSVs into Claude?** On our [hard eval](eval/HARD.md) Claude got all 13 questions right
from the raw files, so the graph is not here because a model fails. It is here because a check that runs on every
request has to be the same every time, offline, in under half a second, for no tokens; because the rules
(an approval needs an expiry and conditions) are enforced in code; and because each decision is written back,
so the next check, and Claude through the Relate MCP server, read the same memory.

## How it uses Relate

**Mode: directory, saved as JSON** (Python, `relate-db`). The live demo also runs in-memory in the
browser on `@relate/relate-wasm`, loaded from the same seed.

**Why this mode:**
- **It can be read while it is written.** A directory store lets Relate's own MCP server keep
  running read-only and live (`--read-only=live` in `.mcp.json`) while the page or `decide` writes
  new decisions; Claude sees each one without a restart. A single `.rl` file is locked by its writer.
- **You can inspect it without running anything.** With `RELATE_SNAPSHOT_FORMAT=json`, the
  committed graph is `data/seed/graph.json`, plain JSON you can open with any JSON tool (it is one
  long line, so GitHub's viewer is not much help).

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
two teams, taking Olga out of one team is marked "not enough".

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
over 5,000. All six payments were under it. And when Priya asks for the same role today, the register of
past decisions says so beside DEC-0001: *Went wrong: while it was in force, Lena Fischer paid $29,375 to
Brightwater Freight Services, a supplier Lena Fischer set up*; beside DEC-0002, which relied on it: *Tainted:
relies on DEC-0001 through CITES*; and DEC-0003, which relied on DEC-0002, is marked too, with a red thread
drawn between them.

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

## The panel

One screen, drawn like a railway signal box, because separation of duties is an interlock: two levers
that must never both be pulled. The words on it are plain English; only the look is railway.

- **The routes** run from the requester to the requested role. Every route by which they already hold the
  other half of a forbidden pair is drawn through its nested teams and roles, and ends at a red **lock**.
  One sentence above the board says what is blocked and why, and never disagrees with it.
- **CUT switches** sit on each link a fix could remove. Hover one to see who would lose what; click it and
  Relate makes that cut inside a transaction, re-runs the check and rolls back. Switches stack into one
  transaction. **Solve** tries every set of up to 3 links, each in its own rolled-back transaction, and
  picks the one that takes access away from the fewest people. For the whole company (Company audit),
  an exact branch-and-bound search over every conflict route finds the cheapest plan of any size and proves
  it is cheapest; Relate then makes it in one rolled-back transaction and re-scans everyone. On the AWS
  world, where no 3 changes are enough, that is a proved 12-change plan. **Rehearse another change** grants the
  role to a whole team, or moves the person to another team, and lists every new forbidden pair it would
  create anywhere in the company.
- **Indirect escalation reach (via group or policy admin rights):** some permissions change access itself (`okta.groups.manage`, AWS
  `iam:AddUserToGroup`, `iam:AttachUserPolicy`, `iam:PutUserPolicy`). Eidetic has each holder use them on
  their own access, round after round, inside a rolled-back transaction, and lists the forbidden pairs that
  reaches. A static check cannot see these: on Harbourline all 10 IT admins could reach RISK-03 and RISK-06;
  on AWS, `privesc10` gets there in two steps. It is a worst case on purpose (any team, any existing policy),
  so the panel labels it as reach, not a conflict held today.
- **Sealed decisions:** every decision carries a SHA-256 seal over its facts and the seal before it,
  stored in the graph (Relate's Cypher has no hash function, so Python and the page compute it).
  `python -m eidetic verify` names the first decision edited outside Eidetic, and prints the chain head. On a
  fresh `data/work` (the seed's 10 decisions) the head is the seal on DEC-0010,
  `a1463f924b6615af11dca34946c37eeff08e0b6385053d2e9a713599c7189065`: compare it, and a chain re-sealed
  from scratch shows up too. `verify` itself only checks that the chain is consistent.
- **See what happened** (**Trace**): one Cypher query walks from the approval that went wrong, DEC-0001,
  to the supplier Lena set up, the six payments, and the two later decisions that cited it. Click a step
  for the part of the query that proves it, or run the whole query in the terminal.
- **The $5,000 line** on the payment strip is draggable. Relate re-counts, at each height, how many
  payments would need a second approver and how many payments to a supplier the payer set up it would
  have caught; payers who bunched three or more payments to one supplier just under the line are named.
  At $4,700 it catches all six of Lena's payments, and in this invented data no other payment.
- **Precedents**: past decisions on the same forbidden pair, with who decided and why. A red thread
  follows `CITES` from the approval that went wrong to every decision that relied on it. Search fuses
  Relate's vector index and full-text index in one Cypher query (see below). **What if this had been denied?** turns a past approval into a denial inside a
  rolled-back transaction and replays the year: which payments one person could no longer have made alone,
  which decisions stop resting on a bad precedent, and today's conflicts (often unchanged, and it says so).
- **Who can cover**: who else in the division could take the role. Each name is proved by granting the
  role in a rolled-back transaction and re-scanning that person.
- **Company audit**: everyone holding both halves of a forbidden pair on the chosen date, the money that
  moved, and **Solve** for the whole company.
- **Agent**: a scripted agent's proposals (labelled as scripted), each checked for real before anything is
  saved: by the same rules `decide` enforces, then inside a rolled-back transaction that scans the whole
  company. A blind approval is refused, a team-wide workaround is blocked (16 new forbidden pairs), asking
  for IT Admin instead is blocked by the rolled-back self-grant climb (no forbidden pair today, but its Okta
  group rights reach two), and the first safe cover found by Eidetic is allowed but still needs a person to sign.
- **Decide**: approve or deny with a reason, conditions and expiry. It goes into the graph with what it
  cites, and the working paper downloads as Markdown or JSON for the ticket.
- **Cypher** (backtick key): any read-only Cypher, with `PROFILE`, plus the queries from
  [docs/explore.md](docs/explore.md).
- **▸ Tour** is four short steps: each puts a spotlight on one control and says what clicking it does; you do the clicking.
  Links such as `?step=3` open one view directly (1 the trace, 2 the $4,700 line, 3 rewrite history, 4 Solve, 5 the agent, 6 Decide, 7 the audit).
  **? Guide** (key `?`) labels the seven parts of the screen, each with one thing to try.
- **Copy proof link** (next to Reset, once you rehearse something): the address then carries the request,
  the date, the pulled switches, the other change, the rewrite and the $ line. Whoever opens it gets the
  same rehearsal, re-run in a fresh rolled-back transaction in their own tab.

Every number on the panel comes from Relate, and every rehearsal is rolled back: the tests check that the
in-browser database answers exactly as the untouched Python store after all of them. Solve, the line,
Trace, the rewrite and the agent's verdicts each have a plain-Python answer key that never touches the
graph (`eidetic/hard.py`), and the Python and browser engines are compared call by call.

The [live demo](https://siddkumdev.github.io/eidetic/demo/) is the same panel built by
`python -m eidetic site` into `docs/demo`: each world's graph as JSON, the queries from
`eidetic/queries.py`, and `eidetic/static/api.js`, which answers the panel's calls on
`@relate/relate-wasm` 1.6.0 (1.5.0 has no transactions, which the cut switches and every rehearsal need). Decisions recorded
there last until you reload. It loads relate-wasm (about 9.5 MB) from jsDelivr, so it needs an internet
connection; the fonts ship with the page. The earlier page is still at `/classic`.

The local panel uses only Python's standard library, works on `data/work` like the commands, and
listens on 127.0.0.1 only. Use `--port` if 8457 is taken.

## Rehearse, cover, trace, search

```
python -m eidetic whatif "Priya Nair" "Payment Approver" --cut member:P-0219:T-004
python -m eidetic cover "Priya Nair" "Payment Approver"
python -m eidetic taint
python -m eidetic search "second approver"
python -m eidetic verify
```

```
Rolled back after 147.05 ms. Nothing was saved.
Priya Nair asking for Payment Approver: risks RISK-01 -> none
People holding a forbidden pair: 2 -> 2
  Priya Nair loses AP Clerk, Vendor Admin, FBL3N, FK01, MIRO

DEC-0001: Lena Fischer then paid Brightwater Freight Services, a supplier Lena Fischer created, 6 times, 29,375 in all (largest 4,990)
  relied on it: DEC-0002 -> DEC-0001
  relied on it: DEC-0003 -> DEC-0002 -> DEC-0001
```

**Fuzzy vector search plus keyword search, in one query, with no model and no key.** Each decision's
reason and conditions get a 256-number vector made by hashing its words and three-letter pieces
(`check.embed`, the same 25 lines in Python and the page), stored in a Relate vector index. These
vectors capture shared spelling, not meaning: they catch inflections, typos and overlapping phrasing.
The query is the same one you would feed real model embeddings into; only `check.embed` would change. One Cypher query runs `SEARCH … VECTOR INDEX` and
`SEARCH … FULLTEXT INDEX`, fuses the two rankings (reciprocal rank fusion, written out in Cypher) and
returns each hit with what found it, so "approval" also finds "approvals" and "approver". Relate 1.5.0 in
Python has this fusion built in (`COMBINE … USING WRRF`), but only behind `RELATE_PREVIEW=hybrid-search`;
relate-wasm 1.6.0 refuses that flag ("unknown preview feature 'hybrid-search'") and the `COMBINE` source,
so Eidetic writes the fusion out and both engines return the same hits.

`whatif` takes `--cut member:…`, `grant:…`, `perm:…` and `--grant HOLDER:ROLE`, any number of each,
and reports who loses or gains which permissions across the company. It runs on a read-only
connection: Relate lets a read-only connection write inside a transaction but refuses to commit it.

## Another world: real AWS IAM

`python -m eidetic aws PATH` reads a checkout of [BishopFox/iam-vulnerable](https://github.com/BishopFox/iam-vulnerable)
(MIT), a public Terraform lab of deliberately vulnerable IAM users, groups and policies, and builds it as
a second world (pick it in the panel's top-left menu). Users become people, groups become teams,
customer-managed policies become roles and IAM actions become permissions; the forbidden pairs are 11
two-permission escalations from Rhino Security Labs' public list. On its last commit it finds 12 users
who already hold an escalation pair.

Limits, also shown in the panel: actions only (resources and conditions are ignored); roles as
principals and single-permission escalations are left out; three-permission methods are cut to their
first two permissions; the Terraform has no dates, so every grant is dated to the repo's last commit;
the inbox requests are hypothetical.

**Your own AWS account, in the browser.** Run `aws iam get-account-authorization-details > auth.json`
and drop the file onto the live demo: it is mapped to the same tables in the tab (users, groups,
managed and inline policies; default policy versions; wildcards expanded) and nothing is uploaded. The
page says what it left out: IAM roles, Deny and NotAction statements (skipping them can only overstate
access), and attachment dates (each attachment is dated by its holder's creation date).
[docs/examples/aws-iam-sample.json](docs/examples/aws-iam-sample.json) is a small invented account to try:
four conflicts and one admin with indirect reach. After Company Solve, **Download the remediation steps**
writes the proved plan as `aws iam` commands (detach a policy, delete an inline policy, leave a group; a
permission inside a policy becomes a commented step to publish a new policy version), for a person to
review and run.

## Bring your own org

```
python -m eidetic template my-org
python -m eidetic import my-org --world my-org --title "My org"
```

`template` writes example CSVs (people, teams, memberships, roles, permissions, role_permissions,
grants, risks; history, vendors and payments optional). `import` checks every file and names each
problem by file and line, then builds the org as another world. In the live demo, drop the same
folder's CSV files onto the page: the same checks and the same load statements run in the tab, and
nothing leaves your browser. [docs/example-org](docs/example-org) is a small one to try.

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

In [eval/agent_incident.md](eval/agent_incident.md), a real run, Claude Code investigates the March
breach through Relate's MCP server: three Cypher queries find Lena, the six payments and the decisions that
relied on DEC-0001; `cover` names safe alternatives; and asked to record an approval with no expiry and
no conditions, `decide` refuses it. In [eval/agent_run.md](eval/agent_run.md), Claude answers "Does Ibrahim
Nasser hold both halves of any forbidden pair today?" with one Cypher query.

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

**The hard eval** ([eval/HARD.md](eval/HARD.md), `python -m eidetic eval --hard`) asks 13 questions
across the whole company: which approvals went wrong and every decision relying on them, who held both
halves on the day of a payment, who holds a forbidden pair on four dates, who could safely cover a role,
and what three hypothetical cuts would change. Each answer is compared with a key computed in plain
Python that never touches the graph. **All three setups got all 13 right**: Eidetic in under half a second on average with
no model, Claude reading the files in 16 s and 28,000 tokens, Claude with code in 19 s and 63,000 tokens
(one run each, so treat Claude's score as one sample). A test keeps Eidetic's answers equal to the key.

So the case for the graph here is not that a strong model gets these wrong. It is that the graph gives
the same answer every time, offline, in under a second, for no tokens; that `decide` refuses an approval
with no expiry or conditions in code, not by asking nicely; and that each decision and what it relied on
is written back into the graph, so the next check sees it.

## At 10,000 people

`python -m eidetic benchmark` builds generated companies of 300 to 10,000 people and times Eidetic's own
queries in Relate, and in relate-wasm when Node is installed; it writes [eval/FRONTIER.md](eval/FRONTIER.md).
On this machine, at 10,000 people, finding a request's risks and routes took 12 ms; the whole-company scan
23 ms (76 ms in the browser engine); the page's full check, which also proves every fix with a rolled-back
re-scan of the whole company, 1.0 s (1.4 s); and Company Solve 2.6 s (3.8 s). The scan took 3.5 s until
`PROFILE` showed it walking up from every person (2.1 million db hits); it now starts from the few active
grants of risky permissions and walks down the team tree, with the same rows. Loading 10,000 people into the browser took 225 s until
the loader got a temporary index; it now takes about 1.5 s, and today's demo loads in about 0.2 s. These companies have only one or
two conflicts each, so this measures scale, not a hard optimisation; no language model was run at this size.

`python -m eidetic vault my-vault` writes the graph as a Markdown vault with Relate's own
`relate clone --to-snapshot-format markdown`: one note per person, team, role, decision and payment, with
`[[links]]` (open it in Obsidian). It needs the `relate` program from [relatedb.ai](https://relatedb.ai).

## Where the data lives
- `data/seed/` is the committed store. `data/seed/graph.json` holds the graph.
- `data/work/` is your working copy, made on first use. `python -m eidetic reset` restores it.
- `data/csv/` is the source data. `python -m eidetic generate` and
  `python -m eidetic build --force` recreate the CSV files and the store.

## Tools and disclosure

- **New work:** built during the hackathon; the first commit is 8 December 2026.
- **Relate:** `relate-db` 1.5.0 (Python, a directory store with JSON snapshots) and `@relate/relate-wasm`
  1.6.0 (the live demo, in the browser). Cypher 25 quantified path patterns and label expressions,
  `EXISTS` and `COUNT` subqueries, uniqueness constraints, a vector index and a full-text index queried
  with `SEARCH` in one statement, `PROFILE`, explicit transactions rolled back for every what-if,
  `relate serve --mcp stdio --read-only=live` for Claude Code, and
  `relate clone --to-snapshot-format markdown` for `eidetic vault`.
- **Third-party code and data:** [BishopFox/iam-vulnerable](https://github.com/BishopFox/iam-vulnerable)
  (MIT) for the AWS world; the B612, Newsreader and IBM Plex typefaces (SIL Open Font License, bundled
  in `eidetic/static/fonts`); force-graph 1.52.1 (MIT) on the classic page; the video's outro and easing
  adapted from video-shotcraft (Apache-2.0, see below).
- **AI:** Claude Code (Anthropic) wrote much of the code under my direction. The evals call Claude
  (`claude-sonnet-5-5`) as the baseline; the transcripts of the two scored evals are in `eval/out/`.

The demo video is real footage of the page, driven by `video/record.mjs` (Playwright) and edited
in Remotion, with an original score and signal-box sound effects synthesised in `video/score.py` and `video/sfx.py`, mixed and mastered by `video/mix.py`. Its outro and easing are adapted from
[video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) by Wei Yihao (Apache-2.0); see
`video/NOTICE.md`. How to remake it is in `video/SCRIPT.md`.

## Licence

Apache-2.0. See [LICENSE](LICENSE).

`data/worlds/iam-vulnerable/` is derived from [BishopFox/iam-vulnerable](https://github.com/BishopFox/iam-vulnerable),
MIT licence, copyright Bishop Fox; its licence is in that folder.
