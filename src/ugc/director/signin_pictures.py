"""Pictures made through a signed-in command-line tool on your own PC, with no API key.

Antigravity (`agy -p`) makes pictures on your Google sign-in. Google's Antigravity FAQ allows
running the unmodified CLI in headless mode, including calling it as a tool from another
program; it does not allow using its sign-in (OAuth tokens) inside other software, using it as a
raw model proxy, or sharing one plan between people, and access can be suspended for breaking
that. So this module only starts `agy` itself, for one picture at a time, and never reads its
credentials. A test on the PC (agy 1.6.4) made a 756x1344 picture in about 1 min 40 s using
about 1% of the five-hour limit; the picture is upscaled here to the video size.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from ..editor import media
from .crew import settings

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
DEFAULT_TIMEOUT = 300          # seconds; the PC test took about 100


class SigninPictureError(RuntimeError):
    pass


def antigravity_ready(which: Callable[[str], str | None] = shutil.which) -> str | None:
    """None when `agy` can make pictures here, else why not."""
    cfg = settings()
    if not cfg.get("enabled"):
        return "sign-in tools are off (crew_signin.enabled)"
    if not which(cfg.get("agy_bin", "agy")):
        return "Antigravity (agy) is not installed"
    return None


def fit_video(src: Path, out: Path, width: int, height: int) -> Path:
    """Upscale and centre-crop a picture to the video frame (Lanczos)."""
    vf = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={width}:{height},setsar=1")
    media.run_ffmpeg(["-i", str(src), "-vf", vf, "-frames:v", "1", str(out)])
    return out


def antigravity_picture(prompt: str, out: Path, *, width: int = 1080, height: int = 1920,
                        run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                        cfg: dict | None = None) -> Path:
    """Ask `agy` for one portrait picture, wait for it, and return it fitted to width x height."""
    cfg = cfg or settings()
    timeout = int(cfg.get("picture_timeout_sec", DEFAULT_TIMEOUT))
    ask = (f"Create one image and save it as a PNG file named picture.png in the current folder. "
           f"Portrait, 9:16. No text, no logos, no real people. {prompt.strip()}")
    with tempfile.TemporaryDirectory() as d:
        cmd = [cfg.get("agy_bin", "agy"), "-p", ask, "--output-format", "json",
               "--print-timeout", str(timeout), *cfg.get("agy_picture_args", [])]
        try:
            proc = run(cmd, cwd=d, capture_output=True, text=True, timeout=timeout + 30,
                       check=False)
        except subprocess.TimeoutExpired as exc:
            raise SigninPictureError(f"agy took longer than {timeout} s") from exc
        if proc.returncode != 0:
            raise SigninPictureError(f"agy failed: {(proc.stderr or proc.stdout)[-300:]}")
        made = sorted((p for p in Path(d).rglob("*") if p.suffix.lower() in IMAGE_EXT),
                      key=lambda p: p.stat().st_mtime)
        if not made:
            raise SigninPictureError("agy finished without saving a picture")
        out = out.with_suffix(".png")
        out.parent.mkdir(parents=True, exist_ok=True)
        return fit_video(made[-1], out.resolve(), width, height)
