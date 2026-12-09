# Eidetic demo video: script

Target length: about 1:45 (the limit is 2:00). 1920×1080, 30 fps, no music. All footage is the real page (`python -m eidetic ui`) driven by `record.mjs`, which moves a visible cursor and clicks like a person would. The look comes from the product: paper white, ink text, request blue `#0072b2`, conflict vermilion `#d55e00`, IBM Plex.

| # | Section | On screen (real footage) | Caption (kicker / line) | ~s |
|---|---|---|---|---|
| 1 | hook | Priya's request opens. The route draws itself: Priya → AP Processing → Accounts Payable → Vendor Admin → FK01, then the dashed request line, then the risk diamond pulses and the verdict lands. | Access request / Priya asks to approve payments. Looks routine. | 8 |
| 2 | title | The word EIDETIC with the route footage seen through the letters, which then rush into the frame. | Before you grant access, see what it combines with and what you decided last time. | 5.5 |
| 3 | route | The cursor points at the held route; it isolates. Then the plain-words reading underneath. | The hidden half / She can already create suppliers, through a team three levels up. | 8 |
| 4 | query | "Show the query" opens; Replay; the Cypher lines light up in step with the drawing. | Relate / One Cypher query walks the team tree to find it. | 9 |
| 5 | fixes | The cursor moves down the "Ways to remove the conflict"; the cut line turns red on the diagram. | The fixes / Every way to remove it, and who else each one hits. | 9 |
| 6 | memory | Scroll to "Decided before on this risk": DEC-0002, DEC-0001, DEC-0003 with reasons, approvers and why each ranks there. | Memory / What was decided last time, by whom, and why. | 7 |
| 7 | decide | Cite DEC-0002, choose Deny, type the reason, Record decision. The receipt appears: DEC-0011, Denied by Dana Whitfield. | A person decides / The decision and its reasons go into the graph. | 12 |
| 8 | recall | "Next on the same risk: Nikhil Das →". Nikhil's route draws; scroll to the ledger; Priya's decision is there, marked "Recorded just now". | Recall / The next reviewer starts from it. | 10 |
| 9 | scan | "Conflicts today". Ibrahim Nasser opens: one half through Cash Desk → Treasury, the other through Infrastructure. | Across the company / Who already holds both halves? One query, 300 people. | 10 |
| 10 | graph | "Whole company graph": all of it faded, then the camera flies into the open request with flowing particles. | The whole graph / Every person, team, role and decision, in one Relate store. | 9 |
| 11 | proof | The graph keeps drifting under a stat line. | Measured / Claude reading the same files missed 2 of 24 nested cases. The graph missed none. | 6 |
| 12 | outro | Wordmark EIDETIC, "Built on Relate by Neo4j", repo link. | | 5.5 |

## Rules

- Captions sit low over a soft ink band, so they read on the light page. Ten words or fewer per line.
- One moment per shot. Cut on the action, not after it.
- Everything on screen is real and live. Nothing is mocked up. The sample company and its people are invented, and the outro says so.
- After recording, `python -m eidetic reset` removes the decision the run recorded.

## How to remake it

```
python -m eidetic reset
python -m eidetic ui                  # in one terminal
node record.mjs                        # writes run/raw.mp4 and run/events.txt
python make_cuts.py run
npx remotion render src/index.ts DemoNoMusic out/demo.mp4
python -m eidetic reset
```
