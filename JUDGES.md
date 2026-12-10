# Judging Eidetic

Every link below opens the live demo, where Relate runs in your browser tab (`@relate/relate-wasm`).
The first load takes a few seconds. Harbourline Supplies and everyone in it are invented; the AWS
world comes from a public lab repo.

## 1 minute

1. **[Priya's request](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051).** Priya Nair asks for
   Payment Approver. The amber line is the role asked for; the white line is how Priya already reaches
   *Create vendor*, through two nested teams. They meet at a red lock: one person could create a
   supplier and pay it.
2. **[The register](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&tab=register).** The same
   role was approved twice before. DEC-0001 went wrong: Lena then paid $29,375 to a supplier Lena set up.
   The red thread follows `CITES` to every decision that relied on it.
3. **Pull a lever** (the small switch on the white line by *AP Processing*). Relate cuts that
   membership inside a transaction, re-runs the check and rolls back. The lock goes green, and nothing
   is saved.

## 5 minutes

- **[The tour](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&step=0)**: seven steps through
  the fraud, the proof and the decision.
- **[Back to April](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&as_of=2026-04-08&tab=survey)**:
  the line survey on 8 April 2026, while Lena held both halves. Drag across the payment strip at the
  bottom to move the date; everything rechecks as of that day.
- **[Safe cover](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&tab=cover)**: who could take
  the role instead, each proved by a rolled-back grant and a re-scan.
- **[Terminal](https://siddkumdev.github.io/eidetic/demo/?ticket=AR-2051&tab=console)**: any read-only
  Cypher, `PROFILE` included, and the queries from [docs/explore.md](docs/explore.md).
- **[Real AWS IAM](https://siddkumdev.github.io/eidetic/demo/?world=iam-vulnerable&ticket=IAM-100)**:
  the same panel on [BishopFox/iam-vulnerable](https://github.com/BishopFox/iam-vulnerable), with 11
  privilege-escalation pairs as the forbidden pairs. Its limits are in the README.
- **Your own org**: drop the CSV files from [docs/example-org](docs/example-org) onto the page. They are
  checked and loaded into a Relate database in the tab.

## 15 minutes

```
git clone https://github.com/siddkumdev/eidetic && cd eidetic
pip install -r requirements.txt
python -m eidetic ui
python -m unittest
```

- **The queries**: [eidetic/queries.py](eidetic/queries.py). `ROUTES` walks nested teams with a quantified
  path; `TAINT` follows `CITES` back from an approval whose holder paid a supplier they created;
  `COVER` and `CUT` drive the rolled-back what-ifs in [eidetic/check.py](eidetic/check.py).
- **The same queries in the browser**: [eidetic/static/api.js](eidetic/static/api.js). A test runs both
  runtimes and compares every answer.
- **Is it right?** [eval/RESULTS.md](eval/RESULTS.md) (24 requests, against Claude reading the files and
  Claude with code: Claude reading the files missed 2) and [eval/HARD.md](eval/HARD.md) (13 forensic and
  what-if questions: all three setups got all 13; Eidetic in 0.42 s with no tokens, Claude in 16–19 s and
  28,000–63,000 tokens). Every answer is checked against a key computed in plain Python without the graph.
- **With an agent**: [eval/agent_incident.md](eval/agent_incident.md) is a real Claude Code run through
  Relate's MCP server. It finds the breach with Cypher and then hits Eidetic's guardrail when asked to
  approve with no expiry or conditions. To try it yourself, install the `relate` CLI, run
  `python -m eidetic reset`, then `claude` in the repo (it uses `.mcp.json` and
  `.claude/skills/eidetic`).
