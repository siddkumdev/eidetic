# Frontier: Eidetic at 300 to 10,000 people

Measured by `python -m eidetic benchmark` on Windows AMD64, Python 3.11.9, relate-db 1.5.0, relate-wasm 1.6.0 in Node. The companies are generated (`generate.build_rows(42, n)`): Harbourline's invented teams, roles and planted cases, with more people in the same teams. The request timed at every size is Priya Nair asking for Payment Approver, looked up by name, and it is blocked by the same risk each time. Times are the best of three runs (one for the company scan and Solve). Nothing here involves a language model.

## Python (relate-db)

| People | Nodes | Links | CSV | Build | Priya's request: risks and routes | With every fix rehearsed | Company scan | Tainted precedents | Company Solve (exact part) | Exact plan | Verify seals |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 300 | 645 | 987 | 36 KB | 0.08 s | 2.3 ms (RISK-01) | 50.3 ms | 101.3 ms (2 conflicts) | 0.7 ms | 1,316.5 ms (132.7 ms) | 2 cuts, conflicts after: 0, proved | 0.7 ms |
| 1,000 | 1,337 | 1,671 | 79 KB | 0.12 s | 3.2 ms (RISK-01) | 129.4 ms | 332.8 ms (1 conflict) | 0.9 ms | 2,586.4 ms (414.3 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |
| 2,500 | 2,834 | 3,165 | 173 KB | 0.18 s | 4.3 ms (RISK-01) | 306.4 ms | 846.9 ms (1 conflict) | 0.7 ms | 6,592.3 ms (1,101.4 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |
| 5,000 | 5,353 | 5,703 | 331 KB | 0.31 s | 7.9 ms (RISK-01) | 633.2 ms | 1,625.4 ms (1 conflict) | 0.7 ms | 13,272.4 ms (2,095.4 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |
| 10,000 | 10,334 | 10,665 | 646 KB | 0.55 s | 12.0 ms (RISK-01) | 1,355.5 ms | 3,475.8 ms (1 conflict) | 0.7 ms | 27,660.0 ms (4,535.6 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |

## Browser (relate-wasm 1.6.0, in Node)

| People | Load | Priya's request, every fix rehearsed | Company scan | Company Solve |
|---|---|---|---|---|
| 300 | 119 ms | 80.7 ms | 408.1 ms | 2,590.5 ms |
| 1,000 | 202 ms | 218.5 ms | 1,246.7 ms | 5,063.1 ms |
| 2,500 | 404 ms | 519.7 ms | 3,005.4 ms | 12,162.9 ms |
| 5,000 | 718 ms | 1,016.2 ms | 6,544 ms | 24,453.3 ms |
| 10,000 | 1,458 ms | 2,070.6 ms | 12,380.3 ms | 48,452.7 ms |

## What these numbers show, and what they do not

- **Finding a request's risks and routes stays in milliseconds** as the company grows: it starts from one person and one role, and Relate's constraints find them directly.
- **Proving the fixes grows with the company**: each CUT switch is rehearsed in a rolled-back transaction and the whole company re-scanned, to say who else would lose access. That is the page's full check, and it is the slower column.
- **The conflict count falls from 2 to 1 above 300 people**: one planted case (Ibrahim Nasser, RISK-06) depends on the random draw of colleagues and does not come up in the larger companies. Marcus Bell's RISK-02 is there at every size.
- **The company scan grows with the company**: it walks every person's nested teams. It is the slowest thing here, in the browser most of all.
- **The exact Solve stays small** because these generated companies have few conflicts: the extra people are placed without new forbidden pairs. This measures the plumbing at scale, not a hard optimisation problem. Most of the Company Solve time is the older search that also lists alternatives (every set of up to 3 links, each in a rolled-back transaction); the exact plan, in brackets, is mostly the rolled-back re-scan that proves it.
- **The browser loader needed an index.** Before it, every link was matched by scanning every node: loading the 10,000-person company took 225 s; with a temporary index on the load key it takes about 1.5 s (both measured on this machine on 11 Dec 2026; today's 300-person demo went from 1.35 s to 0.22 s).
- **Size in a prompt:** the 10,000-person CSVs are about 646 KB, roughly 165k tokens at four characters a token. That still fits a long-context model; this page makes no claim about how a model would do on it, because that was not run.
