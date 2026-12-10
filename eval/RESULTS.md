# Results

Written by `python -m eidetic eval`. Claude runs: claude-sonnet-5-5 on 2026-12-09.

| | Eidetic (graph query) | Claude reading the files | Claude with files and code |
|---|---|---|---|
| Requests answered | 24 | 24 | 24 |
| Exactly the right risks | 24/24 | 22/24 | 24/24 |
| Every route complete, none invented | 18/18 | 16/18 | 18/18 |
| Right list of past decisions | 18/18 | 16/18 | 18/18 |
| False alarms on expired access | 0/3 | 0/3 | 0/3 |
| Unreadable answers | 0 | 0 | 0 |
| Average seconds | 0.012 | 8 | 18 |
| Average tokens | 0 | 20,986 | 69,200 |
| Average list price, USD | 0.000 | 0.086 | 0.057 |

- Eidetic (graph query): cases not fully right: none.
- Claude reading the files: cases not fully right: E08, E17.
- Claude with files and code: cases not fully right: none. Blocked tool calls: 19.

## Whole company, checked against plain Python

Relate's company-wide scan and a plain-Python reference that never touches the graph were run for all 300 people on 46 dates (every weekly payment run and today). They agree on every date: 80 person-days of holding both halves of a forbidden pair. Payments released by the person who created the supplier: 6, the same set both ways.

## Read before quoting these numbers

- The company, records and risk rules are invented, and the same author wrote the data, the answer key and the tool. The key is computed in Python without the graph, but not by an independent person.
- Eidetic was developed and tested against these 24 requests, so its score shows the query is correct on them, not how it would do on new ones.
- 24 requests, one run each, one model. Claude's answers can differ between runs.
- Claude Code's safety check refused some shortcut commands in the code setup; Claude carried on another way, which adds to that setup's time and tokens.
- Eidetic's time is the query alone, with no language model. Asking through Claude Code adds Claude's own time and tokens.
- Both Claude setups got the same rules as Eidetic, in [prompt.md](prompt.md). Per-request answers are in [out/](out/).
