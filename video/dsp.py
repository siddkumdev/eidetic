"""Small DSP kit for score.py, sfx.py and mix.py: everything is synthesised here, so there is no licence to clear.

Arrays are float64; mono is shape (n,), stereo is (n, 2); 48 kHz like the video's audio.
"""
import subprocess

import numpy as np
from numba import njit
from scipy.signal import butter, resample_poly, sosfilt

SR = 48000
RNG = np.random.default_rng(20261211)


def secs(n):
    return int(round(n * SR))


def silence(seconds, ch=2):
    return np.zeros((secs(seconds), ch)) if ch == 2 else np.zeros(secs(seconds))


def place(bus, at, sig, pan=0.0, gain=1.0):
    """Add a mono (equal-power panned, -1 left .. 1 right) or stereo sound into a stereo bus at `at` seconds."""
    i = secs(at)
    if i >= len(bus):
        return
    if sig.ndim == 1:
        a = (pan + 1) * np.pi / 4
        sig = np.stack([sig * np.cos(a), sig * np.sin(a)], axis=1)
    n = min(len(sig), len(bus) - i)
    if i < 0:
        sig, n, i = sig[-i:], min(len(sig) + i, len(bus)), 0
    bus[i:i + n] += gain * sig[:n]


def env(n, attack, release, curve=4.0):
    """Linear-in, exponential-out envelope over n samples."""
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-curve * np.maximum(t - attack, 0) / max(release, 1e-4))


def sos(kind, f, order=2):
    return butter(order, f, btype=kind, fs=SR, output="sos")


def lp(x, f, order=2):
    return sosfilt(sos("lowpass", f, order), x, axis=0)


def hp(x, f, order=2):
    return sosfilt(sos("highpass", f, order), x, axis=0)


def bp(x, lo, hi, order=2):
    return sosfilt(sos("bandpass", [lo, hi], order), x, axis=0)


def noise(seconds):
    return RNG.standard_normal(secs(seconds))


def modal(freqs, decays, amps, seconds, strike=None):
    """A struck object: a sum of exponentially decaying partials (decay = seconds to -60 dB), optionally driven by a
    short strike signal instead of an ideal impulse (felt, wood or metal hitting it)."""
    n = secs(seconds)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f, d, a in zip(freqs, decays, amps):
        if f < SR / 2 - 200:
            out += a * np.sin(2 * np.pi * f * t + RNG.uniform(0, 0.4)) * np.exp(-6.91 * t / d)
    if strike is not None:
        out = np.convolve(out, strike / (np.abs(strike).sum() + 1e-9))[:n]
    return out


@njit(cache=True)
def svf_lp(x, cutoff, q):
    """State-variable low-pass with a cutoff that moves per sample (Chamberlin, oversampled 2x for stability)."""
    y = np.zeros_like(x)
    low = 0.0
    band = 0.0
    damp = 1.0 / q
    for i in range(len(x)):
        f = 2.0 * np.sin(np.pi * min(cutoff[i], 18000.0) / (2.0 * 48000.0))
        for _ in range(2):
            low += f * band
            high = x[i] - low - damp * band
            band += f * high
        y[i] = low
    return y


@njit(cache=True)
def _fdn(x, delays, g, damp_a, out_l, out_r):
    n = len(x)
    m = len(delays)
    size = np.max(delays) + 1
    buf = np.zeros((m, size))
    idx = np.zeros(m, np.int64)
    lpst = np.zeros(m)
    y = np.zeros((n, 2))
    h = 1.0 / np.sqrt(m)
    for i in range(n):
        outs = np.zeros(m)
        for k in range(m):
            j = (idx[k] - delays[k]) % size
            v = buf[k, j]
            lpst[k] = (1 - damp_a) * v + damp_a * lpst[k]  # one-pole damping in the loop: highs die first, like air
            outs[k] = lpst[k] * g[k]
        # Hadamard-like feedback mix (8x8 butterfly), energy-preserving
        a = outs.copy()
        step = 1
        while step < m:
            for s in range(0, m, step * 2):
                for t in range(s, s + step):
                    u = a[t]
                    v = a[t + step]
                    a[t] = u + v
                    a[t + step] = u - v
            step *= 2
        for k in range(m):
            buf[k, idx[k] % size] = x[i] * (1.0 if k % 2 == 0 else -1.0) + a[k] * h
            idx[k] += 1
        l = 0.0
        r = 0.0
        for k in range(m):
            l += outs[k] * out_l[k]
            r += outs[k] * out_r[k]
        y[i, 0] = l
        y[i, 1] = r
    return y


