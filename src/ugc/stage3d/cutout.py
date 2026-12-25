"""The mascot alone, over a picture or another scene: the light route, with no 3D render for each shot.

Its ready-made pictures live in `<workspace>/stage3d/cutouts/<character>/`: for every emotion ten
steps into it and a loop of eight that holds it, each with a second picture that says which way
every pixel faces, so the light can still change. They come from a pack you add once
(`ugc stage pack FILE.zip`, or Tools in the app), or Blender draws the ones a shot needs.
"""
from __future__ import annotations

import io
import math
import os
import runpy
import shutil
import tempfile
import zipfile
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Any

from ..editor import media
from . import blender, catalog
from .models import StageScene

SIZE = (720, 900)
FEET = 833                                                   # height of the feet in every picture
IN, HOLD = [f"in_{i:02d}" for i in range(1, 11)], [f"hold_{i:02d}" for i in range(1, 9)]
HOLD_FPS = 10
FADE = .35
# The pictures are relit in 2D, which knows fewer looks than a real set. (look, effect)
FLAT = {"flicker": ("lamp", "flicker"), "lightning": ("moonlight", "storm"), "alert": ("alert", "pulse"),
        "daylight": ("studio", ""), "idea": ("lamp", "")}
# x, y, width as shares of the frame: feet stand above the captions
BOX = {"left": (-0.18, 0.34, 1.0), "centre": (0.0, 0.34, 1.0), "right": (0.18, 0.34, 1.0)}


def home(character: str) -> Path:
    from .render import home as stage_home

    return stage_home() / "cutouts" / character


def _file(character: str, emotion: str, kind: str, folder: str = "frames") -> Path:
    base = home(character) / folder / emotion / kind
    png = base.with_suffix(".png")
    return png if png.is_file() else base.with_suffix(".webp")


def _kinds(emotion: str) -> list[str]:
    return HOLD if emotion == "neutral" else IN + HOLD


def missing(character: str, emotions: Iterable[str]) -> list[str]:
    """The emotions whose pictures aren't on this computer."""
    return [e for e in dict.fromkeys(emotions) if e and not all(
        _file(character, e, k, f).is_file() for k in _kinds(e) for f in ("frames", "normals"))]


def has_any(character: str) -> bool:
    return any((home(character) / "frames").glob("*/hold_08.*"))


def available(character: str = "") -> str | None:
    """None when the mascot can be laid over a picture here, else why not."""
    character = character or catalog.default_character()
    if has_any(character) or blender.available() is None:
        return None
    name = catalog.CHARACTERS[character]["name"].split(",")[0]
    return f"{name}'s pictures aren't on this PC. Add the pack in Tools (`ugc stage pack FILE.zip`), or install Blender."


def can_play(scene: StageScene) -> str | None:
    """None when this mascot can show these feelings here, else why not."""
    if not scene.character:
        return "nobody is picked"
    if not missing(scene.character, [scene.emotion, scene.emotion_to]) or blender.available() is None:
        return None
    return f"{catalog.CHARACTERS[scene.character]['name'].split(',')[0]}'s pictures for this aren't on this PC"


# ── getting the pictures ──────────────────────────────────────────────────────

def add_pack(path: str | Path, character: str = "") -> int:
    """Take the pictures out of a pack. Only `frames/` and `normals/` pictures are read; the names in
    the zip are checked, so a strange one can't write anywhere else. Returns how many there were."""
    character = character or catalog.default_character()
    known, dest, n = catalog.emotions(), home(character), 0
    try:
        pack = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError("That isn't a zip file. Use the mascot pack as it was given to you.") from exc
    with pack:
        for item in pack.infolist():
            parts = PurePosixPath(item.filename.replace("\\", "/")).parts[-3:]
            if len(parts) != 3 or item.is_dir() or item.file_size > 8_000_000:
                continue
            folder, emotion, name = parts
            kind, ext = os.path.splitext(name)
            if folder not in ("frames", "normals") or emotion not in known or kind not in IN + HOLD \
                    or ext.lower() not in (".png", ".webp"):
                continue
            target = dest / folder / emotion / f"{kind}.webp"
            target.parent.mkdir(parents=True, exist_ok=True)
            data = pack.read(item)
            target.write_bytes(data if ext.lower() == ".webp" else _webp(data, folder))
            n += 1
    if not n:
        raise ValueError("There are no mascot pictures in that zip.")
    return n


def make_pack(sources: Iterable[str | Path], out: str | Path) -> int:
    """One small pack from the big PNG zips that the mascot is rendered to. Returns how many pictures."""
    known, n = catalog.emotions(), 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as pack:
        for source in sources:
            with zipfile.ZipFile(source) as src:
                for item in src.infolist():
                    parts = PurePosixPath(item.filename).parts
                    if len(parts) != 3 or parts[1] not in known or parts[2][:-4] not in IN + HOLD:
                        continue
                    pack.writestr("/".join((*parts[:2], f"{parts[2][:-4]}.webp")), _webp(src.read(item), parts[0]))
                    n += 1
    return n


def _webp(data: bytes, folder: str) -> bytes:
    from PIL import Image

    im = Image.open(io.BytesIO(data))
    buf = io.BytesIO()
    if folder == "frames":
        im.convert("RGBA").save(buf, "WEBP", quality=86, alpha_quality=95, method=5)
    else:
        im.convert("RGB").save(buf, "WEBP", quality=82, method=5)
    return buf.getvalue()


