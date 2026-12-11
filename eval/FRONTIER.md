# Frontier: Eidetic at 300 to 10,000 people

Measured by `python -m eidetic benchmark` on Windows AMD64, Python 3.11.9, relate-db 1.5.0, relate-wasm 1.6.0 in Node. The companies are generated (`generate.build_rows(42, n)`): the same invented Harbourline structure, with more people in the same teams. Times are the best of three runs (one for the company scan and Solve). Nothing here involves a language model.

## Python (relate-db)

| People | Nodes | Links | CSV | Build | One request check | Company scan | Tainted precedents | Company Solve (exact part) | Exact plan | Verify seals |
|---|---|---|---|---|---|---|---|---|---|---|
| 300 | 645 | 987 | 36 KB | 0.09 s | 47.6 ms | 102.1 ms (2 conflicts) | 0.7 ms | 1,310.4 ms (131.7 ms) | 2 cuts, conflicts after: 0, proved | 0.6 ms |
| 1,000 | 1,337 | 1,671 | 79 KB | 0.11 s | 4.6 ms | 318.0 ms (1 conflict) | 0.7 ms | 2,539.6 ms (414.5 ms) | 1 cut, conflicts after: 0, proved | 0.6 ms |
| 2,500 | 2,834 | 3,165 | 173 KB | 0.19 s | 6.1 ms | 798.0 ms (1 conflict) | 0.7 ms | 6,438.1 ms (1,044.3 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |
| 5,000 | 5,353 | 5,703 | 331 KB | 0.32 s | 9.4 ms | 1,556.5 ms (1 conflict) | 0.7 ms | 12,977.7 ms (2,096.7 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |
| 10,000 | 10,334 | 10,665 | 646 KB | 0.56 s | 17.3 ms | 3,181.2 ms (1 conflict) | 0.8 ms | 26,717.8 ms (4,343.3 ms) | 1 cut, conflicts after: 0, proved | 0.7 ms |

## Browser (relate-wasm 1.6.0, in Node)

| People | Load | One request check | Company scan | Company Solve |
|---|---|---|---|---|
| 300 | 301 ms | 94.2 ms | 518.9 ms | 2,516 ms |
| 1,000 | 198 ms | 11 ms | 1,307.9 ms | 4,616.6 ms |
| 2,500 | 358 ms | 11.5 ms | 2,712.8 ms | 11,960.6 ms |
| 5,000 | 641 ms | 21.4 ms | 5,785.9 ms | 22,451.8 ms |
| 10,000 | 1,270 ms | 24.9 ms | 10,858.2 ms | 46,455.1 ms |

## What these numbers show, and what they do not

- **One request check stays in milliseconds** as the company grows: it starts from one person and one role, and Relate's id constraints find them directly.
- **The company scan grows with the company**: it walks every person's nested teams. It is the slowest thing here, in the browser most of all.
- **The exact Solve stays small** because these generated companies have few conflicts: the extra people are placed without new forbidden pairs. This measures the plumbing at scale, not a hard optimisation problem. Most of the Company Solve time is the older search that also lists alternatives (every set of up to 3 links, each in a rolled-back transaction); the exact plan, in brackets, is mostly the rolled-back re-scan that proves it.
- **The browser loader needed an index.** Before it, every link was matched by scanning every node: loading the 10,000-person company took 225 s; with a temporary index on the load key it takes about 1.25 s (both measured on this machine on 11 Dec 2026; today's 300-person demo went from 1.35 s to 0.22 s).
- **Size in a prompt:** the 10,000-person CSVs are about 646 KB, roughly 165k tokens at four characters a token. That still fits a long-context model; this page makes no claim about how a model would do on it, because that was not run.
