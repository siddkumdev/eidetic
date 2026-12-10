# Voice-over: 96.5 seconds

Read it over `out/demo.mp4` (the version without voice). Times are where each line starts; the
words on screen are close to these lines but shorter, so the voice can run a little ahead. Calm and
plain, like explaining a case to a colleague; about 150 words a minute. Pause where you see a gap.

| Starts | On screen | Say |
|---|---|---|
| 0:00 | Three records, each marked OK | Three records, from three systems. An approval. A new supplier. Six payments. Each one looks fine. |
| 0:07 | Lena's name lights up in all three | Same person. |
| 0:08 | $29,375 counts up | Twenty-nine thousand, three hundred and seventy-five dollars, paid to a supplier Lena created, by Lena. |
| 0:11 | The fraud statistic | Frauds like this run for about a year before anyone notices. |
| 0:14 | EIDETIC | This is Eidetic. |
| 0:16 | Priya's request | Priya asks to approve payments, to cover a colleague's leave. It looks routine. |
| 0:22 | The lock | But Priya can already create suppliers, through a team two levels up. One person could create a supplier and pay it. The panel locks. |
| 0:27 | The register | The same role was approved before. That approval is where Lena's money went. And the red thread follows every later decision that relied on it. |
| 0:34 | Dragging the date back | Drag back through time, and the whole company is re-checked as of that day. |
| 0:39 | April: Lena holds both halves | In April, Lena held both halves, and was already paying the supplier. |
| 0:44 | The lever, then green | Pull a lever. Relate makes the cut inside a transaction, re-checks, and rolls it back. The lock clears. Nothing was saved. |
| 0:49 | Safe cover | So who can cover instead? Each of these names was proved the same way. |
| 0:53 | Signing | The reviewer denies it, cites the decision that went wrong, and signs it into the graph. The next reviewer will see it. |
| 1:00 | The terminal | Every answer is a Cypher query on Relate, running right here in the browser tab. |
| 1:05 | The AWS world | And the same panel works on real AWS IAM data, from a public lab. |
| 1:10 | The agent run | Claude Code can drive it too. Here it investigates the March fraud through Relate's MCP server. Then it's told to approve Priya with no expiry and no conditions. Eidetic refuses. That rule is in the code, not in a prompt. |
| 1:21 | The scoreboard | On our tests, Claude finds the same answers. The graph finds them the same way every time, offline, with no tokens. And it remembers why. |
| 1:29 | Outro | Eidetic. Decide once. Remember why. Built on Relate. |

About 260 words.

## Recording and adding it

1. Record a mono or stereo WAV of the whole read, starting at 0:00, and save it as
   `video/public/voice/voiceover.wav`.
2. Render with the voice. The music drops lower underneath it:
   ```
   npx remotion render src/index.ts Demo out/demo-voice.mp4 --props="{\"music\":true,\"voice\":true}"
   ```
3. If a line runs long, move its start in the recording rather than speeding up your voice; the
   footage leaves a second or two of slack between most beats.

Rules this script keeps:
- Harbourline Supplies, Lena, Priya and everyone else are invented; the outro and README say so.
- No gendered pronouns for the invented people: use their names.
- The scoreboard line does not claim Claude gets these wrong; on the hard questions it did not.
