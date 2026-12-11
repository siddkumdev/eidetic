# Voice-over: 104 seconds

Not used: the final video (`out/demo-master.mp4`) has music and sound effects but no voice. This is kept as a script
for anyone who wants to narrate the demo live.

Read it over `out/demo.mp4` (the version without voice). Times are where each line starts; the
words on screen are close to these lines but shorter, so the voice can run a little ahead. Calm and
plain, like explaining a case to a colleague; about 150 words a minute. Pause where you see a gap.

| Starts | On screen | Say |
|---|---|---|
| 0:00 | Three records, each marked OK | Three records, from three systems. An approval. A new supplier. Six payments. Each one looks fine. |
| 0:07 | Lena's name lights up in all three | Same person. |
| 0:08 | $29,375 counts up; the fraud statistic | Over twenty-nine thousand dollars, paid to a supplier Lena created, by Lena. |
| 0:14 | EIDETIC | This is Eidetic. |
| 0:16 | Priya's request | Priya asks to approve payments, to cover a colleague's leave. Routine. |
| 0:21 | The red lock | But Priya can already create suppliers. |
| 0:25 | Trace, step by step | Last time, this role went wrong. One Relate query walks what followed. |
| 0:32 | Dragging the $5,000 line | Drag the approval line down to forty-seven hundred, and it catches all six. |
| 0:37 | Rewrite history | What if that approval had been denied? Relate replays the year, then rolls back. |
| 0:43 | A CUT switch, then green | Flip a switch. Relate cuts the link, re-checks, and rolls back. |
| 0:48 | Solve | Solve finds the fix that affects the fewest people. |
| 0:52 | The agent firewall | An agent gets the request. A blind approval: refused. A workaround: blocked. Admin rights instead: blocked. A safe cover: allowed, for a person to sign. |
| 1:01 | Decide | The reviewer denies, cites the decision that went wrong, and signs it into the graph. |
| 1:07 | The Cypher terminal | Every answer is Cypher on Relate, running in this browser tab. |
| 1:12 | The AWS world | And the same panel runs on a real AWS IAM lab. |
| 1:17 | The Claude Code run | Claude Code drives it too, through Relate's MCP server. It finds the fraud with Cypher. Asked to approve with no expiry, Eidetic refuses, in code. |
| 1:28 | The scoreboard | Claude gets the same answers. The graph gets them every time, offline, with no tokens, and remembers why. |
| 1:36 | Outro | Eidetic. Decide once. Remember why. Built on Relate. |

About 220 words. Each line is at most about 2.5 words a second for its slot.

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

If the voice runs long anywhere, the trace (0:25) and Solve (0:48) lines have the most slack.
