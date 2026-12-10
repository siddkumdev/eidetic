"""Check that each key sound starts on the frame its picture changes, in the rendered video.

    python verify_sync.py out/demo-master.mp4        (needs numpy)

For a handful of events the picture changes in an unmistakable way (a colour appears, the screen goes dark); this finds the first
video frame where it does, finds where the matching sound begins in the file's own audio, and prints the difference in frames.
"""
import json
import subprocess
import sys

import numpy as np

from mix import ENCODER_DELAY
from timeline import FPS, HERE

SR, W, H = 48000, 320, 180
src = sys.argv[1]
cues = {c["cue"]: c["t"] for c in json.loads((HERE / "public" / "audio" / "sfx_cues.json").read_text(encoding="utf-8"))}

raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
frames = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3).astype(int)
aud = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True).stdout, np.float32)

R, G, B = frames[..., 0], frames[..., 1], frames[..., 2]
count = {"red": ((R > 170) & (G < 90) & (B < 90)).sum((1, 2)), "green": ((G > 140) & (R < 90) & (B < 140)).sum((1, 2)),
         "amber": ((R > 200) & (G > 130) & (G < 200) & (B < 80)).sum((1, 2)), "light": frames.mean((1, 2, 3))}


def step_frame(series, around, span=0.35, rising=True):
    """The first frame near `around` where the series crosses halfway between its level before and after."""
    a, b = max(0, int((around - span) * FPS)), min(len(series) - 1, int((around + span) * FPS))
    lo, hi = np.median(series[a:a + 3]), np.median(series[b - 2:b + 1])
    mid = (lo + hi) / 2
    idx = [i for i in range(a, b) if (series[i] < mid <= series[i + 1] if hi > lo else series[i] > mid >= series[i + 1])]
    return (idx[0] + 1) if idx else None


def audio_offset():
    """How far the rendered file's audio sits from public/audio/final_mix.wav, in samples (cross-correlated over four 8 s stretches)."""
    from scipy.signal import correlate
    want = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(HERE / "public" / "audio" / "final_mix.wav"), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                                        capture_output=True).stdout, np.float32)
    lags = []
    for t0 in (10, 30, 50, 70):
        a, b = aud[t0 * SR:(t0 + 8) * SR], want[t0 * SR:(t0 + 8) * SR]
        c = correlate(a[: len(b)], b[: len(a)], mode="full", method="fft")
        lags.append(int(np.argmax(c)) - (len(b) - 1))
    return lags


def jump_frame(t, span=0.2):
    """The frame near t where the picture changes most from the one before it, at 960x540 so small text counts."""
    t0 = max(0.0, t - span)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{2 * span:.3f}", "-i", src, "-vf", f"fps={FPS},scale=960:540", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True).stdout
    g = np.frombuffer(raw, np.uint8).reshape(-1, 540, 960).astype(int)
    d = np.abs(np.diff(g, axis=0)).sum((1, 2))
    k = int(np.argmax(d)) + 1
    return round(t0 * FPS) + k


lags = audio_offset()
print(f"audio in the file vs final_mix.wav: {[round(1000 * l / SR, 2) for l in lags]} ms; the mix starts {1000 * ENCODER_DELAY / SR:.2f} ms early on purpose, "
      f"so the file is {[round(1000 * (l - ENCODER_DELAY) / SR, 2) for l in lags]} ms from the intended time (a frame is {1000 / FPS:.1f} ms)\n")
print(f"{'cue':20s} {'designed':>9s} {'picture changes':>16s}  difference")
for name, kind, rising in [("LOCK", "red", True), ("PROVED CLEAR", "green", True), ("SOLVED", "green", True), ("title hit", "light", False)]:
    t = cues[name]
    f = step_frame(count[kind], t, rising=rising)
    print(f"{name:20s} {t:8.3f}s {f / FPS:9.3f}s (f{f}) {(t * FPS - f):+5.1f} frames")
for name in ("REFUSED", "BLOCKED", "ALLOWED", "history rewritten", "SIGNED", "run query", "AWS LOCK", "trace step 4", "CUT switch", "marker 1"):
    t = cues[name]
    f = jump_frame(t)
    print(f"{name:20s} {t:8.3f}s {f / FPS:9.3f}s (f{f}) {(t * FPS - f):+5.1f} frames   (largest picture change within 0.2 s)")
