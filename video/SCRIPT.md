# Eidetic demo video: script

104 s (the limit is 2:00). 1920×1080, 30 fps, an original score (`score.py`) and signal-box sound effects (`sfx.py`) mixed and mastered to -14 LUFS (`mix.py`). The final cut has no voice-over;
`VOICEOVER.md` is kept as a reading script only. All app footage is the live demo build (relate-wasm in the tab) driven by
`record.mjs`, which moves a visible cursor and clicks like a person would. The panel sits as a card on a
dark backdrop, the whole panel always in frame; each beat's line is a subtitle under the card, never over it.

| # | Section | On screen | Line | ~s |
|---|---|---|---|---|
| 1 | reveal | Three paper records, each marked OK: DEC-0001 (Lena Fischer gets Payment Approver), Brightwater Freight Services added (created by Lena), 6 payments to Brightwater each under $5,000 (released by Lena). Lines join them into one dot. | One person. | 7 |
| 2 | reveal | The records dim; a counter runs to $29,375. | paid to a supplier Lena created, by Lena. | 4 |
| 3 | stakes | Paper field. Source: ACFE Report to the Nations, 2026. | A typical fraud costs $104,000 and runs 12 months before it is found. | 2.8 |
| 4 | title | EIDETIC lands, a vermilion rule wipes under it. | Catch it before you grant it. Catch it after. | 2.6 |
| 5 | request | Priya's request: the route draws and locks. | Priya asks to approve payments, to cover a colleague's leave. | 5 |
| 6 | request | The cursor on the red lock. | But Priya can already create suppliers, through a team two levels up. | 3.6 |
| 7 | memory | Trace: DEC-0001 → Lena → Brightwater → 6 payments → DEC-0002 → DEC-0003 → today's request, one query. | The last approval of this role went wrong. One Relate query walks the whole chain. | 7 |
| 8 | $5,000 line | The second-approver line dragged to $4,700: 6 of 6 of Lena's payments caught. | Drag the second-approver line. At $4,700 it catches all six of Lena's payments. | 5.5 |
| 9 | rewrite | Precedents → What if DEC-0001 had been denied? Amber circles on the six payments. | What if that approval had been denied? Relate replays the year, then rolls back. | 6 |
| 10 | what-if | A CUT switch: the lock turns green, proved in a rolled-back transaction. | Flip a switch: Relate cuts the link in a transaction, re-checks, rolls back. | 4.5 |
| 11 | solve | Solve: every set of up to 3 links tried; the best takes access from 1 person. | Solve finds the change that takes access from the fewest people. | 4.3 |
| 12 | agent firewall | Run the agent: refused by a rule, blocked (16 new pairs), blocked again (IT Admin's group rights reach two forbidden pairs), allowed (Aisha Patel), waiting for a person. | An agent proposes. Relate checks every change before anything is saved. | 8.5 |
| 13 | decide | Deny, a reason, cite DEC-0001, sign (1.4×). | The reviewer denies, cites the decision that went wrong, and signs it into the graph. | 6.5 |
| 14 | on Relate | The terminal: the graph's shape and a docs/explore.md query, with Relate's timings. | Every answer is Cypher on Relate, running here in the browser tab. | 5 |
| 15 | real data | The iam-vulnerable world: IAM-100 locks on ESC-11. | The same panel on a real AWS IAM lab, from a public repo. | 4.6 |
| 16 | agent | The real Claude Code run (eval/agent_incident.md): queries, cover, and `decide` refusing an approval with no expiry. | The agent investigates. The guardrail holds. | 11 |
| 17 | proof | Both evals: 24 requests and 13 hard questions, three setups; all got 13/13 on the hard ones. | The same answers. Every time, offline, no tokens. | 8 |
| 18 | outro | Decide once. Remember why. → Eidetic, built on Relate, repo link, invented-data note. | | 8 |

## Rules

- Everything in the app beats is real and live; nothing is mocked up. The opening's records are the sample data's own (DEC-0001, V-025, Lena's payments); the fraud statistic carries its source on screen.
- The sample company, its people and its payments are invented, and the outro says so.
- One moment per beat, ten or so words per line, no gendered pronouns for the invented people.
- The run records its decision in the browser tab only; nothing on disk changes.

## How to remake it

```
python -m eidetic site                 # the live demo build in docs/demo
python -m http.server 8470 -d docs     # in one terminal (or the eidetic-pages preview)
node record.mjs                        # writes run/raw.mp4 and run/events.txt
python make_cuts.py run
python score.py && python sfx.py && python mix.py    # needs numpy, scipy, numba, pedalboard; writes public/audio/final_mix.wav
npx remotion render src/index.ts Demo out/demo.mp4
```
