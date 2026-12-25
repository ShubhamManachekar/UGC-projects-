"""Find the beat in the music and move cuts onto it (reel 21; rule Q6).

librosa (ISC licence, free; `pip install -e '.[beats]'`) gives the best grid: beat_track for the
pulse and onset_detect for the hits. Without it the built-in tracker in editor/beats.py is used.
"""
from __future__ import annotations

from bisect import bisect_left
from pathlib import Path


def librosa_ready() -> bool:
    try:
        import librosa  # noqa: F401
    except ImportError:
        return False
    return True


def detect(path: str | Path, *, bpm: float | None = None) -> tuple[float, list[float], str]:
    """(bpm, beat times in seconds, which tracker found them)."""
    if librosa_ready():
        import librosa

        y, sr = librosa.load(str(path), sr=22050, mono=True)
        tempo, frames = librosa.beat.beat_track(y=y, sr=sr, bpm=bpm, units="frames")
        times = librosa.frames_to_time(frames, sr=sr).tolist()
        t = float(tempo[0] if hasattr(tempo, "__len__") else tempo)
        return round(t, 2), [round(x, 3) for x in times], "librosa"
    from ..editor.beats import detect_beats

    t, times = detect_beats(path, bpm=bpm)
    return t, [round(x, 3) for x in times], "built-in"


def snap(cuts: list[float], beats: list[float], *, tolerance: float = 0.35,
         min_gap: float = 0.6, end: float | None = None) -> list[float]:
    """Move each cut to the nearest beat within `tolerance`, keeping cuts in order and apart.
    With `end` (the video's length) every cut stays inside it, and the gap shrinks when short
    shots need it, so snapping never makes a plan impossible."""
    if not beats:
        return list(cuts)
    if end is not None:
        min_gap = min(min_gap, end / (len(cuts) + 1))
    out: list[float] = []
    for k, c in enumerate(cuts):
        prev = out[-1] if out else 0.0
        latest = None if end is None else end - min_gap * (len(cuts) - k)
        i = bisect_left(beats, c)
        near = sorted((b for b in beats[max(0, i - 2): i + 2] if abs(b - c) <= tolerance),
                      key=lambda b: abs(b - c))

        def ok(b: float, prev: float = prev, latest: float | None = latest) -> bool:
            return b - prev >= min_gap - 1e-9 and (latest is None or b <= latest + 1e-9)

        cand = next((b for b in near if ok(b)), None)
        if cand is None:
            nxt = [b for b in beats if ok(b)]
            cand = c if ok(c) else (nxt[0] if nxt else prev + min_gap)
        if latest is not None:
            cand = min(cand, latest)
        out.append(round(cand, 3))
    return out


def on_beat_share(cuts: list[float], beats: list[float], tol: float = 0.05) -> float:
    if not cuts or not beats:
        return 0.0
    hit = sum(1 for c in cuts if min(abs(c - b) for b in beats) <= tol)
    return hit / len(cuts)
