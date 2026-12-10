"""Clean a raw voice take: learn the room noise from the pauses between lines and subtract it (a smoothed spectral gate).

    python clean_voice.py IN.wav OUT.wav        (needs numpy and scipy; 48 kHz mono)
The noise in the take is steady (a hum around 300-600 Hz), so one profile per take, measured where nobody speaks, fits it.
"""
import subprocess
import sys

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.signal import istft, stft

SR, N, HOP = 48000, 2048, 512


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)


def quiet_frames(power):
    """Frames with no speech: the quietest 20% by total level, which in a read with pauses are the pauses."""
    level = 10 * np.log10(power.sum(0) + 1e-12)
    return level <= np.percentile(level, 20)


def clean(x, over=2.0, floor=0.08):
    _, _, Z = stft(x, SR, nperseg=N, noverlap=N - HOP)
    P = np.abs(Z) ** 2
    noise = np.median(P[:, quiet_frames(P)], axis=1, keepdims=True)
    gain = np.clip(1 - over * noise / np.maximum(P, 1e-12), floor, 1.0)
    gain = uniform_filter(gain, size=(5, 5))  # smooth across 5 bins and 5 frames so the gate does not chirp ("musical noise")
    _, y = istft(Z * gain, SR, nperseg=N, noverlap=N - HOP)
    return y[: len(x)]


if __name__ == "__main__":
    src, dst = sys.argv[1:3]
    y = clean(load(src)).astype(np.float32)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s24le", dst], input=y.tobytes(), check=True)
