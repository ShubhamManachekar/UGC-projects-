"""Beat tracking without extra dependencies: ffmpeg decodes, plain Python finds the pulse.

Good enough for steady pop, hip-hop and electronic tracks (what lyric reels use). Pass `bpm`
when you know it; the phase is still found from the audio.
"""
from __future__ import annotations

import itertools
import math
import subprocess
from array import array
from pathlib import Path

SR = 11025
HOP = 128                      # ~11.6 ms per frame
FPS = SR / HOP


def envelope(path: str | Path, *, start: float = 0.0, duration: float | None = None) -> list[float]:
    """RMS level per hop of the mono mix (linear, so the loud hits dominate the onsets)."""
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start}", "-i", str(path)]
    if duration:
        cmd += ["-t", f"{duration}"]
    cmd += ["-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    pcm = array("h")
    pcm.frombytes(subprocess.run(cmd, capture_output=True, check=True).stdout)
    out = []
    for i in range(0, len(pcm) - HOP + 1, HOP):
        e = sum(x * x for x in pcm[i : i + HOP]) / HOP
        out.append(math.sqrt(e))
    return out


def onset_strength(env: list[float]) -> list[float]:
    """Rises in energy (half-wave rectified first difference), mean-removed."""
    d = [0.0] + [max(0.0, b - a) for a, b in itertools.pairwise(env)]
    if not d:
        return d
    m = sum(d) / len(d)
    return [max(0.0, x - m) for x in d]


def estimate_bpm(onset: list[float], lo: float = 70, hi: float = 180) -> float:
    """Autocorrelation of the onset curve, with a gentle preference for 90-140 BPM."""
    n = len(onset)
    lags = range(int(FPS * 60 / hi), min(n - 1, int(FPS * 60 / lo) + 2))
    scores = {}
    for lag in lags:
        raw = sum(onset[i] * onset[i + lag] for i in range(n - lag)) / (n - lag)
        bpm = 60 * FPS / lag
        scores[lag] = raw * math.exp(-0.5 * (math.log2(bpm / 115)) ** 2 / 0.6 ** 2)
    if not scores:
        return 120.0
    lag = max(scores, key=scores.get)
    # Parabolic refinement between neighbouring lags for a fractional period.
    a, b, c = scores.get(lag - 1), scores[lag], scores.get(lag + 1)
    frac = 0.0
    if a is not None and c is not None and (a - 2 * b + c) != 0:
        frac = max(-0.5, min(0.5, 0.5 * (a - c) / (a - 2 * b + c)))
    return round(60 * FPS / (lag + frac), 2)


def beat_times(onset: list[float], bpm: float, duration: float) -> list[float]:
    """The beat grid at `bpm` whose phase lines up best with the onsets."""
    period = 60 * FPS / bpm
    best_phase, best = 0.0, -1.0
    steps = max(1, int(period))
    for k in range(steps):
        phase = k
        s, t = 0.0, phase
        while t < len(onset):
            i = round(t)
            s += max(onset[max(0, i - 1) : i + 2], default=0.0)
            t += period
        if s > best:
            best, best_phase = s, phase
    t0 = best_phase / FPS
    step = 60 / bpm
    out, t = [], t0
    while t < duration:
        out.append(round(t, 3))
        t += step
    return out


def detect_beats(path: str | Path, *, bpm: float | None = None, start: float = 0.0,
                 duration: float | None = None) -> tuple[float, list[float]]:
    """(bpm, beat times in seconds from `start`)."""
    env = envelope(path, start=start, duration=duration)
    onset = onset_strength(env)
    tempo = float(bpm) if bpm else estimate_bpm(onset)
    return tempo, beat_times(onset, tempo, len(env) / FPS)