def draw(character: str, emotions: list[str]) -> None:
    """Have Blender draw the emotions that aren't here yet, and keep them for every later video."""
    from . import render

    done, total = 0, sum(len(_kinds(e)) for e in emotions)
    names = ", ".join(catalog.emotions()[e]["name"].lower() for e in emotions)

    def on_event(e: dict[str, Any]) -> None:
        nonlocal done
        if "frame" in e:
            done += 1
            render.tell(f"Drawing the mascot ({names}): picture {done} of {total}")

    render.tell(f"Drawing the mascot ({names}), kept for next time")
    out = home(character)
    blender.run({"do": "cutouts", "style": catalog.style_of(character), "emotions": emotions,
                 "kinds": IN + HOLD, "width": SIZE[0], "height": SIZE[1], "samples": 12, "out": str(out.resolve()),
                 "device": render.wanted_device()},
                on_event)
    for folder in ("frames", "normals"):
        for emotion in emotions:
            for png in (out / folder / emotion).glob("*.png"):
                png.with_suffix(".webp").write_bytes(_webp(png.read_bytes(), folder))
                png.unlink()


# ── playing them ──────────────────────────────────────────────────────────────

def play(scene: StageScene, length: float, fps: int) -> list[tuple[str, str]]:
    """(emotion, picture) for every video frame. A change goes back through the resting face."""
    n = max(1, math.ceil(length * fps - 1e-6))
    turn = round(scene.change_at * n) if scene.emotion_to and scene.emotion_to != scene.emotion else n
    out: list[tuple[str, str]] = []

    def hold(emotion: str, until: int) -> None:
        k = 0
        while len(out) < until:
            out.append((emotion, HOLD[int(k * HOLD_FPS / fps) % 8]))
            k += 1

    hold(scene.emotion, turn)
    if turn < n:
        if scene.emotion != "neutral":
            out += [(scene.emotion, k) for k in ("in_08", "in_05", "in_03")]
        if scene.emotion_to != "neutral":
            out += [(scene.emotion_to, k) for k in IN[2:]]
        hold(scene.emotion_to, n)
    return out[:n]


def overlay_clip(scene: StageScene, length: float, out: Path, *, fps: int = 30, name: str = "The mascot") -> Path:
    """A clip with a see-through background: 720x900, feet always at the same height."""
    import numpy as np
    from PIL import Image

    from . import render

    character = scene.character or catalog.default_character()
    need = missing(character, (scene.emotion, scene.emotion_to))
    if need:
        if blender.available() is not None:
            raise blender.BlenderError(f"Blender: {available(character) or 'some of the mascot pictures are missing'}")
        draw(character, need)
    relight = runpy.run_path(str(catalog.SCENE / "rig" / "relight2d.py"))
    looks = [_flat(scene.light or "studio"), _flat(scene.light_to or scene.light or "studio")]
    shown = play(scene, length, fps)
    at = scene.change_at * length
    shadow = _shadow()
    loaded: dict[tuple[str, str], Any] = {}
    still: dict[tuple[str, str, str], Any] = {}
    render.tell(f"{name}: laying the mascot over the picture")

    def lit(key: tuple[str, str], look: str, effect: str, t: float) -> Any:
        if not effect and (key[0], key[1], look) in still:
            return still[(key[0], key[1], look)]
        if key not in loaded:
            loaded[key] = _load(character, *key)
        flash = _flash(t) if effect == "storm" else 0.0
        done = relight["relight"](loaded[key], look=look, t=t, effect=effect if effect in ("flicker", "pulse") else None,
                                  flash=flash).astype(np.float32)
        if not effect:
            still[(key[0], key[1], look)] = done
        return done

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for i, key in enumerate(shown):
            t = i / fps
            mix = min(max((t - at) / FADE, 0.0), 1.0) if looks[0] != looks[1] else 0.0
            pic = lit(key, *looks[0], t) if mix < 1 else lit(key, *looks[1], t)
            if 0 < mix < 1:
                pic = pic * (1 - mix) + lit(key, *looks[1], t) * mix
            im = shadow.copy()
            im.alpha_composite(Image.fromarray(np.clip(pic, 0, 255).astype(np.uint8)))
            im.save(Path(tmp, f"{i:05d}.png"), compress_level=1)
        media.run_ffmpeg(["-framerate", str(fps), "-i", str(Path(tmp, "%05d.png")), "-c:v", "qtrle", "-pix_fmt", "argb",
                          str(out.resolve())])
    return out


def _flat(look: str) -> tuple[str, str]:
    return FLAT.get(look, (look, ""))


def _flash(t: float) -> float:
    s = min((t - x for x in (.55, 3.6, 6.4, 9.8) if t >= x), default=9.0)
    if s > 1.1:
        return 0.0
    return max(math.exp(-s * 26), .75 * math.exp(-abs(s - .17) * 20) * (s > .10), .28 * math.exp(-(s - .2) * 5) * (s > .2))


def _load(character: str, emotion: str, kind: str) -> Any:
    """(colour, which way each pixel faces) as the relighting wants them."""
    import numpy as np
    from PIL import Image

    colour = np.asarray(Image.open(_file(character, emotion, kind)).convert("RGBA"), np.float32) / 255
    facing = Image.open(_file(character, emotion, kind, "normals")).convert("RGB")
    n = np.asarray(facing.resize((colour.shape[1], colour.shape[0]), Image.BILINEAR), np.float32) / 255 * 2 - 1
    n[..., 2] = np.abs(n[..., 2])
    return colour, n / (np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6)


def _shadow() -> Any:
    """A soft shadow under the feet, so the mascot stands on the picture and doesn't float."""
    from PIL import Image, ImageDraw, ImageFilter

    im = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((190, FEET - 26, 530, FEET + 24), fill=(4, 6, 12, 150))
    return im.filter(ImageFilter.GaussianBlur(15))


def remove(character: str) -> None:
    shutil.rmtree(home(character), ignore_errors=True)
