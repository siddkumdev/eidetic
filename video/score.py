"""The score: original, synthesised here (felt piano, analog-style pad, sub heartbeat, clockwork ticks), in five acts
locked to the cut. Writes public/audio/score.wav.

    python score.py        (needs numpy, scipy, numba)

D minor. Each act has its own bar grid, fitted so its first downbeat lands on the act's first frame: the tempo drifts
from 92 to 95 BPM as the story speeds up (times FAST, below), and every chord change falls on a bar line.
  Act 1, cold open: a drone, a heartbeat, three piano notes as the three records land, a riser, an impact on EIDETIC.
  Act 2, request and trace: a quiet broken-chord ostinato, soft ticks.
  Act 3, the line, rewrite, switches, Solve: bass eighths, sixteenth ticks, a top line; the pad opens up.
  Act 4, agent firewall and the Claude run: pared back to pad, pulse and downbeats.
  Act 5, scoreboard and outro: the harmony lifts (Bb F C) and resolves to D major, with the three-note signature.
"""
from itertools import cycle
from pathlib import Path

import numpy as np

from dsp import RNG, SR, env, hp, lp, modal, noise, place, reverb, saturate, secs, svf_lp, write
from timeline import FPS, HERE, sections

S, _ = sections()
END = S["end"]
FAST = 2  # tempo multiplier: every act gets FAST times as many bars in the same time
MOTIF = [74, 81, 88]  # D5 A5 E6: the signature (title, outro); sfx.py uses the same notes for "clear"
CHORDS = {"Dm": [50, 57, 62, 65], "Bb": [46, 53, 58, 62], "Gm": [43, 50, 55, 58], "A": [45, 52, 57, 61], "F": [41, 48, 53, 57],
          "C": [48, 55, 60, 64], "D": [50, 57, 62, 66], "Asus": [45, 52, 57, 62]}


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def piano(m, vel=0.5, dur=1.0):
    """Felt piano: stiff-string partials (slightly sharp), two detuned strings, felt-softened brightness, a damper."""
    f0 = hz(m)
    t60 = float(np.clip(7.5 * 2 ** (-(m - 48) / 20), 1.2, 9.0))
    length = min(t60, dur + 1.2)
    n = np.arange(1, 11)
    fn = n * f0 * np.sqrt(1 + 0.00025 * n ** 2)
    bright = 700 + 2600 * vel
    amps = (1 / n ** 1.15) / (1 + (fn / bright) ** 2)
    decays = t60 / (1 + 0.45 * (n - 1))
    tone = 0.5 * (modal(fn * 2 ** (0.7 / 1200), decays, amps, length) + modal(fn * 2 ** (-0.7 / 1200), decays, amps, length))
    t = np.arange(len(tone)) / SR
    tone *= np.minimum(1, t / 0.003) * np.where(t > dur, np.exp(-(t - dur) / 0.22), 1.0)
    thump = lp(noise(0.012), 900) * env(secs(0.012), 0.001, 0.004)
    tone[: len(thump)] += 0.03 * thump
    return vel * tone / (np.abs(tone).max() + 1e-9)


def pad(notes, start, stop, cutoff, gain=0.12, attack=1.2, release=2.0):
    """Analog-style pad: three detuned saws a note per side through a moving low-pass; cutoff(t) in Hz."""
    n = secs(stop - start + release)
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for side, detunes in enumerate(((-7, 0, 5), (-5, 0, 7))):
        x = np.zeros(n)
        for m in notes:
            for c in detunes:
                ph = (hz(m) * 2 ** (c / 1200) * t + RNG.uniform()) % 1.0
                x += 2 * ph - 1
            x += 0.6 * np.sin(2 * np.pi * hz(m - 12) * t)
        cut = np.array([cutoff(start + s) for s in t[:: 256]])
        out[:, side] = svf_lp(x / (3 * len(notes)), np.repeat(cut, 256)[:n], 0.9)
    shape = np.minimum(1, t / attack) * np.clip((stop - start + release - t) / release, 0, 1)
    return gain * out * shape[:, None]


def heartbeat(level=1.0):
    t = np.arange(secs(0.5)) / SR
    def beat(a):
        f = 42 + 26 * np.exp(-t / 0.03)
        return a * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.09) * np.minimum(1, t / 0.004)
    x = beat(1.0)
    k = secs(0.27)
    x[k:] += beat(0.6)[: len(x) - k]
    return level * x


def tick(accent=1.0):
    j = RNG.uniform(0.96, 1.04)
    strike = noise(0.0008)
    return 0.22 * accent * modal([3200 * j, 5150 * j, 7400 * j], [0.025, 0.017, 0.011], [1, 0.6, 0.35], 0.06, strike)


