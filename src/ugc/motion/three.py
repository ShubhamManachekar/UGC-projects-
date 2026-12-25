"""Three.js scenes rendered without a browser: three's Projector flattens the 3D scene into
depth-sorted triangles, `js/three_scene.mjs` writes them as flat-shaded SVG frames, and ffmpeg
(librsvg) turns the frames into a video. Needs Node.js and, once, `npm install` in `js/`.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from .. import config
from ..editor import media
from .models import HINDI_FILE, MotionScene, has_hindi

JS_DIR = Path(__file__).with_name("js")
SCRIPT = JS_DIR / "three_scene.mjs"


def _node() -> str | None:
    return config.bundled("node/node.exe") or shutil.which("node")


def available() -> str | None:
    """None when Three.js scenes can render here, else the reason they can't."""
    if not _node():
        return "Node.js is not installed (needed for Three.js scenes)."
    if not (JS_DIR / "node_modules" / "three").is_dir():
        return f"Three.js is not installed: run `npm install` in {JS_DIR}"
    if not shutil.which("ffmpeg"):
        return "ffmpeg is not installed."
    if "librsvg" not in subprocess.run([shutil.which("ffmpeg"), "-hide_banner", "-decoders"],
                                       capture_output=True, text=True, check=False).stdout:
        return "This ffmpeg can't read SVG frames (it needs librsvg)."
    return None


def _hindi_words(spec: MotionScene, work: Path) -> list[str]:
    """ffmpeg filters that write the title and subtitle. The SVG reader finds no Hindi letters on
    Windows, so for Hindi they are drawn over the frames, where the scene would have put them."""
    shutil.copy(HINDI_FILE, work / "font.ttf")
    tall, size = spec.height > spec.width, min(spec.width, spec.height)
    big = size * (0.085 if tall else 0.07)
    base = spec.height * (0.16 if tall else 0.14)
    out = []
    for name, words, px, y, color in (("title", spec.title, big, base, spec.palette.ink),
                                      ("subtitle", spec.subtitle, big * 0.48, base + big * 0.95, spec.palette.accent)):
        if not words:
            continue
        (work / f"{name}.txt").write_text(words, encoding="utf-8")
        letters = sum(not unicodedata.category(c).startswith("M") for c in words)
        px = min(px, spec.width * 0.9 / (0.72 * letters))
        out.append(f"drawtext=fontfile=font.ttf:expansion=none:textfile={name}.txt:fontsize={px:.0f}:"
                   f"fontcolor=0x{color.lstrip('#')}:x=(w-text_w)/2:y={y - px * 0.85:.0f}:alpha='min(1,max(0,(t-0.1)/0.4))'")
    return out


def render_three(spec: MotionScene, out: Path) -> Path:
    reason = available()
    if reason:
        raise RuntimeError(reason)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        words = _hindi_words(spec, work) if has_hindi(f"{spec.title}{spec.subtitle}") else []
        js_spec = {"kind": spec.kind, "width": spec.width, "height": spec.height, "fps": spec.fps,
                   "duration": spec.duration_sec, "title": "" if words else spec.title, "subtitle": spec.subtitle,
                   "values": spec.values, "labels": spec.labels,
                   "palette": spec.palette.model_dump(), "flat_bg": spec.flat_background}
        (work / "spec.json").write_text(json.dumps(js_spec), encoding="utf-8")
        proc = subprocess.run([_node(), str(SCRIPT), str(work / "spec.json"),
                               str(work / "frames")], cwd=JS_DIR, capture_output=True, text=True,
                              check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Three.js scene failed: {proc.stderr.strip()[-400:]}")
        out.parent.mkdir(parents=True, exist_ok=True)
        media.run_ffmpeg(["-framerate", str(spec.fps), "-i", "frames/f%05d.svg",
                          *(["-vf", ",".join(words)] if words else []), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                          "-movflags", "+faststart", str(out.resolve())], cwd=work)
    return out
