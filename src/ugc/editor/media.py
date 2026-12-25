"""Thin, testable wrappers around ffprobe/ffmpeg analysis filters. Free and local."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


def need(binary: str) -> str:
    exe = shutil.which(binary)
    if not exe:
        raise RuntimeError(f"{binary} not found on PATH. Install ffmpeg (it includes {binary}).")
    return exe


def run_ffmpeg(args: list[str], *, cwd: str | Path | None = None,
               tail_lines: int = 12) -> subprocess.CompletedProcess:
    """Run ffmpeg (in `cwd` if given); raise with the tail of stderr on failure."""
    proc = subprocess.run([need("ffmpeg"), "-hide_banner", "-y", *args],
                          cwd=cwd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-tail_lines:])
        raise RuntimeError(f"ffmpeg failed:\n{tail}")
    return proc


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool


def probe(path: str | Path) -> MediaInfo:
    out = subprocess.run(
        [need("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    return MediaInfo(
        duration=duration,
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        fps=_rate(video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"),
        has_audio=audio,
    )


def _rate(text: str) -> float:
    num, _, den = text.partition("/")
    try:
        return round(float(num) / float(den or 1), 3) if float(den or 1) else 0.0
    except ValueError:
        return 0.0


# ── Scene cuts ────────────────────────────────────────────────────────────────

_SCDET = re.compile(r"lavfi\.scd\.time:\s*([0-9.]+)")


def parse_scene_times(stderr: str) -> list[float]:
    return sorted({round(float(m), 3) for m in _SCDET.findall(stderr)})


def scene_cuts(path: str | Path, threshold: float = 10.0) -> list[float]:
    """Times (s) where the picture cuts, via ffmpeg's scdet filter."""
    proc = run_ffmpeg(["-i", str(path), "-vf", f"scdet=threshold={threshold}", "-an", "-f", "null", "-"])
    return parse_scene_times(proc.stderr)


# ── Silence ───────────────────────────────────────────────────────────────────

_SIL_START = re.compile(r"silence_start:\s*(-?[0-9.]+)")
_SIL_END = re.compile(r"silence_end:\s*([0-9.]+)")


def parse_silences(stderr: str, duration: float) -> list[tuple[float, float]]:
    """Pair silencedetect's start/end lines. A trailing start without an end runs to the end."""
    spans: list[tuple[float, float]] = []
    start: float | None = None
    for line in stderr.splitlines():
        if (m := _SIL_START.search(line)):
            start = max(0.0, float(m.group(1)))
        elif (m := _SIL_END.search(line)) and start is not None:
            spans.append((round(start, 3), round(float(m.group(1)), 3)))
            start = None
    if start is not None:
        spans.append((round(start, 3), round(duration, 3)))
    return spans


def silences(path: str | Path, noise_db: float = -35.0, min_sec: float = 0.45) -> list[tuple[float, float]]:
    info = probe(path)
    if not info.has_audio:
        return []
    proc = run_ffmpeg(["-i", str(path), "-af", f"silencedetect=noise={noise_db}dB:d={min_sec}",
                       "-vn", "-f", "null", "-"])
    return parse_silences(proc.stderr, info.duration)


def keep_ranges(
    duration: float, silent: list[tuple[float, float]], pad: float = 0.12, min_keep: float = 0.25
) -> list[tuple[float, float]]:
    """Invert silent spans into spans to keep, with a little padding so words aren't clipped."""
    keep: list[tuple[float, float]] = []
    cursor = 0.0
    for s, e in sorted(silent):
        a, b = cursor, min(duration, s + pad)
        if b - a >= min_keep:
            keep.append((round(a, 3), round(b, 3)))
        cursor = max(cursor, e - pad)
    if duration - cursor >= min_keep:
        keep.append((round(cursor, 3), round(duration, 3)))
    return keep


# ── Loudness ──────────────────────────────────────────────────────────────────

_LUFS = re.compile(r"I:\s*(-?[0-9.]+)\s*LUFS")


def parse_lufs(stderr: str) -> float | None:
    found = _LUFS.findall(stderr)
    return float(found[-1]) if found else None


def integrated_loudness(path: str | Path) -> float | None:
    if not probe(path).has_audio:
        return None
    proc = run_ffmpeg(["-i", str(path), "-af", "ebur128", "-vn", "-f", "null", "-"])
    return parse_lufs(proc.stderr)


def match_loudness(path: str | Path, target: float = -14.0, *, tolerance: float = 0.5,
                   peak_linear: float = 0.84) -> float | None:
    """Second loudness pass: if the file is off target, re-gain the audio (video copied) with a
    peak limiter at about -1.5 dBFS. Returns the loudness after the pass."""
    path = Path(path)
    lufs = integrated_loudness(path)
    if lufs is None or abs(lufs - target) <= tolerance:
        return lufs
    tmp = path.with_name(path.stem + "_lufs" + path.suffix)
    run_ffmpeg(["-y", "-i", str(path), "-c:v", "copy", "-af",
                f"volume={target - lufs:.2f}dB,alimiter=limit={peak_linear}:level=false",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)])
    tmp.replace(path)
    return integrated_loudness(path)