def bass(m, dur):
    t = np.arange(secs(dur + 0.15)) / SR
    x = np.sin(2 * np.pi * hz(m) * t) + 0.25 * np.sin(4 * np.pi * hz(m) * t)
    return 0.32 * lp(x, 320) * np.minimum(1, t / 0.006) * np.exp(-t / (dur * 0.9))


def riser(length):
    n = secs(length)
    t = np.arange(n) / SR
    cut = 250 * (6000 / 250) ** (t / length) ** 2
    x = svf_lp(noise(length), cut, 2.5)
    return 0.12 * x * (t / length) ** 2.2


def impact():
    t = np.arange(secs(3.2)) / SR
    f = 34 + 40 * np.exp(-t / 0.08)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.9) * np.minimum(1, t / 0.003)
    crack = lp(noise(0.1), 2500) * env(secs(0.1), 0.001, 0.03)
    sub[: len(crack)] += 0.25 * crack
    return 0.9 * sub


def bars(start, stop, n):
    """n equal bars from start to stop; returns (bar starts, beat length) for 4/4."""
    n *= FAST
    bar = (stop - start) / n
    return [start + i * bar for i in range(n)], bar / 4


def build():
    dry = np.zeros((secs(END + 1), 2))      # sub, bass, impact
    keys = np.zeros_like(dry)              # piano and ticks: medium room
    wash = np.zeros_like(dry)              # pad: long hall

    # ---- Act 1: cold open --------------------------------------------------------------------------------------------
    title = S["title"]
    open_cut = lambda t: 260 + 500 * min(1, t / S["stat"]) + 1600 * max(0, (t - S["stat"]) / (title - S["stat"])) ** 2
    place(wash, 0, pad([38, 45, 53], 0.0, title, open_cut, gain=0.16, attack=2.5, release=0.6))
    t, gap = 0.5, 1.0 / FAST
    while t < title - 0.2:  # 60 BPM, quickening through the statistic card into the title
        place(dry, t, heartbeat(0.32 if t < S["stat"] else 0.45))
        if t > S["stat"]:
            gap = max(0.55 / FAST, gap * 0.88)
        t += gap
    for i, m in enumerate((62, 65, 69)):  # one note per record card as it lands (frames 10, 40, 70 + settle)
        place(keys, (16 + 30 * i) / FPS, piano(m, 0.42, 1.6), pan=-0.35 + 0.35 * i)
    place(keys, 112 / FPS, piano(46, 0.3, 2.0), pan=-0.2)  # the lines start to join: a low Bb under the D minor
    place(keys, 120 / FPS, piano(58, 0.22, 2.0), pan=0.2)
    place(keys, 226 / FPS, piano(33, 0.55, 3.0))         # the count lands: low A, the dominant, unresolved
    place(keys, 226 / FPS, piano(45, 0.4, 3.0))
    place(wash, title - 2.2, riser(2.2))
    place(dry, title + 1 / FPS, impact())
    for m, k in ((26, 0.7), (38, 0.6), (45, 0.45)):
        place(keys, title + 1 / FPS, piano(m, k, 2.4))
    for i, m in enumerate(MOTIF):
        place(keys, title + 0.42 + 0.2 * i, piano(m, 0.33, 1.4), pan=-0.2 + 0.2 * i)
    place(wash, title + 0.3, pad(CHORDS["Dm"][:3], title + 0.3, S["main"], lambda t: 700, gain=0.08, attack=1.5, release=1.0))

    # ---- Act 2: the request and the trace ----------------------------------------------------------------------------
    act = {c.get("head"): c["start"] for c in sections()[1]}
    a3, a4 = act["The $5,000 line"], act["Agent firewall"]  # Act 3 starts on the line beat, Act 4 on the agent
    starts, beat = bars(S["main"], a3, 6)
    prog = ["Dm", "Dm", "Bb", "Bb", "Gm", "A"]
    for b, name in zip(starts, cycle(prog)):
        ch = CHORDS[name]
        place(wash, b, pad(ch[:3], b, b + 4 * beat, lambda t: 850 + 150 * np.sin(t * 0.7), gain=0.10, attack=0.6, release=1.2))
        pat = [ch[3] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12]
        for e in range(8):
            place(keys, b + e * beat / 2 + RNG.normal(0, 0.006), piano(pat[e % 4] - 12, 0.24 + 0.05 * (e % 2 == 0) + RNG.normal(0, 0.02), beat * 0.45),
                  pan=0.25 * np.sin(e))
            place(keys, b + e * beat / 2, tick(0.35 if e % 2 else 0.5), pan=0.3 if e % 2 else -0.3)
        place(dry, b, heartbeat(0.22))
        place(dry, b + 2 * beat, heartbeat(0.15))

    # ---- Act 3: the line, rewrite, the switches, Solve ---------------------------------------------------------------
    starts, beat = bars(a3, a4, 8)
    prog = ["Dm", "Bb", "F", "C", "Dm", "Bb", "Gm", "A"]
    top = [74, 74, 72, 72, 77, 74, 70, 73]
    for k, (b, name) in enumerate(zip(starts, cycle(prog))):
        ch = CHORDS[name]
        span = (b - a3) / (a4 - a3)
        place(wash, b, pad(ch[:3], b, b + 4 * beat, lambda t, s=span: 1000 + 1400 * s, gain=0.10, attack=0.4, release=1.0))
        pat = [ch[3] + 12, ch[1] + 12, ch[2] + 12, ch[1] + 12]
        for e in range(8):
            place(keys, b + e * beat / 2 + RNG.normal(0, 0.005), piano(pat[e % 4] - 12, 0.26 + 0.06 * (e % 2 == 0), beat * 0.45), pan=0.25 * np.sin(e))
            place(dry, b + e * beat / 2, bass(ch[0] - 12, beat * 0.42))
        for s in range(16):
            place(keys, b + s * beat / 4 + RNG.normal(0, 0.003), tick(0.6 if s % 4 == 0 else 0.3 if s % 2 == 0 else 0.18), pan=0.35 * (1 if s % 2 else -1))
        place(keys, b, piano(top[k % len(top)], 0.4, 3 * beat), pan=0.15)

    # ---- Act 4: the agent firewall and the Claude run -----------------------------------------------------------------
    starts, beat = bars(a4, S["score"], 14)
    prog = ["Dm", "Dm", "Bb", "Bb", "Gm", "Gm", "A", "A", "Dm", "Dm", "Bb", "Bb", "Gm", "Asus"]
    for b, name in zip(starts, cycle(prog)):
        ch = CHORDS[name]
        quiet = b >= S["proof"]
        place(wash, b, pad(ch[:3], b, b + 4 * beat, lambda t: 650, gain=0.09, attack=0.5, release=1.2))
        place(keys, b, piano(ch[0], 0.3, 4 * beat), pan=-0.15)
        place(keys, b + beat * 2, piano(ch[1] + 12, 0.18, 2 * beat), pan=0.15)
        for q in range(4):
            place(dry, b + q * beat, heartbeat(0.12 if quiet else 0.17))
            if not quiet:
                place(keys, b + q * beat + beat / 2, tick(0.25), pan=0.3)

    # ---- Act 5: the scoreboard lifts; the outro resolves --------------------------------------------------------------
    starts, beat = bars(S["score"], S["outro"], 3)
    for b, name in zip(starts, cycle(["Bb", "F", "C"])):
        ch = CHORDS[name]
        place(wash, b, pad(ch[:3], b, b + 4 * beat, lambda t: 1800, gain=0.11, attack=0.4, release=1.0))
        arp = [ch[0], ch[1], ch[2], ch[3], ch[2] + 12, ch[3] + 12, ch[1] + 24, ch[2] + 12]
        for e in range(8):
            place(keys, b + e * beat / 2 + RNG.normal(0, 0.004), piano(arp[e], 0.25 + 0.02 * e, beat), pan=-0.3 + 0.08 * e)
            place(dry, b + e * beat / 2, bass(ch[0] - 12, beat * 0.4))
            place(keys, b + e * beat / 2, tick(0.3), pan=0.25 if e % 2 else -0.25)
    o = S["outro"]
    place(wash, o, pad(CHORDS["D"], o, END - 1.0, lambda t: 1500, gain=0.12, attack=0.8, release=1.0))
    for m, v in ((38, 0.5), (50, 0.4), (54, 0.32), (57, 0.32)):
        place(keys, o, piano(m, v, 6.0))
    for i, m in enumerate(MOTIF):
        place(keys, o + 0.9 + 0.32 * i, piano(m, 0.32, 3.0), pan=-0.25 + 0.25 * i)
    place(dry, o, impact() * 0.35)

    # ---- the room, then the bus ----------------------------------------------------------------------------------------
    mix = dry + reverb(keys, rt60=2.4, damping=5500, mix=0.32) + reverb(wash, rt60=4.0, damping=3500, predelay=0.03, size=1.3, mix=0.45)
    mix = hp(saturate(mix * 1.2, 1.3), 28)
    n = len(mix)
    t = np.arange(n) / SR
    fade = np.clip((END - t) / 3.0, 0, 1) ** 1.5 * np.minimum(1, t / 0.4)
    return (mix * fade[:, None])[: secs(END)]


if __name__ == "__main__":
    out = HERE / "public" / "audio"
    out.mkdir(parents=True, exist_ok=True)
    x = build()
    x *= 10 ** (-1 / 20) / np.abs(x).max()
    write(out / "score.wav", x)
    print(f"{out / 'score.wav'}: {len(x) / SR:.1f} s")
