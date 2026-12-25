"""Measured checks on a rendered video: frames (black, frozen, size) and audio (loudness, peaks,
clipping, dead air). Free and local; the vision inspectors look at what these can't measure."""
from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from ..editor import media

_BLACK = re.compile(r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)")
_FREEZE_S = re.compile(r"freeze_start:\s*([0-9.]+)")
_FREEZE_E = re.compile(r"freeze_end:\s*([0-9.]+)")
_MAXVOL = re.compile(r"max_volume:\s*(-?[0-9.]+) dB")
_TPEAK = re.compile(r"True peak:\s*\n\s*Peak:\s*(-?[0-9.]+|-inf) dBFS")


def parse_black(stderr: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in _BLACK.findall(stderr)]


def parse_freezes(stderr: str, duration: float) -> list[tuple[float, float]]:
    starts = [float(x) for x in _FREEZE_S.findall(stderr)]
    ends = [float(x) for x in _FREEZE_E.findall(stderr)]
    ends += [duration] * (len(starts) - len(ends))
    return list(zip(starts, ends, strict=False))


def parse_max_volume(stderr: str) -> float | None:
    m = _MAXVOL.findall(stderr)
    return float(m[-1]) if m else None


def parse_true_peak(stderr: str) -> float | None:
    m = _TPEAK.findall(stderr)
    if not m:
        return None
    return float("-inf") if m[-1] == "-inf" else float(m[-1])


class Finding(BaseModel):
    severity: str          # high | medium | low
    message: str


class FrameChecks(BaseModel):
    width: int
    height: int
    fps: float
    duration: float
    black: list[tuple[float, float]] = Field(default_factory=list)
    frozen: list[tuple[float, float]] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)


class AudioChecks(BaseModel):
    has_audio: bool
    lufs: float | None = None
    true_peak_db: float | None = None
    max_volume_db: float | None = None
    silence_ratio: float = 0.0
    findings: list[Finding] = Field(default_factory=list)


def check_frames(video: str | Path, *, width: int = 1080, height: int = 1920,
                 freeze_sec: float = 2.5) -> FrameChecks:
    info = media.probe(video)
    out = FrameChecks(width=info.width, height=info.height, fps=info.fps, duration=info.duration)
    if (info.width, info.height) != (width, height):
        out.findings.append(Finding(severity="high",
                                    message=f"Frame is {info.width}x{info.height}, not {width}x{height}."))
    err = media.run_ffmpeg(["-i", str(video), "-vf",
                            f"blackdetect=d=0.2:pix_th=0.08,freezedetect=n=0.002:d={freeze_sec}",
                            "-an", "-f", "null", "-"]).stderr
    out.black = parse_black(err)
    out.frozen = parse_freezes(err, info.duration)
    for a, b in out.black:
        out.findings.append(Finding(severity="high" if a < 1 else "medium",
                                    message=f"Black frames {a:.1f}-{b:.1f}s."))
    for a, b in out.frozen:
        out.findings.append(Finding(severity="medium",
                                    message=f"Picture frozen {a:.1f}-{b:.1f}s; add movement or a cut."))
    return out


def check_audio(video: str | Path, *, target_lufs: float = -14.0) -> AudioChecks:
    info = media.probe(video)
    out = AudioChecks(has_audio=info.has_audio)
    if not info.has_audio:
        out.findings.append(Finding(severity="high", message="The video has no sound."))
        return out
    err = media.run_ffmpeg(["-i", str(video), "-af", "ebur128=peak=true,volumedetect",
                            "-vn", "-f", "null", "-"]).stderr
    out.lufs = media.parse_lufs(err)
    out.true_peak_db = parse_true_peak(err)
    out.max_volume_db = parse_max_volume(err)
    sil = media.silences(video, noise_db=-45, min_sec=0.8)
    out.silence_ratio = round(sum(e - s for s, e in sil) / info.duration, 3) if info.duration else 0
    if out.lufs is not None and abs(out.lufs - target_lufs) > 2:
        out.findings.append(Finding(severity="medium",
                                    message=f"Loudness {out.lufs:.1f} LUFS; aim for {target_lufs:.0f}."))
    if out.true_peak_db is not None and out.true_peak_db > -1.0:
        out.findings.append(Finding(severity="medium",
                                    message=f"True peak {out.true_peak_db:.1f} dBFS; keep it under -1."))
    if out.max_volume_db is not None and out.max_volume_db >= -0.1:
        out.findings.append(Finding(severity="high", message="Audio is clipping."))
    if sil and sil[0][0] < 0.3 and sil[0][1] > 0.8:
        out.findings.append(Finding(severity="high",
                                    message=f"Silent for the first {sil[0][1]:.1f}s; the hook needs sound."))
    if out.silence_ratio > 0.15:
        out.findings.append(Finding(severity="medium",
                                    message=f"{out.silence_ratio:.0%} dead air; cut tighter."))
    return out


def grab_frames(video: str | Path, times: list[float], out_dir: Path, width: int = 360) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, t in enumerate(times):
        p = out_dir / f"frame_{i + 1:02d}.jpg"
        media.run_ffmpeg(["-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={width}:-2", "-q:v", "3", str(p)])
        paths.append(p)
    return paths


def contact_sheet(frames: list[Path], out: Path, cols: int = 5) -> Path:
    """Tile frames into one image for the visuals inspector."""
    if len(frames) == 1:
        media.run_ffmpeg(["-i", str(frames[0]), "-frames:v", "1", str(out)])
        return out
    args: list[str] = []
    for f in frames:
        args += ["-i", str(f)]
    layout = "|".join(_xy(i, cols) for i in range(len(frames)))
    args += ["-filter_complex", f"xstack=inputs={len(frames)}:layout={layout}:fill=black",
             "-frames:v", "1", str(out)]
    media.run_ffmpeg(args)
    return out


def _xy(i: int, cols: int) -> str:
    col, row = i % cols, i // cols
    x = "+".join(["w0"] * col) if col else "0"
    y = "+".join(["h0"] * row) if row else "0"
    return f"{x}_{y}"
