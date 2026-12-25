"""Break down a reference reel: shots, pacing, dead air, loudness, hook and keyframes.

"Start from a video you already love": point this at a downloaded reel you have the right to
study, and the measurements feed the script writer so the new video matches its rhythm.
Everything runs locally with ffmpeg; the transcript uses faster-whisper when installed.
"""
from __future__ import annotations

from itertools import pairwise
from pathlib import Path

from ..editor import media
from .models import ReelBreakdown, Shot

HOOK_WINDOW_SEC = 3.0


def shots_from_cuts(cuts: list[float], duration: float, min_len: float = 0.2) -> list[Shot]:
    edges = [0.0, *[c for c in cuts if min_len < c < duration - min_len], duration]
    return [Shot(start=round(a, 3), end=round(b, 3)) for a, b in pairwise(edges) if b - a > 0]


def pacing(shots: list[Shot], duration: float) -> tuple[float, float, float]:
    """(average shot length, cuts per minute, longest shot)."""
    if not shots or duration <= 0:
        return 0.0, 0.0, 0.0
    avg = round(duration / len(shots), 2)
    cpm = round((len(shots) - 1) / duration * 60, 1)
    return avg, cpm, round(max(s.length for s in shots), 2)


def analyze_reel(
    path: str | Path,
    *,
    out_dir: str | Path | None = None,
    transcribe: bool = False,
    scene_threshold: float = 10.0,
    keyframes: bool = True,
) -> ReelBreakdown:
    src = Path(path)
    info = media.probe(src)
    cuts = media.scene_cuts(src, scene_threshold)
    shots = shots_from_cuts(cuts, info.duration)
    avg, cpm, longest = pacing(shots, info.duration)
    silent = media.silences(src) if info.has_audio else []
    silence_ratio = round(sum(e - s for s, e in silent) / info.duration, 3) if info.duration else 0.0

    bd = ReelBreakdown(
        source=str(src), duration_sec=round(info.duration, 2), width=info.width,
        height=info.height, fps=info.fps, shots=shots, avg_shot_sec=avg, cuts_per_min=cpm,
        longest_shot_sec=longest, silence_ratio=silence_ratio,
        loudness_lufs=media.integrated_loudness(src),
    )

    out = Path(out_dir) if out_dir else src.with_suffix("").parent / f"{src.stem}_breakdown"
    out.mkdir(parents=True, exist_ok=True)
    if keyframes:
        for i, shot in enumerate(shots[:24]):
            t = shot.start + min(0.3, shot.length / 2)
            frame = out / f"shot_{i + 1:02d}.jpg"
            media.run_ffmpeg(["-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
                              "-vf", "scale=360:-2", str(frame)])
            bd.keyframes.append(str(frame))

    if transcribe and info.has_audio:
        from ..editor.captions import transcribe_words

        words = transcribe_words(src)
        bd.transcript = " ".join(w.text for w in words)
        bd.hook_text = " ".join(w.text for w in words if w.start < HOOK_WINDOW_SEC)
        spoken = sum(1 for _ in words)
        speech_sec = info.duration * (1 - silence_ratio)
        bd.words_per_min = round(spoken / speech_sec * 60, 1) if speech_sec > 0 else None

    (out / "breakdown.json").write_text(bd.model_dump_json(indent=2), encoding="utf-8")
    return bd
