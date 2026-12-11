"""The signal-box sound effects: relays, toggles, detents, a stamp, paper, a counter, glass. Synthesised from physical models
(struck bodies = decaying partials, contacts = filtered noise bursts), placed on the exact frame of each visual event.

    python sfx.py       (needs numpy, scipy, numba; reads run/screen.txt, src/cuts.json)  ->  public/audio/sfx.wav, sfx_cues.json

Every hit is restrained: peaks sit well below the score, no beeps. Cue times come from timeline.py: scene animations from
the frame numbers in src/scenes.tsx, everything the page did from the events record.mjs logged against the painted frames.
"""
import json

import numpy as np

from dsp import RNG, SR, bp, env, hp, lp, modal, noise, place, reverb, secs, svf_lp, write
from timeline import FPS, HERE, REVEAL, sections, screen_events, to_video

S, CUTS = sections()
EV = screen_events()
CUES = []


def cue(name, t, sig, pan=0.0, gain=1.0):
    CUES.append({"cue": name, "t": round(t, 4)})
    place(BUS, t, sig, pan, gain)


def bezier(x1, y1, x2, y2):
    """CSS cubic-bezier easing, as the video's ramp() uses it."""
    def f(x):
        lo, hi = 0.0, 1.0
        for _ in range(40):
            m = (lo + hi) / 2
            bx = 3 * (1 - m) ** 2 * m * x1 + 3 * (1 - m) * m ** 2 * x2 + m ** 3
            lo, hi = (m, hi) if bx < x else (lo, m)
        m = (lo + hi) / 2
        return 3 * (1 - m) ** 2 * m * y1 + 3 * (1 - m) * m ** 2 * y2 + m ** 3
    return f


EASE_OUT = bezier(0.22, 1, 0.36, 1)
fr = lambda f: f / FPS
pan_of = lambda x: float(np.clip((x - 800) / 800 * 0.8, -0.8, 0.8))  # a page x (of 1600) to a stereo position


# ---- the sounds --------------------------------------------------------------------------------------------------------
def click(level=1.0, bright=1.0):
    """A switch contact: a 1 ms noise burst through a band and two small bodies ringing."""
    j = RNG.uniform(0.95, 1.05)
    body = modal([2100 * j, 3400 * j, 5200 * j], [0.018, 0.012, 0.008], [1, 0.7, 0.4], 0.05, noise(0.0006))
    burst = bp(noise(0.004), 1800, 6500) * env(secs(0.004), 0.0003, 0.0012)
    x = np.zeros(secs(0.05))
    x[: len(burst)] += 0.6 * burst
    x += 0.5 * bright * body
    return 0.55 * level * x


def relay(level=1.0, heavy=1.0, chatter=True):
    """An electromechanical relay closing: armature clack, a low body, and the contact bouncing twice."""
    n = secs(0.35)
    x = np.zeros(n)
    clack = bp(noise(0.012), 700 * (1.2 - 0.4 * heavy), 4200) * env(secs(0.012), 0.0006, 0.004)
    x[: len(clack)] += 0.9 * clack
    x += 0.8 * modal([150 * (1.0 + 0.2 * (1 - heavy)), 310, 740, 1180], [0.16 * heavy + 0.04, 0.10, 0.07, 0.04], [1, 0.55, 0.35, 0.2], 0.35, noise(0.001))
    t = np.arange(n) / SR
    x += 0.7 * heavy * np.sin(2 * np.pi * (70 + 40 * np.exp(-t / 0.02)) * t) * np.exp(-t / 0.07)
    if chatter:
        for d, g in ((0.011, 0.35), (0.019, 0.18)):
            k = secs(d)
            x[k:k + len(clack)] += g * clack[: n - k][: len(clack)]
    return 0.7 * level * lp(x, 9000)


def thud(level=1.0, f0=62, seconds=0.28):
    t = np.arange(secs(seconds)) / SR
    x = np.sin(2 * np.pi * np.cumsum(f0 * (1 + 0.6 * np.exp(-t / 0.025))) / SR) * np.exp(-t / (seconds / 4)) * np.minimum(1, t / 0.002)
    thump = lp(noise(0.02), 500) * env(secs(0.02), 0.001, 0.006)
    x[: len(thump)] += 0.3 * thump
    return level * x


