# Eidetic demo video: script

About 1:28 (the limit is 2:00). 1920×1080, 30 fps, with an original music bed made by `music.py`. All app footage is the real page (`python -m eidetic ui`) driven by `record.mjs`, which moves a visible cursor and clicks like a person would. The look is the product's palette pushed louder: vermilion `#d55e00` and request blue `#0072b2` as colour fields and phrase blocks, the page as a floating card on a warm-dark backdrop, IBM Plex throughout.

| # | Section | On screen | Line | ~s |
|---|---|---|---|---|
| 1 | cold | Vermilion field. | One person ran both sides of a city's money. | 2.8 |
| 2 | cold | Ink field; a counter runs to $53,700,000. Source: US Department of Justice, 2013. | taken over 20 years before anyone noticed. | 2.8 |
| 3 | cold | Paper field. Source: ACFE Report to the Nations, 2026. | A typical fraud costs $104,000 and runs 12 months before it is found. | 2.8 |
| 4 | title | EIDETIC lands, a vermilion rule wipes under it. | Catch it before you grant it. Catch it after. | 2.6 |
| 5 | request | Priya's request; the route draws itself. | Priya asks to approve payments. Looks routine. | 6 |
| 6 | request | The cursor isolates the held route. | Priya can already create suppliers, inherited from a parent team. | 4.6 |
| 7 | on Relate | Show the query, Replay: the Cypher lines light up with the drawing. | One Cypher query walks the whole team tree. | 5 |
| 7b | under the hood | The Under the hood panel: 0.54 ms, Relate's plan, the store as a constellation with Priya's routes lit. | Relate's own plan: every hop up the team tree, profiled. | 5.4 |
| 8 | memory | Past decisions; beside DEC-0001: "Afterwards: 6 payments to a supplier Lena created, $29,375". | The last time this was approved, $29,375 went out. | 5.4 |
| 9 | memory | Cite DEC-0001, Deny, type the reason, Record (played at 1.4×). | The reviewer cites it, denies, and records why. | 7 |
| 10 | money | Conflicts today: "$29,375 … went to a supplier created by the person who paid it". | Money that already moved, across the whole company. | 4 |
| 11 | money | Lena's row opens: both routes, one through DEC-0001, and the six payments. | A supplier set up and paid six times, each under the $5,000 check. | 6 |
| 12 | look back | "Who could have done this alone?" on PAY-0044: one person, and Lena did both. | Who could have made this payment alone that day? One person. | 5 |
| 13 | look back | The date goes back to 24 March; Lena appears among those holding both halves. | Rewind the whole company to any date. | 4.6 |
| 14 | one graph | Whole company graph, zooming into the open request. | People, teams, decisions and payments, in one Relate store. | 7 |
| 15 | proof | Scoreboard, all three setups from eval/RESULTS.md: Eidetic 24/24 in 0.012 s with 0 tokens; Claude reading files 22/24, 8 s, 20,986 tokens; Claude with files and code 24/24, 18 s, 69,200 tokens. Footnote: invented data, same author. | 24 of 24 right. No model, no tokens. | 8 |
| 16 | outro | Decide once. Remember why. → Eidetic, built on Relate, repo link, "the company, its people and its payments are invented". | | 6 |

## Rules

- Everything in the app beats is real and live; nothing is mocked up. Numbers in the cold open carry their source on screen.
- The sample company, its people and its payments are invented, and the outro says so.
- One moment per beat, ten or so words per line, no gendered pronouns for the invented people.
- After recording, `python -m eidetic reset` removes the decision the run recorded.

## How to remake it

```
python -m eidetic reset
python -m eidetic ui                  # in one terminal
node record.mjs                        # writes run/raw.mp4 and run/events.txt
python make_cuts.py run
python music.py                        # needs numpy; writes public/music/bed.wav
npx remotion render src/index.ts Demo out/demo.mp4
python -m eidetic reset
```