def reverb(x, rt60=2.2, damping=6000.0, predelay=0.018, size=1.0, mix=0.25, early=True):
    """Stereo reverb: a few early reflections, then an 8-line feedback delay network with in-loop damping.
    Returns the dry signal plus `mix` of the wet one."""
    stereo = x if x.ndim == 2 else np.stack([x, x], 1)
    mono = stereo.mean(1)
    base = np.array([1031, 1327, 1523, 1801, 2053, 2311, 2557, 2803]) * size
    delays = base.astype(np.int64)
    g = 10 ** (-3 * delays / (rt60 * SR))
    damp_a = float(np.exp(-2 * np.pi * damping / SR))
    out_l = np.array([1, -1, 1, 1, -1, 1, -1, -1]) / 4.0
    out_r = np.array([1, 1, -1, 1, 1, -1, -1, 1]) / 4.0
    pre = np.concatenate([np.zeros(secs(predelay)), mono])[: len(mono)]
    wet = _fdn(pre, delays, g, damp_a, out_l, out_r)
    if early:
        for d, gl, gr in ((0.007, 0.32, 0.2), (0.011, 0.18, 0.3), (0.017, 0.22, 0.15), (0.023, 0.12, 0.2), (0.031, 0.1, 0.12)):
            k = secs(d * size)
            wet[k:, 0] += gl * lp(mono, 5000)[:-k]
            wet[k:, 1] += gr * lp(mono, 5000)[:-k]
    wet = hp(wet, 120)  # keep the low end of the mix dry and tight
    return stereo + mix * wet


def saturate(x, drive=1.5):
    """Gentle tape-like saturation, level-matched at low levels."""
    return np.tanh(drive * x) / drive


def true_peak_limit(x, ceiling_db=-1.2, lookahead=0.004, release=0.12):
    """Look-ahead limiter on a 4x oversampled copy, so the true (inter-sample) peak stays under the ceiling."""
    up = resample_poly(x, 4, 1, axis=0)
    ceiling = 10 ** (ceiling_db / 20)
    peak = np.abs(up).max(1)
    need = np.minimum(1.0, ceiling / np.maximum(peak, 1e-9))
    la = int(lookahead * SR * 4)
    from scipy.ndimage import minimum_filter1d
    gmin = minimum_filter1d(need, size=2 * la + 1, origin=0)
    gmin = np.concatenate([gmin[la:], np.ones(la)])  # look ahead: start reducing before the peak arrives
    a = np.exp(-1 / (release * SR * 4))
    g = _release(gmin, a)
    return resample_poly(up * g[:, None], 1, 4, axis=0)[: len(x)]


@njit(cache=True)
def _release(target, a):
    g = np.ones_like(target)
    cur = 1.0
    for i in range(len(target)):
        cur = target[i] if target[i] < cur else target[i] + (cur - target[i]) * a
        g[i] = cur
    return g


def write(path, x, bits=24):
    """Write a 48 kHz WAV (mono or stereo) through ffmpeg."""
    x = np.asarray(x, np.float32)
    ch = 1 if x.ndim == 1 else x.shape[1]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-i", "-",
                    "-c:a", f"pcm_s{bits}le", str(path)], input=x.tobytes(), check=True)


def read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)


def loudness(x):
    """Integrated loudness (LUFS) and true peak (dBTP), measured by ffmpeg's EBU R128 meter."""
    x = np.asarray(x, np.float32)
    ch = 1 if x.ndim == 1 else x.shape[1]
    err = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", str(ch), "-i", "-",
                          "-af", "ebur128=peak=true", "-f", "null", "-"], input=x.tobytes(), capture_output=True).stderr.decode()
    s = err[err.rindex("Summary:"):]
    return float(s.split("I:")[1].split()[0]), float(s.split("Peak:")[1].split()[0]), float(s.split("LRA:")[1].split()[0])
