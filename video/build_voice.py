"""Build public/voice/voiceover.wav from the two raw takes: clean them, cut each line at its pauses, place it on its beat.

    python build_voice.py        (needs numpy and scipy; reads public/voice/raw/part1.wav and part2.wav)

LINES says where each script line (VOICEOVER.md) sits in a take; the takes were read with a pause after every line.
Beats come from the video's own layout (src/cuts.json and the section lengths below, as in Demo.tsx), so a re-cut moves
the voice with it. Part 2 re-reads the Claude line (the part 1 take of it trails off), then the scoreboard and the outro.
"""
import json
import subprocess
from pathlib import Path

import numpy as np

from clean_voice import SR, clean, load

HERE = Path(__file__).parent
RAW = HERE / "public" / "voice" / "raw"
FPS = 30
REVEAL, COLD_CARD, TITLE2, AGENT, SCORE = 456, 84, 78, 345, 240  # frames, as in src/scenes.tsx

# (take, speech starts, speech ends, beat, seconds after the beat): speech bounds measured on the takes' loudness
LINES = [
    (1, 1.02, 7.88, "open", 0.30),     # Three records, from three systems ... Each one looks fine.
    (1, 10.92, 11.81, "open", 8.12),   # Same person.          (the cards join at frame 228: 7.6 s)
    (1, 14.58, 19.36, "open", 9.82),   # Over twenty-nine thousand dollars ... by Lena.   (the money counts from 9.7 s)
    (1, 21.89, 23.16, "title", 0.25),  # This is Eidetic.
    (1, 26.61, 31.29, 0, 0.25),        # Priya asks to approve payments ...
    (1, 33.94, 35.98, 1, 0.25),        # But Priya can already create suppliers.
    (1, 38.67, 44.15, 2, 0.30),        # Last time, this role went wrong ...
    (1, 46.69, 52.06, 3, 0.10),        # Drag the approval line down ...
    (1, 55.20, 59.93, 4, 0.30),        # What if that approval had been denied? ...
    (1, 63.14, 66.39, 5, 0.25),        # Flip a switch ...
    (1, 69.12, 72.17, 6, 0.25),        # Solve finds the fix ...
    (1, 74.64, 82.36, 7, 0.30),        # An agent gets the request ...
    (1, 85.18, 89.94, 8, 0.30),        # The reviewer denies ...
    (1, 92.81, 96.51, 9, 0.30),        # Every answer is Cypher on Relate ...
    (1, 100.02, 103.58, 10, 0.25),     # And the same panel runs on a real AWS IAM lab.
    (2, 0.96, 11.81, "agent", 0.20),   # Claude Code drives it too ... in code.
    (2, 12.68, 18.29, "score", 0.30),  # Claude gets the same answers ...
    (2, 20.02, 23.36, "outro", 0.50),  # Eidetic. Decide once. Remember why. Built on Relate.
]
PAD_IN, PAD_OUT, FADE_IN, FADE_OUT = 0.12, 0.25, 0.02, 0.08
POLISH = ",".join([  # after the noise is gone: trim rumble, ease the boxy band the hum sat in, a little presence, even out the level
    "highpass=f=80", "equalizer=f=420:width_type=o:w=1:g=-2", "equalizer=f=3500:width_type=o:w=1.2:g=2", "deesser=i=0.3",
    "acompressor=threshold=-26dB:ratio=3:attack=8:release=150:makeup=3"])
TARGET_LUFS, PEAK = -16.0, -1.5


def beats():
    main = [round(c["len"] * FPS) for c in json.loads((HERE / "src" / "cuts.json").read_text(encoding="utf-8"))["main"]]
    t = {"open": 0, "title": REVEAL + COLD_CARD}
    at = t["title"] + TITLE2
    for i, n in enumerate(main):
        t[i] = at
        at += n
    t["agent"], t["score"], t["outro"] = at, at + AGENT, at + AGENT + SCORE
    return {k: v / FPS for k, v in t.items()}, (at + AGENT + SCORE + 240) / FPS


def ffmpeg_filter(x, chain):
    out = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", chain, "-f", "f32le", "-"],
                         input=x.astype(np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).astype(np.float64)


def loudness(x):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "ebur128=peak=true", "-f", "null", "-"],
                         input=x.astype(np.float32).tobytes(), capture_output=True).stderr.decode()
    summary = err[err.rindex("Summary:"):]
    return float(summary.split("I:")[1].split()[0])


if __name__ == "__main__":
    takes = {k: ffmpeg_filter(clean(load(str(RAW / f"part{k}.wav"))), POLISH) for k in (1, 2)}
    at, total = beats()
    track = np.zeros(int((total + 1) * SR))
    prev_end, report, spoken = 0.0, [], []
    for n, (take, a, b, beat, off) in enumerate(LINES, 1):
        x = takes[take]
        s, e = int(max(0, a - PAD_IN) * SR), int(min(len(x) / SR, b + PAD_OUT) * SR)
        seg = x[s:e].copy()
        fi, fo = int(FADE_IN * SR), int(FADE_OUT * SR)
        seg[:fi] *= np.linspace(0, 1, fi)
        seg[-fo:] *= np.linspace(1, 0, fo)
        start = at[beat] + off - PAD_IN
        assert start >= prev_end - 0.05, f"line {n} would start before line {n - 1} ends ({start:.2f} < {prev_end:.2f})"
        i = int(start * SR)
        track[i:i + len(seg)] += seg
        prev_end = start + len(seg) / SR
        spoken.append([round(start + PAD_IN, 2), round(prev_end - PAD_OUT, 2)])
        nxt = [v for k, v in at.items() if v > at[beat] + 0.01]
        room = (min(nxt) if nxt else total) - (start + PAD_IN)
        report.append(f"{n:>2}  {start + PAD_IN:6.2f}-{prev_end - PAD_OUT:6.2f}  speech {b - a:4.1f}s  until next beat {room:4.1f}s" + ("  OVER" if b - a > room + 0.3 else ""))
    gain = 10 ** ((TARGET_LUFS - loudness(track)) / 20)
    track = ffmpeg_filter(track * gain, f"alimiter=limit={10 ** (PEAK / 20):.3f}:attack=2:release=50:level=false")
    dst = HERE / "public" / "voice" / "voiceover.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s16le", str(dst)],
                   input=track.astype(np.float32).tobytes(), check=True)
    (HERE / "src" / "voice.json").write_text(json.dumps(spoken) + "\n", encoding="utf-8", newline="\n")  # Demo.tsx lowers the music under these
    print("\n".join(report))
    print(f"{dst}: {len(track) / SR:.1f} s, {loudness(track):.1f} LUFS (target {TARGET_LUFS})")
