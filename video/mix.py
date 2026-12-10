"""Mix the stems into the mastered soundtrack: public/audio/final_mix.wav  (-14 LUFS integrated, true peak <= -1 dBTP).

    python mix.py        (needs numpy, scipy, numba, pedalboard; run score.py and sfx.py first)

Stems: score.wav (the music) and sfx.wav (the signal-box effects). With no voice-over there is nothing to duck the score
under; if a voice is added later, give it its own stem here and duck the score's 900 Hz-3.5 kHz under it.
Master chain: rumble filter, a dip in the boxy low-mids (260 Hz) with a little presence (3.2 kHz) and air (9 kHz) so it holds up on
laptop speakers, a gentle 2:1 bus compressor to glue the two, a make-up gain to the target, a 4x-oversampled
look-ahead limiter so the true (inter-sample) peak holds. The gain is solved by measuring, not guessed.
"""
import numpy as np
from pedalboard import Compressor, HighpassFilter, HighShelfFilter, Pedalboard, PeakFilter

from dsp import SR, loudness, read, true_peak_limit, write
from timeline import HERE

TARGET_LUFS, CEILING_DB = -14.0, -1.6  # the encoded video adds ~0.2 dB to the peak, so this leaves it under -1.0
ENCODER_DELAY = 2048  # samples: the video's AAC encoder adds this much silence at the start (measured by verify_sync.py); start the mix that much earlier
A = HERE / "public" / "audio"

if __name__ == "__main__":
    score, sfx = read(A / "score.wav"), read(A / "sfx.wav")
    n = min(len(score), len(sfx))
    bus = score[:n] * 0.9 + sfx[:n] * 1.0
    bus = Pedalboard([HighpassFilter(30), PeakFilter(260, -3.0, 0.8), PeakFilter(3200, 2.0, 0.7), HighShelfFilter(9000, 2.5), Compressor(threshold_db=-24, ratio=2.0, attack_ms=40, release_ms=300)])(bus.T.astype(np.float32), SR).T.astype(np.float64)
    gain_db = 0.0
    for i in range(6):  # measure, correct, repeat: the limiter changes the loudness it is meant to preserve
        out = true_peak_limit(bus * 10 ** (gain_db / 20), CEILING_DB)
        out *= np.clip(np.arange(n) / (0.15 * SR), 0, 1)[:, None]  # a 150 ms fade-in so the first frame never clicks
        lufs, peak, lra = loudness(out)
        print(f"pass {i}: gain {gain_db:+.2f} dB -> {lufs:.2f} LUFS, true peak {peak:+.2f} dBTP, LRA {lra:.1f} LU")
        if abs(lufs - TARGET_LUFS) < 0.1:
            break
        gain_db += TARGET_LUFS - lufs
    out = np.concatenate([out[ENCODER_DELAY:], np.zeros((ENCODER_DELAY, 2))])
    write(A / "final_mix.wav", out)
    print(f"{A / 'final_mix.wav'}: {n / SR:.1f} s, {lufs:.1f} LUFS, {peak:+.1f} dBTP")
