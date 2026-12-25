"""Pictures made through a signed-in command-line tool on your own PC, with no API key.

Codex (`codex exec`) makes pictures on your ChatGPT sign-in. OpenAI's Codex pricing page lists
"Codex SDK, codex exec, and scriptable workflows" on paid ChatGPT plans and says built-in image
generation counts toward the same limits (about 3 to 5 times a text turn); the Free plan has no
image generation. Its sign-in page says never to expose Codex in untrusted or public
environments and to treat ~/.codex/auth.json like a password. So, as with Antigravity, only
`codex` itself is started, on your own PC, and its credentials are never read. A PC test (Codex
0.180.0) made a 941x1672 picture in about 2 minutes.

Antigravity (`agy -p`) makes pictures on your Google sign-in. Google's Antigravity FAQ allows
running the unmodified CLI in headless mode, including calling it as a tool from another
program; it does not allow using its sign-in (OAuth tokens) inside other software, using it as a
raw model proxy, or sharing one plan between people, and access can be suspended for breaking
that. So this module only starts `agy` itself, for one picture at a time, and never reads its
credentials. A test on the PC (agy 1.6.4) made a 756x1344 picture in about 1 min 40 s using
about 1% of the five-hour limit; the picture is upscaled here to the video size.
"""
from __future__ import annotations

import os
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


def _ready(bin_key: str, default: str, name: str,
           which: Callable[[str], str | None] = shutil.which) -> str | None:
    cfg = settings()
    if not cfg.get("enabled"):
        return "sign-in tools are off (crew_signin.enabled)"
    if not which(cfg.get(bin_key, default)):
        return f"{name} is not installed"
    return None


def antigravity_ready(which: Callable[[str], str | None] = shutil.which) -> str | None:
    """None when `agy` can make pictures here, else why not."""
    return _ready("agy_bin", "agy", "Antigravity (agy)", which)


def codex_ready(which: Callable[[str], str | None] = shutil.which) -> str | None:
    """None when `codex` can make pictures here, else why not."""
    return _ready("codex_bin", "codex", "Codex", which)


def fit_video(src: Path, out: Path, width: int, height: int) -> Path:
    """Upscale and centre-crop a picture to the video frame (Lanczos)."""
    vf = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={width}:{height},setsar=1")
    media.run_ffmpeg(["-i", str(src), "-vf", vf, "-frames:v", "1", str(out)])
    return out


def _ask(prompt: str) -> str:
    return (f"Create one image and save it as a PNG file named picture.png in the current folder. "
            f"Portrait, 9:16. No text, no logos, no real people. {prompt.strip()}")


def _run_for_picture(name: str, cmd: list[str], out: Path, width: int, height: int,
                     timeout: int, run: Callable[..., subprocess.CompletedProcess], *,
                     stdin: str | None = None, env: dict | None = None) -> Path:
    """Run one picture job in its own empty folder, wait for it, fit the newest picture."""
    with tempfile.TemporaryDirectory() as d:
        try:
            proc = run(cmd, cwd=d, input=stdin, capture_output=True, text=True,
                       timeout=timeout + 30, check=False, env=env)
        except subprocess.TimeoutExpired as exc:
            raise SigninPictureError(f"{name} took longer than {timeout} s") from exc
        if proc.returncode != 0:
            raise SigninPictureError(f"{name} failed: {(proc.stderr or proc.stdout)[-300:]}")
        made = sorted((p for p in Path(d).rglob("*") if p.suffix.lower() in IMAGE_EXT),
                      key=lambda p: p.stat().st_mtime)
        if not made:
            raise SigninPictureError(f"{name} finished without saving a picture")
        out = out.with_suffix(".png")
        out.parent.mkdir(parents=True, exist_ok=True)
        return fit_video(made[-1], out.resolve(), width, height)


def antigravity_picture(prompt: str, out: Path, *, width: int = 1080, height: int = 1920,
                        run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                        cfg: dict | None = None) -> Path:
    """Ask `agy` for one portrait picture, wait for it, and return it fitted to width x height."""
    cfg = cfg or settings()
    timeout = int(cfg.get("picture_timeout_sec", DEFAULT_TIMEOUT))
    cmd = [cfg.get("agy_bin", "agy"), "-p", _ask(prompt), "--output-format", "json",
           "--print-timeout", str(timeout), *cfg.get("agy_picture_args", [])]
    return _run_for_picture("agy", cmd, out, width, height, timeout, run)


def codex_picture(prompt: str, out: Path, *, width: int = 1080, height: int = 1920,
                  run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                  cfg: dict | None = None) -> Path:
    """Ask `codex exec` for one portrait picture on the ChatGPT sign-in, and fit it."""
    cfg = cfg or settings()
    timeout = int(cfg.get("picture_timeout_sec", DEFAULT_TIMEOUT))
    cmd = [cfg.get("codex_bin", "codex"), "exec", "--skip-git-repo-check", "--sandbox",
           "workspace-write", *cfg.get("codex_picture_args", []), "-"]
    # No API key in its environment, so Codex uses the ChatGPT sign-in and not API billing.
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}
    return _run_for_picture("codex", cmd, out, width, height, timeout, run, stdin=_ask(prompt),
                            env=env)
