# Frontier: Eidetic at 300 to 10,000 people

Measured by `python -m eidetic benchmark` on Windows AMD64, Python 3.11.9, relate-db 1.5.0, relate-wasm 1.6.0 in Node. The companies are generated (`generate.build_rows(42, n)`): Harbourline's invented teams, roles and planted cases, with more people in the same teams. The request timed at every size is Priya Nair asking for Payment Approver, looked up by name, and it is blocked by the same risk each time. Times are the best of three runs (one for the company scan and Solve). Nothing here involves a language model.

## Python (relate-db)

| People | Nodes | Links | CSV | Build | Priya's request: risks and routes | With every fix rehearsed | Company scan | Tainted precedents | Company Solve (exact part) | Exact plan | Verify seals |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 300 | 645 | 987 | 36 KB | 0.09 s | 2.3 ms (RISK-01) | 37.6 ms | 1.8 ms (2 conflicts) | 0.7 ms | 507.5 ms (31.5 ms) | 2 cuts, conflicts after: 0, proved | 0.6 ms |
| 1,000 | 1,337 | 1,671 | 79 KB | 0.11 s | 3.1 ms (RISK-01) | 101.3 ms | 3.0 ms (1 conflict) | 0.7 ms | 255.4 ms (81.3 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |
| 2,500 | 2,834 | 3,165 | 173 KB | 0.18 s | 4.5 ms (RISK-01) | 240.9 ms | 5.9 ms (1 conflict) | 0.7 ms | 623.3 ms (204.7 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |
| 5,000 | 5,353 | 5,703 | 331 KB | 0.3 s | 7.3 ms (RISK-01) | 492.6 ms | 12.8 ms (1 conflict) | 0.7 ms | 1,269.3 ms (421.4 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |
| 10,000 | 10,334 | 10,665 | 646 KB | 0.55 s | 12.4 ms (RISK-01) | 1,034.3 ms | 23.0 ms (1 conflict) | 0.8 ms | 2,642.6 ms (929.4 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |

## Browser (relate-wasm 1.6.0, in Node)

| People | Load | Priya's request, every fix rehearsed | Company scan | Company Solve |
|---|---|---|---|---|
| 300 | 99 ms | 57.7 ms | 7.7 ms | 821.9 ms |
| 1,000 | 176 ms | 150.3 ms | 12 ms | 374.1 ms |
| 2,500 | 329 ms | 342.9 ms | 22.6 ms | 880.3 ms |
| 5,000 | 613 ms | 678.3 ms | 40.3 ms | 1,811.2 ms |
| 10,000 | 1,197 ms | 1,409.3 ms | 76.2 ms | 3,783.9 ms |

## What these numbers show, and what they do not

- **Finding a request's risks and routes stays in milliseconds** as the company grows: it starts from one person and one role, and Relate's constraints find them directly.
- **Proving the fixes grows with the company**: each CUT switch is rehearsed in a rolled-back transaction and the whole company re-scanned, to say who else would lose access. That is the page's full check, and it is the slower column.
- **The conflict count falls from 2 to 1 above 300 people**: one planted case (Ibrahim Nasser, RISK-06) depends on the random draw of colleagues and does not come up in the larger companies. Marcus Bell's RISK-02 is there at every size.
- **The company scan stays in milliseconds** because it starts from the small end: the risks, their permissions and the few active grants of them, then walks down the team tree to the people under each grant. Written the other way, up from every person, `PROFILE` showed 2.1 million db hits at 10,000 people and it took 3.5 s in Python and 12.4 s in the browser engine (measured on this machine on 11 Dec 2026, same rows either way).
- **The conflict count shapes Solve more than the headcount does**: 300 people have two conflicts, so Solve tries 96 sets of links, against 5 at 1,000 people with one conflict; that is why 300 is slower than 1,000.
- **The exact Solve stays small** because these generated companies have few conflicts: the extra people are placed without new forbidden pairs. This measures the plumbing at scale, not a hard optimisation problem. Most of the Company Solve time is listing the alternatives and, for each, who in the whole company would lose access (one rolled-back transaction each); the exact plan, in brackets, is mostly the rolled-back re-scan that proves it.
- **The browser loader needed an index.** Before it, every link was matched by scanning every node: loading the 10,000-person company took 225 s; with a temporary index on the load key it takes about 1.5 s (both measured on this machine on 11 Dec 2026; today's 300-person demo went from 1.35 s to 0.22 s).
- **Size in a prompt:** the 10,000-person CSVs are about 646 KB, roughly 165k tokens at four characters a token. That still fits a long-context model; this page makes no claim about how a model would do on it, because that was not run.