def toggle(level=1.0):
    """A heavy toggle thrown: the snap of the lever, then the thunk of it seating, a short spring ring."""
    n = secs(0.4)
    x = np.zeros(n)
    snap = bp(noise(0.010), 1200, 5000) * env(secs(0.010), 0.0005, 0.0035)
    x[: len(snap)] += 0.8 * snap
    k = secs(0.034)
    seat = thud(1.0, 95, 0.2)
    x[k:k + len(seat)] += 0.95 * seat
    ring = modal([2260, 3380, 4710], [0.09, 0.06, 0.04], [0.5, 0.3, 0.2], 0.12, noise(0.0005))
    x[k:k + len(ring)] += 0.35 * ring
    return 0.8 * level * lp(x, 8500)


def stamp(level=1.0):
    """An archival stamp: rubber coming down, a dull wooden knock, a breath of paper."""
    n = secs(0.5)
    x = np.zeros(n)
    x += 0.9 * modal([110, 245, 430, 810], [0.14, 0.09, 0.06, 0.03], [1, 0.6, 0.35, 0.2], 0.5, lp(noise(0.004), 1800))
    pap = lp(noise(0.14), 3200) * env(secs(0.14), 0.002, 0.045)
    x[: len(pap)] += 0.35 * pap
    t = np.arange(n) / SR
    x += 0.5 * np.sin(2 * np.pi * 58 * t) * np.exp(-t / 0.09)
    return level * lp(x, 7000)


def card(level=1.0):
    """A card laid on felt: a soft broadband brush, then a dull pat."""
    n = secs(0.22)
    x = lp(noise(0.22), 2600) * env(n, 0.012, 0.03, 5)
    t = np.arange(n) / SR
    x += 0.8 * np.sin(2 * np.pi * 105 * t) * np.exp(-t / 0.035) * np.minimum(1, t / 0.006)
    return 0.5 * level * x


def paper_tick(level=1.0):
    return 0.35 * level * hp(lp(noise(0.012), 5200), 900) * env(secs(0.012), 0.0008, 0.0035)


def counter(level=1.0, pitch=1.0):
    """A mechanical counter wheel advancing one digit: a click with a short ratchet tail."""
    j = RNG.uniform(0.97, 1.03)
    return 0.5 * level * modal([1150 * pitch * j, 2700 * j, 4900 * j], [0.020, 0.012, 0.008], [1, 0.6, 0.35], 0.05, noise(0.0007))


def glass(freq, level=1.0, seconds=1.4):
    """A struck glass: a soft sine with stretched partials, no sharp edge."""
    return level * modal([freq, freq * 2.32, freq * 4.15], [seconds, seconds * 0.45, seconds * 0.2], [1, 0.22, 0.08], seconds, lp(noise(0.002), 5000))


def clear_tone(level=1.0):
    """The warm 'proved clear' tone: the signature's D and A on a glass-and-felt body."""
    return 0.9 * mixd(glass(587.33, level, 1.6), 0.8 * glass(880.0, level, 1.8), 0.5 * glass(1318.5, level, 2.0))


def sweep(freq0, freq1, seconds, level=1.0, rev=False):
    """Filtered noise gliding between two cutoffs; rev=True swells in and stops dead (a reversed tail)."""
    n = secs(seconds)
    t = np.arange(n) / SR
    cut = freq0 * (freq1 / freq0) ** (t / seconds)
    x = svf_lp(noise(seconds), cut, 3.0)
    shape = (t / seconds) ** 2.4 if rev else np.sin(np.pi * t / seconds) ** 2
    return level * 0.25 * x * shape


def hum(seconds, level=1.0):
    """Mains-transformer tension: 100 Hz and its harmonics swelling, plus a little arcing."""
    n = secs(seconds)
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * t + RNG.uniform(0, 6)) for f, a in ((100, 1), (200, 0.6), (300, 0.35), (500, 0.18)))
    arc = hp(noise(seconds), 3000) * (RNG.random(n) > 0.9992) * 6
    return level * 0.1 * (x + 0.4 * lp(arc, 9000)) * np.sin(np.pi * t / seconds / 2 + 0.0) ** 2


