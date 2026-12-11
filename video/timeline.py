"""Where things happen in the finished video, in seconds: shared by score.py, sfx.py and mix.py.

Section lengths come from src/scenes.tsx and src/shots.tsx, the cuts from src/cuts.json (make_cuts.py), and what changed
on screen during the recording from run/screen.txt (record.mjs logs it against the painted frames of run/raw.mp4).
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
FPS = 30


def frames(name, src="src/scenes.tsx"):
    return int(re.search(rf"export const {name} = (\d+);", (HERE / src).read_text(encoding="utf-8")).group(1))


REVEAL, COLD_CARD, TITLE2, AGENT, SCORE = (frames(n) for n in ("REVEAL", "COLD_CARD", "TITLE2", "AGENT", "SCORE"))
OUTRO = frames("OUTRO_DURATION", "src/shots.tsx")
CUTS = json.loads((HERE / "src" / "cuts.json").read_text(encoding="utf-8"))["main"]


def sections():
    """Start of each section in seconds, as Demo.tsx lays them out (every length rounded to whole frames)."""
    t = {"cold": 0, "stat": REVEAL, "title": REVEAL + COLD_CARD, "main": REVEAL + COLD_CARD + TITLE2}
    at, cuts = t["main"], []
    for c in CUTS:
        n = round(c["len"] * FPS)
        cuts.append({**c, "start": at / FPS, "end": (at + n) / FPS})
        at += n
    t.update(proof=at, score=at + AGENT, outro=at + AGENT + SCORE, end=at + AGENT + SCORE + OUTRO)
    return {k: v / FPS for k, v in t.items()}, cuts


def to_video(t_raw, cuts):
    """A second of run/raw.mp4 to a second of the video, or None when that moment was cut out."""
    for c in cuts:
        rate = c.get("rate", 1.0)
        # events.txt keeps hundredths, so a cut can start up to 10 ms after the screen change it is anchored on
        if c["from"] - 0.01 <= t_raw < c["from"] + (c["end"] - c["start"]) * rate:
            return c["start"] + max(0.0, t_raw - c["from"]) / rate
    return None


def screen_events():
    """[(video seconds, name, value)] for every logged screen change that made it into the cut."""
    _, cuts = sections()
    out = []
    for line in (HERE / "run" / "screen.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        t, name, value = (line.split("\t") + [""])[:3]
        v = to_video(float(t), cuts)
        if v is not None:
            out.append((round(v, 4), name, value))
    return out


if __name__ == "__main__":
    s, cuts = sections()
    print({k: round(v, 3) for k, v in s.items()})
    for e in screen_events():
        if e[1] != "limit":
            print(f"{e[0]:7.3f}  {e[1]:8s} {e[2][:50]}")
