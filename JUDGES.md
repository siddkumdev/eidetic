# Judging Eidetic

Every link below opens the live demo, where Relate runs in your browser tab (`@relate/relate-wasm`).
The first load takes a few seconds. Harbourline Supplies and everyone in it are invented; the AWS
world comes from a public lab repo.

## 1 minute

1. **[Priya's request](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051).** Priya Nair asks for
   Payment Approver. The amber line is the role asked for; the white line is how Priya already reaches
   *Create vendor*, through two nested teams. They meet at a red lock: one person could create a
   supplier and pay it. The sentence above the board says the same.
2. **[See what happened](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&step=1).** The last
   approval of this role, DEC-0001, went wrong. One Cypher query walks the chain: Lena set up a supplier,
   paid it six times just under $5,000 ($29,375), and two later decisions cited that approval. Click a step
   for the part of the query that proves it.
3. **Click a CUT switch** (on the white line by *AP Processing*), or **Solve**. Relate cuts the link inside a
   transaction, re-runs the check and rolls back. The lock goes green, and nothing is saved.

## 5 minutes

- **[The tour](https://siddkumdev.github.io/eidetic/demo/?step=0)**: eight steps, each also a link (`?step=0` to `?step=7`); `? Guide` labels every part of the screen.
- **[The $5,000 line](https://siddkumdev.github.io/eidetic/demo/?step=2)**: drag the dashed line on the
  payment strip (or focus its handle and use the arrow keys). Relate re-counts what a different line would
  have caught, and what it would cost in second approvals.
- **[Rewrite history](https://siddkumdev.github.io/eidetic/demo/?step=3)**: what if DEC-0001 had been
  denied? Relate makes that change in a transaction, replays the year and rolls back. In Precedents, every
  past approval has the same button.
- **[The agent firewall](https://siddkumdev.github.io/eidetic/demo/?step=5)**: a scripted agent (labelled
  as such) proposes four ways to get the work done. Each is checked for real: a blind approval is refused
  by a rule, a team-wide workaround is blocked by a rolled-back scan of the company, asking for IT Admin
  instead is blocked because using its Okta group rights on Priya's own access reaches forbidden pairs, and
  a safe cover is allowed but waits for a person.
- **[Company audit](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&tab=survey)**: who holds both
  halves today, and Solve for the whole company: an exact search proves the cheapest plan of any size, and
  Relate makes it in a rolled-back transaction (on the AWS world, 12 changes where no 3 are enough). Below
  it, the indirect escalation reach: who could grant themselves a forbidden pair through a permission that
  changes access itself (`okta.groups.manage`, IAM attach/put policy), tried in rolled-back transactions.
  After Solve, **Download the remediation steps** gives the plan as `aws iam` commands on the AWS world. Drag across the payment strip to move the date. The Decide
  drawer shows every decision's SHA-256 seal checked; `python -m eidetic verify` does the same.
- **[Cypher](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&tab=console)**: any read-only
  Cypher, `PROFILE` included, and the queries from [docs/explore.md](docs/explore.md).
- **[Real AWS IAM](https://siddkumdev.github.io/eidetic/demo/?world=iam-vulnerable&ticket=IAM-100)**:
  the same panel on [BishopFox/iam-vulnerable](https://github.com/BishopFox/iam-vulnerable), with 11
  privilege-escalation pairs as the forbidden pairs. Its limits are in the README.
- **Your own org**: drop the CSV files from [docs/example-org](docs/example-org) onto the page. They are
  checked and loaded into a Relate database in the tab.
- **Your own AWS account**: drop the JSON from `aws iam get-account-authorization-details`, or
  [docs/examples/aws-iam-sample.json](docs/examples/aws-iam-sample.json) (invented), onto the page. Nothing
  is uploaded; the page lists what it left out.
- **Copy proof link**: after pulling a switch or rewriting a decision, the button next to Reset puts the
  whole rehearsal in the address. Open it in another browser to see the same proof re-run there.
- **Precedents search**: try "approval" or "covering". Relate's vector and full-text indexes are fused in one
  Cypher query, and each hit says which found it.

## 15 minutes

```
git clone https://github.com/siddkumdev/eidetic && cd eidetic
pip install -r requirements.txt
python -m eidetic ui
python -m unittest
```

- **The queries**: [eidetic/queries.py](eidetic/queries.py). `ROUTES` walks nested teams with a quantified
  path; `TAINT` and `TRACE` follow `CITES` from an approval whose holder paid a supplier they created;
  `LIMIT_*` re-count the second-approver line; `CUT` and the `decision` rewrite drive the rolled-back
  what-ifs in [eidetic/check.py](eidetic/check.py); `guard` in [eidetic/decide.py](eidetic/decide.py) checks
  an agent's proposal.
- **The same queries in the browser**: [eidetic/static/api.js](eidetic/static/api.js). A test runs both
  runtimes and compares every answer, then checks the browser's database is unchanged after every
  rolled-back call.
- **At 10,000 people**: [eval/FRONTIER.md](eval/FRONTIER.md), written by `python -m eidetic benchmark`
  (Relate and relate-wasm timings on generated companies; no model claims).
- **Is it right?** [eval/RESULTS.md](eval/RESULTS.md) (24 requests, against Claude reading the files and
  Claude with code: Claude reading the files missed 2) and [eval/HARD.md](eval/HARD.md) (13 forensic and
  what-if questions: all three setups got all 13; Eidetic in under half a second with no tokens, Claude in 16–19 s and
  28,000–63,000 tokens). Solve, the line, Trace, the rewrite and the agent's verdicts are checked against
  keys computed in plain Python without the graph (`eidetic/hard.py`, run by the tests).
- **With an agent**: [eval/agent_incident.md](eval/agent_incident.md) is a real Claude Code run through
  Relate's MCP server. It finds the breach with Cypher and then hits Eidetic's guardrail when asked to
  approve with no expiry or conditions. To try it yourself, install the `relate` CLI, run
  `python -m eidetic reset`, then `claude` in the repo (it uses `.mcp.json` and
  `.claude/skills/eidetic`).
