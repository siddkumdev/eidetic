"""An original music bed for the demo, synthesised here so there is no licence to worry about.

    python music.py        (needs numpy; reads src/cuts.json, writes public/music/bed.wav)

100 BPM in A minor (Am F C G). Cold open: a low drone and a heartbeat. Title: an impact. Main: kick, offbeat hats,
a pulsing bass and a pad. Proof: the same, brighter. Outro: the pad alone, fading.
"""
import json
import wave
from pathlib import Path

import numpy as np

SR = 44100
BEAT = 60 / 100
FPS = 30
# section lengths in frames, as in src/scenes.tsx and src/shots.tsx (REVEAL + COLD_CARD, TITLE2, PROOF2, OUTRO_DURATION)
COLD, TITLE, PROOF, OUTRO = 330 + 84, 78, 570, 240  # PROOF = AGENT + SCORE

here = Path(__file__).parent
main = sum(round(c["len"] * FPS) for c in json.loads((here / "src" / "cuts.json").read_text(encoding="utf-8"))["main"])
t_title = COLD / FPS
t_main = (COLD + TITLE) / FPS
t_proof = t_main + main / FPS
t_outro = t_proof + PROOF / FPS
total = t_outro + OUTRO / FPS
n = int(total * SR) + SR
out = np.zeros((n, 2))
rng = np.random.default_rng(7)

A2 = 110.0
CHORDS = [(0, 3, 7), (-4, 0, 3), (3, 7, 10), (-2, 2, 5)]  # Am F C G, semitones from A
hz = lambda semi, base=A2: base * 2 ** (semi / 12)


def add(at, sig, pan=0.0, gain=1.0):
    i = int(at * SR)
    if i >= n:
        return
    sig = sig[: n - i] * gain
    out[i : i + len(sig), 0] += sig * (1 - max(0, pan))
    out[i : i + len(sig), 1] += sig * (1 + min(0, pan))


def env(length, attack, release):
    m = int(length * SR)
    e = np.ones(m)
    a, r = int(attack * SR), int(release * SR)
    e[:a] = np.linspace(0, 1, a)
    e[m - r :] *= np.linspace(1, 0, r)
    return e


def lowpass(x, cutoff):
    k = 1 - np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):  # one-pole; fine for a few seconds at a time
        acc += k * (v - acc)
        y[i] = acc
    return y


def kick(level=1.0):
    t = np.arange(int(0.35 * SR)) / SR
    f = 45 + 80 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * level


def hat():
    t = np.arange(int(0.05 * SR)) / SR
    x = rng.standard_normal(len(t))
    return np.diff(x, prepend=0) * np.exp(-t * 90) * 0.12


def pad(chord, length, bright=900.0):
    t = np.arange(int(length * SR)) / SR
    x = np.zeros_like(t)
    for semi in chord:
        for detune in (-0.08, 0.08):
            f = hz(semi + 12, A2) * 2 ** (detune / 12)
            for h in range(1, 6):  # a soft saw: a few harmonics
                x += np.sin(2 * np.pi * f * h * t) / h
    x = x / 30 * env(length, 0.4, 0.6)
    return lowpass(x, bright)


def bass(semi, length):
    t = np.arange(int(length * SR)) / SR
    f = hz(semi - 12 if semi > 2 else semi, A2)
    x = np.tanh(1.6 * np.sin(2 * np.pi * f * t)) * np.exp(-t * 5)
    return x * 0.32


def riser(length):
    t = np.arange(int(length * SR)) / SR
    x = rng.standard_normal(len(t)) * (t / length) ** 2
    return lowpass(x, 3000) * 0.18


# cold open: drone and heartbeat
drone_len = t_title + 0.4
t = np.arange(int(drone_len * SR)) / SR
drone = (np.sin(2 * np.pi * A2 / 2 * t) + 0.4 * np.sin(2 * np.pi * A2 * t * 1.003)) * env(drone_len, 1.5, 0.4) * 0.18
add(0, drone)
b = 0.0
while b < t_title - 0.3:
    add(b, kick(0.55)); add(b + 0.24, kick(0.35))
    b += 2 * BEAT
add(t_title - 1.6, riser(1.6))

# title: the impact
add(t_title, kick(1.3))
tt = np.arange(int(2.2 * SR)) / SR
add(t_title, np.sin(2 * np.pi * 36 * tt) * np.exp(-tt * 2.2) * 0.6)
add(t_title, lowpass(rng.standard_normal(len(tt)) * np.exp(-tt * 3), 1800) * 0.25)

# main and proof: the groove, one chord a bar
bar = 4 * BEAT
b, k = t_main, 0
while b < t_outro:
    chord = CHORDS[k % 4]
    bright = 1400.0 if b >= t_proof else 900.0
    add(b, pad(chord, bar + 0.6, bright), gain=0.9)
    for i in range(4):
        at = b + i * BEAT
        if at >= t_outro:
            break
        add(at, kick(0.8))
        add(at + BEAT / 2, hat(), pan=0.3)
        for e in (0, 0.5):
            add(at + e * BEAT, bass(chord[0], BEAT / 2))
    b += bar
    k += 1
add(t_proof - 1.2, riser(1.2))

# outro: the pad alone, then nothing
add(t_outro, kick(1.0))
add(t_outro, pad(CHORDS[0], OUTRO / FPS, 700.0), gain=1.1)

out[: int(total * SR)] *= np.minimum(1, (total - np.arange(int(total * SR)) / SR) / 1.5)[:, None]  # fade the end
out = out[: int(total * SR)]
out /= np.abs(out).max() / 0.89
dest = here / "public" / "music" / "bed.wav"
dest.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(dest), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((out * 32767).astype("<i2").tobytes())
print(f"{dest}: {total:.1f} s; title {t_title:.1f}, main {t_main:.1f}, proof {t_proof:.1f}, outro {t_outro:.1f}")
