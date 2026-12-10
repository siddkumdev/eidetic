"""Turn the storyboard (cut_spec.json: clips tied to game events) into src/cuts.json and one short clip file per cut,
using the events log the recording run writes. The same edit then fits any take of the scripted run.

    python make_cuts.py <run dir with events.txt and raw.mp4>

events.txt contract (the game or bot writes it): one event per line, "<seconds> <anchor> [any text]".
The first line with an anchor names it; repeats are also numbered: "cast" -> cast1, cast2, ...
"""
import json
import re
import subprocess
import sys
from pathlib import Path

run = Path(sys.argv[1])
here = Path(__file__).parent
spec = json.loads((here / "cut_spec.json").read_text(encoding="utf-8"))
fps = int(spec.get("_fps", 30))

anchors: dict[str, float] = {}
seen: dict[str, int] = {}
for line in (run / "events.txt").read_text(encoding="utf-8").splitlines():
    m = re.match(r"\s*([\d.]+)\s+(\S+)", line)
    if not m:
        continue
    t, name = float(m.group(1)), m.group(2)
    seen[name] = seen.get(name, 0) + 1
    anchors.setdefault(name, t)
    anchors.setdefault(f"{name}{seen[name]}", t)

out: dict[str, list] = {}
missing = []
for sec, cuts in spec.items():
    if sec.startswith("_"):
        continue
    out[sec] = []
    for c in cuts:
        if c["at"] not in anchors:
            missing.append(c["at"])
            continue
        cut = {"from": round(max(0.0, anchors[c["at"]] + c.get("off", 0.0)), 2), "len": c["len"]}
        for k in ("caption", "minLen", "focus", "zoom", "rate", "head", "phrase"):
            if k in c:
                cut[k] = c[k]
        out[sec].append(cut)

# each cut becomes its own short all-intra file with zero-based timestamps: Remotion cannot seek reliably far into a
# long take, and with normal keyframes the render stutters because it cannot land on exact frames
clips = here / "public" / "footage" / "clips"
clips.mkdir(parents=True, exist_ok=True)
for old in clips.glob("*.mp4"):
    old.unlink()
for sec, cuts in out.items():
    for i, c in enumerate(cuts):
        name = f"{sec}_{i}.mp4"
        ln = max(float(c["len"]) * float(c.get("rate", 1.0)), float(c.get("minLen", 0.0))) + 0.5  # a faster clip uses more footage
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(c["from"]), "-i", str(run / "raw.mp4"), "-t", f"{ln:.2f}",
                        "-vf", f"fps={fps},setpts=N/{fps}/TB", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
                        "-g", "1", "-bf", "0", "-avoid_negative_ts", "make_zero", "-use_editlist", "0", "-pix_fmt", "yuv420p",
                        "-an", str(clips / name)], check=True)  # screen footage has no sound
        c["src"] = f"footage/clips/{name}"
(here / "src" / "cuts.json").write_text(json.dumps(out, indent=1), encoding="utf-8", newline="\n")
print("anchors:", {k: round(v, 1) for k, v in anchors.items()})
print(f"footage seconds used: {sum(c['len'] for s in out.values() for c in s):.1f}; missing anchors: {missing or 'none'}")
