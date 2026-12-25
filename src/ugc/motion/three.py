"""Three.js scenes rendered without a browser: three's Projector flattens the 3D scene into
depth-sorted triangles, `js/three_scene.mjs` writes them as flat-shaded SVG frames, and ffmpeg
(librsvg) turns the frames into a video. Needs Node.js and, once, `npm install` in `js/`.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import config
from ..editor import media
from .models import MotionScene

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


def render_three(spec: MotionScene, out: Path) -> Path:
    reason = available()
    if reason:
        raise RuntimeError(reason)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        js_spec = {"kind": spec.kind, "width": spec.width, "height": spec.height, "fps": spec.fps,
                   "duration": spec.duration_sec, "title": spec.title, "subtitle": spec.subtitle,
                   "values": spec.values, "labels": spec.labels,
                   "palette": spec.palette.model_dump(), "flat_bg": spec.flat_background}
        (work / "spec.json").write_text(json.dumps(js_spec), encoding="utf-8")
        proc = subprocess.run([_node(), str(SCRIPT), str(work / "spec.json"),
                               str(work / "frames")], cwd=JS_DIR, capture_output=True, text=True,
                              check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"Three.js scene failed: {proc.stderr.strip()[-400:]}")
        out.parent.mkdir(parents=True, exist_ok=True)
        media.run_ffmpeg(["-framerate", str(spec.fps), "-i", str(work / "frames" / "f%05d.svg"),
                          "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                          "-movflags", "+faststart", str(out.resolve())])
    return out