def keystroke(level=1.0):
    j = RNG.uniform(0.9, 1.1)
    return 0.3 * level * modal([1700 * j, 3300 * j], [0.012, 0.008], [1, 0.5], 0.03, noise(0.0005))


def mixd(*sigs):
    """Sum sounds of different lengths (mono or stereo) into one that is as long as the longest."""
    n = max(len(s) for s in sigs)
    out = np.zeros((n,) + sigs[0].shape[1:])
    for s in sigs:
        out[: len(s)] += s
    return out


def pan_sweep(sig, p0, p1):
    """Move a mono sound from p0 to p1 across its length (equal power)."""
    p = np.linspace(p0, p1, len(sig))
    a = (p + 1) * np.pi / 4
    return np.stack([sig * np.cos(a), sig * np.sin(a)], 1)


# ---- the cue sheet -------------------------------------------------------------------------------------------------
def build():
    global BUS
    BUS = np.zeros((secs(S["end"] + 1), 2))
    ev = lambda name: [(t, v) for t, n, v in EV if n == name]
    first = lambda name, after=0: next(((t, v) for t, v in ev(name) if t > after), (None, None))

    # cold open: three records, the join, the money (frame numbers from Reveal in src/scenes.tsx)
    for i in range(3):
        cue(f"card {i + 1} lands", fr(10 + 30 * i + 6), card(0.9), pan=-0.5 + 0.5 * i)
    cue("lines converge", fr(112), hum(fr(40) + 0.35, 0.8), pan=0.0)
    for i in range(3):
        cue(f"same person {i + 1}", fr(132) + 0.028 * i, relay(0.5, 0.5, chatter=False), pan=-0.55 + 0.55 * i)
    cue("one person (the dot)", fr(142), thud(0.8, 58, 0.42))
    prev = 0
    for f in range(186, 227):  # the counter turns once per painted frame; louder while it is moving fast
        v = round(29375 * EASE_OUT(min(1, (f - 186) / 40)))
        step = v - prev
        prev = v
        if step > 0:
            cue("counter", fr(f), counter(0.25 + 0.75 * step / 2500, 1.0 - 0.18 * (f - 186) / 40), pan=0.12 * np.sin(f))
    cue("counter lands", fr(227), mixd(relay(0.7, 0.9), 0.9 * thud(0.9, 52, 0.7)))
    cue("stat card", S["stat"] + fr(8), paper_tick(0.8))

    # title: a reversed swell into the hit, the rule wiping under the word
    t = S["title"]
    cue("title swell", t - 0.62, sweep(300, 9000, 0.62, 1.0, rev=True))
    cue("title hit", t + fr(1), relay(0.9, 1.0, chatter=False) * 0.7)
    cue("title rule", t + fr(16), sweep(2500, 700, 0.35, 0.55), pan=0.2)

    # the request: the route draws, the lock snaps
    t_lock, _ = first("lock")
    cue("route draws", t_lock - 0.26, sweep(900, 5500, 0.26, 0.5), pan=-0.3)
    cue("LOCK", t_lock, mixd(relay(1.0, 1.0), 0.5 * thud(0.9, 46, 0.5)))

    # the trace: click, then one glass pulse per step, stepping down the D minor chord, left to right
    t_click = next(t for t, n, v in EV if n == "click" and t > 25.0)
    cue("trace button", t_click, click(1.0))
    steps = ev("step")
    t_first = steps[0][0] - 0.35 if steps[0][1] != "1" else steps[0][0]
    stage = [(t_first + 0.35 * i, i + 1) for i in range(7)]
    notes = [880.0, 698.5, 587.3, 440.0, 349.2, 293.7, 220.0]  # A5 F5 D5 A4 F4 D4 A3
    for (t, n), f in zip(stage, notes):
        cue(f"trace step {n}", t, glass(f, 0.55 if n < 7 else 0.8, 1.2), pan=-0.7 + 1.4 * (n - 1) / 6)
        cue(f"trace tick {n}", t, click(0.35, 0.6), pan=-0.7 + 1.4 * (n - 1) / 6)

    # the $5,000 line: grab it, a detent tick per $10, a ping when each payment ends up above the line
    limits = [(t, int(float(v))) for t, n, v in EV if n == "limit"]
    t_grab = next(t for t, n, v in EV if n == "click" and 31.5 < t < 33.5)
    cue("line grab", t_grab, click(0.8))
    amounts = [4990, 4960, 4920, 4875, 4850, 4780]
    pings = dict(zip(amounts, [1397.0, 1568.0, 1760.0, 1976.0, 2093.0, 2349.0]))  # F6 G6 A6 B6 C7 D7: rising, the D minor scale
    seen, last = set(), 5000
    moved = [(t, v) for t, v in limits if v != 5000]
    for t, v in moved:
        if v != last:
            cue("detent", t, click(0.5 + 0.2 * ((v // 10) % 5 == 0), 0.9), pan=0.25 * np.sin(v / 7))
            last = v
        for a, f in pings.items():
            if v < a and a not in seen:
                seen.add(a)
                cue(f"payment ping {a}", t + 0.004, glass(f, 0.5, 0.9), pan=-0.4 + 0.8 * len(seen) / 6)
    t_end = moved[-1][0]
    cue("line seats", t_end + 0.05, thud(0.5, 80, 0.2))

    # rewrite history: click, a reversed swell, then the six amber markers settle like a relay bank resetting
    t_amber, _ = first("amber")
    t_rw = next(t for t, n, v in EV if n == "click" and 37.0 < t < t_amber)
    cue("rewrite button", t_rw, click(0.9))
    cue("rewrite sweep", t_rw + 0.08, sweep(250, 7000, t_amber - t_rw - 0.08, 0.9, rev=True))
    for i in range(6):
        cue(f"marker {i + 1}", t_amber - 0.01 + 0.075 * i, relay(0.45, 0.4, chatter=False), pan=-0.6 + 0.24 * i)
    cue("history rewritten", t_amber - 0.02, thud(0.6, 55, 0.6))

    # a CUT switch thrown, and PROVED CLEAR: the tone travels from the switch to the lock
    t_cut = next(t for t, n, v in EV if n == "click" and 44.0 < t < 45.5)
    x_cut = float(next(v for t, n, v in EV if t == t_cut and n == "click").split(",")[0])
    t_clear = next(t for t, n, v in EV if n == "verdict" and v.startswith("REHEARSAL") and t > t_cut)
    cue("CUT switch", t_cut, toggle(1.0), pan=pan_of(x_cut))
    cue("PROVED CLEAR", t_clear, pan_sweep(clear_tone(0.7), pan_of(x_cut), 0.55))

    # Solve: click, a relay bank settling while Relate tries every set, then the same clear tone
    t_solve_click = next(t for t, n, v in EV if n == "click" and 48.0 < t < 49.5 and t < first("solve")[0])
    t_solve, _ = first("solve")
    cue("solve button", t_solve_click, click(0.9), pan=0.5)
    gap, t = 0.018, t_solve_click + 0.06
    while t < t_solve - 0.02:
        cue("solve tick", t, click(0.3 + 0.5 * RNG.random(), 1.0), pan=RNG.uniform(-0.6, 0.6))
        gap *= 1.09
        t += gap
    cue("SOLVED", t_solve + 0.035,  # the page logs it a frame before it paints
         pan_sweep(mixd(clear_tone(0.75), 0.5 * relay(0.5, 0.6, chatter=False)), -0.3, 0.3))

    # the agent firewall: refused, blocked (team grant), blocked (admin role), allowed
    t_agent = next(t for t, n, v in EV if n == "click" and 51.5 < t < 52.4)
    cue("run the agent", t_agent, click(0.9), pan=0.4)
    stamps = ev("stamp")
    t_ref, t_blk, t_blk2, t_all = stamps[0][0], stamps[1][0], stamps[2][0], stamps[-1][0]
    cue("REFUSED", t_ref, thud(0.9, 70, 0.2))
    cue("REFUSED 2", t_ref + 0.085, thud(0.7, 62, 0.22))
    cue("BLOCKED", t_blk, mixd(0.9 * relay(0.9, 1.0), 0.5 * thud(0.8, 50, 0.4)))
    cue("BLOCKED 2", t_blk2, mixd(0.8 * relay(0.85, 0.9), 0.45 * thud(0.75, 46, 0.4)), pan=-0.15)
    cue("ALLOWED", t_all, pan_sweep(0.8 * mixd(glass(587.3, 0.7, 1.4), 0.7 * glass(880.0, 0.7, 1.6)), -0.2, 0.2))

    # decide: the clicks, the typing, the stamp (the cut plays this stretch at 1.4x)
    clicks = [(t, v) for t, n, v in EV if n == "click" and 61.0 < t < 66.5]
    for t, v in clicks:
        cue("decide click", t, click(0.7), pan=pan_of(float(v.split(",")[0])))
    type_from, type_to = next(t for t, _ in clicks if t > 62.5), clicks[-2][0] if len(clicks) > 2 else clicks[-1][0]
    t = type_from + 0.12
    while t < type_to - 0.05:
        cue("key", t, keystroke(0.8 + 0.4 * RNG.random()), pan=RNG.uniform(-0.15, 0.15))
        t += 0.0157 * 2 * RNG.uniform(0.8, 1.3)
    t_signed, _ = first("signed")
    cue("SIGNED", t_signed, stamp(1.0))

    # the Cypher terminal: a low data pulse and a trickle of rows
    t_q = [t for t, n, v in EV if n == "query"][-1]
    cue("run query", t_q, thud(0.45, 48, 0.3))
    for i in range(7):
        cue("row", t_q + 0.03 + 0.024 * i, counter(0.22 - 0.02 * i, 1.4), pan=-0.3 + 0.1 * i)

    # AWS world: a lighter lock
    t_aws, _ = ev("lock")[-1]
    cue("AWS LOCK", t_aws, mixd(relay(0.7, 0.7), 0.3 * thud(0.7, 52, 0.4)))

    # the Claude run card (src/scenes.tsx Agent): typing, each tool line, the refusal
    a0 = S["proof"]
    for i in range(0, 40, 2):
        cue("claude key", a0 + fr(10 + i), keystroke(0.7), pan=RNG.uniform(-0.1, 0.1))
    for i in range(8):
        cue("tool line", a0 + fr(60 + 16 * i), click(0.28, 0.5), pan=-0.3 + 0.08 * i)
    cue("claude REFUSED", a0 + fr(186), thud(0.85, 68, 0.22))
    cue("claude REFUSED 2", a0 + fr(186) + 0.085, thud(0.65, 60, 0.22))

    # the scoreboard rows, cell by cell (src/scenes.tsx Scoreboard: row i at 18 + 16 i)
    s0 = S["score"]
    for i in range(3):
        cue(f"score row {i + 1}", s0 + fr(14 + 16 * i), paper_tick(1.0), pan=-0.2)
        for j, d in enumerate((4, 6, 8, 12)):
            cue("score cell", s0 + fr(18 + 16 * i + d), counter(0.18, 1.2 + 0.05 * j), pan=0.1 * j)
    cue("score line", s0 + fr(90), glass(880.0, 0.35, 1.2))

    # a little room around everything (not the sub hits), then out
    return BUS


if __name__ == "__main__":
    bus = build()
    bus = reverb(bus, rt60=1.1, damping=6500, predelay=0.012, size=0.8, mix=0.16)[: len(bus)]
    bus = hp(bus, 30)
    bus *= 10 ** (-3 / 20) / np.abs(bus).max()
    out = HERE / "public" / "audio"
    out.mkdir(parents=True, exist_ok=True)
    write(out / "sfx.wav", bus[: secs(S["end"])])
    (out / "sfx_cues.json").write_text(json.dumps(sorted(CUES, key=lambda c: c["t"]), indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"{out / 'sfx.wav'}: {S['end']:.1f} s, {len(CUES)} cues")
