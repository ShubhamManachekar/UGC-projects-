"""From a scene to a picture or a clip: which frames are missing, how long it takes, how it is finished.

Everything is kept in `<workspace>/stage3d/clips/<key>/`, where the key covers the scene, the size
and the scene code itself. So the same shot is never rendered twice, a stopped render carries on
from its last frame, and a changed set or mascot is rendered again.
"""
from __future__ import annotations

import functools
import hashlib
import json
import math
import os
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import config
from ..editor import media
from . import blender, catalog
from .models import StageScene


@dataclass(frozen=True)
class Quality:
    name: str
    height: int              # of an upright 9:16 frame; the other side follows the video
    samples: int
    fps: int                 # 0 = as the video
    about: str = ""


QUALITIES = {q.name: q for q in (
    Quality("look", 640, 8, 0, "one picture"),
    Quality("preview", 480, 4, 10, "small and jumpy, to judge the timing"),
    Quality("fast", 960, 6, 0, "540p, sharpened to full size"),
    Quality("good", 1280, 12, 0, "720p, sharpened to full size"),
    Quality("best", 1920, 24, 0, "full size"))}
FINAL = ("auto", "fast", "good", "best")
KEEP_BYTES = 4 * 1024 ** 3                        # finished clips kept before the oldest ones go
BUILD_SECONDS = 6.0                               # Blender starting and building the set


def tell(text: str) -> None:
    """What is happening, for whoever is waiting. The app swaps in its own."""
    print(text, flush=True)


# ── where things are kept ─────────────────────────────────────────────────────

def home() -> Path:
    path = config.workspace() / "stage3d"
    path.mkdir(parents=True, exist_ok=True)
    return path


@functools.lru_cache(maxsize=1)
def scene_code() -> str:
    """Changes when any file that Blender runs changes."""
    h = hashlib.sha256()
    for path in sorted(catalog.SCENE.rglob("*.py")):
        h.update(path.relative_to(catalog.SCENE).as_posix().encode())
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


@dataclass(frozen=True)
class Shot:
    """One scene at one size: everything that decides what the frames look like."""

    scene: StageScene
    length: float
    width: int
    height: int
    fps: int
    quality: Quality

    @property
    def size(self) -> tuple[int, int]:
        k = min(1.0, self.quality.height / max(self.width, self.height))
        return (max(2, round(self.width * k / 2) * 2), max(2, round(self.height * k / 2) * 2))

    @property
    def rate(self) -> int:
        return min(self.quality.fps or self.fps, self.fps)

    @property
    def frames(self) -> list[int]:
        """Frame numbers at `rate`. A still shows the shot after its change, where most of it happens."""
        if self.quality.name == "look":
            s = self.scene
            at = s.change_at if s.emotion_to or s.light_to else .5
            return [min(int((at * self.length + .8) * self.rate), max(0, int(self.length * self.rate) - 1))]
        return list(range(max(1, math.ceil(self.length * self.rate - 1e-6))))

    @property
    def job(self) -> dict[str, Any]:
        s = self.scene
        data = s.model_dump(exclude={"place", "character"})
        data.update(style=catalog.style_of(s.character), light=s.light or catalog.sets()[s.set]["light"])
        if not s.character:                                  # nobody there, so their feelings don't matter
            data.update(emotion="neutral", emotion_to="", turn=0.0)
        w, h = self.size
        return {"scene": data, "length": round(self.length, 3), "width": w, "height": h, "fps": self.rate,
                "samples": self.quality.samples}

    @property
    def folder(self) -> Path:
        blob = json.dumps({**self.job, "out": [self.width, self.height, self.fps], "still": self.quality.name == "look",
                           "code": scene_code(), "finish": FINISH}, sort_keys=True)
        return home() / "clips" / hashlib.sha256(blob.encode()).hexdigest()[:20]

    @property
    def result(self) -> Path:
        return self.folder / ("look.jpg" if self.quality.name == "look" else "clip.mp4")

    @property
    def done(self) -> int:
        """How many frames are there already."""
        if self.result.is_file():
            return len(self.frames)
        return sum(1 for f in (self.folder / "frames").glob("*.png") if ".part" not in f.name and f.stem.isdigit())


def shot_for(scene: StageScene, length: float, quality: str = "auto", *, width: int = 1080, height: int = 1920,
             fps: int = 30) -> Shot:
    return Shot(scene, length, width, height, fps, QUALITIES[final_quality(quality)])


def final_quality(choice: str = "", *, ask: bool = True) -> str:
    """The size for the finished video. "auto" goes by what draws it: a graphics card or the processor."""
    choice = choice if choice not in ("", "auto") else str((config.providers().get("stage3d") or {}).get("quality") or "auto")
    if choice in QUALITIES:
        return choice
    return "good" if device(ask=ask) else "fast"


# ── how fast this computer is ─────────────────────────────────────────────────

def _speed() -> dict[str, Any]:
    try:
        return json.loads((home() / "speed.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_speed(data: dict[str, Any]) -> None:
    path = home() / "speed.json"
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def device(*, ask: bool = True) -> str:
    """The graphics card Blender renders on, or "" for the processor. Asked once, then remembered."""
    data = _speed()
    how = blender.find()
    if how is None or _wanted_device() == "cpu":
        return ""
    if data.get("blender") != how[1] and ask:
        events = blender.run({"do": "device", "out": str(home())})
        data.update(blender=how[1], device=next((e["device"] for e in events if "device" in e), ""))
        _save_speed(data)
    return str(data.get("device", ""))


def _work(shot: Shot) -> float:
    w, h = shot.size
    return w * h * shot.quality.samples / 1e6


def _remember(shot: Shot, card: str, seconds: list[float]) -> None:
    """How long frames took, and what drew them. That can be the processor on a computer that has a
    graphics card, so `device`, which decides the size of a video, isn't touched here."""
    if not seconds:
        return
    data = _speed()
    data["drawn_by"] = card or "processor"
    middle = sorted(seconds)[len(seconds) // 2]
    points = data.setdefault("points", {}).setdefault(card or "processor", [])
    points.append([shot.scene.set, round(_work(shot), 3), round(middle, 3)])
    data["points"][card or "processor"] = points[-60:]
    _save_speed(data)


def seconds_per_frame(shot: Shot) -> float | None:
    """Worked out from the frames this computer has rendered before; None until there are some."""
    data = _speed()
    points = (data.get("points") or {}).get(data.get("drawn_by") or "processor") or []
    same = [p for p in points if p[0] == shot.scene.set] or points
    if not same:
        return None
    x = _work(shot)
    known = [(p[1], p[2]) for p in same]
    low, high = min(known), max(known)
    if high[0] > low[0] * 1.5:                               # two sizes known: a line through them
        n = len(known)
        mx, my = sum(k[0] for k in known) / n, sum(k[1] for k in known) / n
        slope = sum((a - mx) * (b - my) for a, b in known) / sum((a - mx) ** 2 for a, _b in known)
        if slope > 0:
            return max(my + slope * (x - mx), .15 * my * x / mx, .05)
    a, b = known[-1]
    return b * (.15 + .85 * x / a)


def seconds_left(shot: Shot) -> float | None:
    """How long the rest of this clip takes. 0 when it is already there, None when nothing is measured yet."""
    if shot.result.is_file():
        return 0.0
    left = len(shot.frames) - shot.done
    if left <= 0:                                            # drawn, but stopped before it became a clip
        return BUILD_SECONDS
    each = seconds_per_frame(shot)
    return None if each is None else BUILD_SECONDS + each * left


def in_words(seconds: float | None) -> str:
    if seconds is None:
        return "not measured yet"
    if seconds < 50:
        return f"about {max(5, round(seconds / 5) * 5)} seconds"
    minutes = seconds / 60
    if minutes < 75:
        return f"about {max(1, round(minutes))} minute{'s' if round(minutes) > 1 else ''}"
    return f"about {minutes / 60:.1f} hours"


# ── rendering ─────────────────────────────────────────────────────────────────

def make(shot: Shot, *, name: str = "The 3D scene") -> Path:
    """The finished picture or clip. Only frames that aren't there yet are rendered."""
    if shot.result.is_file():
        os.utime(shot.folder)
        return shot.result
    frames = shot.folder / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    for half in frames.glob("*.part.png"):
        half.unlink(missing_ok=True)
    took: list[float] = []
    card = ""
    begun = shot.done
    total = len(shot.frames)
    tell(f"{name}: building the set" + (f", carrying on from frame {begun + 1} of {total}" if begun else ""))

    def on_event(e: dict[str, Any]) -> None:
        nonlocal card
        if "device" in e:
            card = e["device"]
            if e.get("why"):
                print(f"The graphics card gave up, so the processor carries on: {e['why']}")
                took.clear()
        if "frame" in e:
            took.append(e["seconds"])
            n = begun + len(took) if not e.get("why") else shot.done
            if total > 1:
                recent = took[-8:]
                left = sum(recent) / len(recent) * (total - n)
                tell(f"{name}: frame {min(n, total)} of {total}" + (f", {in_words(left)} left" if n < total else ""))

    if begun < total:
        blender.run({**shot.job, "do": "frames", "frames": shot.frames, "out": str(frames.resolve()),
                     "warm_up": total == 1, "device": _wanted_device()}, on_event)
    # the first frame of a run also sets up the renderer, so it isn't how long a frame takes
    _remember(shot, card, took[1:] or took)
    finish(shot, frames)
    info = {"scene": shot.scene.model_dump(), "length": shot.length, "quality": shot.quality.name,
            "size": shot.size, "frames": total, "device": card or "processor", "seconds": round(sum(took), 1),
            "seconds_a_frame": round(sorted(took)[len(took) // 2], 2) if took else None, "made_at": time.time()}
    (shot.folder / "info.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    shutil.rmtree(frames, ignore_errors=True)
    prune()
    return shot.result


def _wanted_device() -> str:
    return "cpu" if str((config.providers().get("stage3d") or {}).get("device") or "auto") == "cpu" else "auto"


# `blend` and `fps` swallow the last frame, so it is held a little longer and the clip cut to length
FINISH = ("tpad=stop=2:stop_mode=clone,scale={w}:{h}:flags=lanczos,unsharp=5:5:0.45:5:5:0,format=gbrp,curves=all='0/0 0.2/0.235 0.5/0.55 1/1',"
          "split[pic][lit];[lit]scale={w4}:{h4},curves=all='0/0 0.62/0 1/0.85',gblur=sigma=9,scale={w}:{h}[glow];"
          "[pic][glow]blend=all_mode=screen:all_opacity=0.55,vignette=angle=PI/7,noise=alls=4:allf=t,format=yuv420p")


def finish(shot: Shot, frames: Path) -> None:
    """Full size, a little sharper, bright spots glow, corners fall off, fine grain."""
    look = FINISH.format(w=shot.width, h=shot.height, w4=shot.width // 4, h4=shot.height // 4)
    part = shot.result.with_name(f"part_{shot.result.name}")
    if shot.quality.name == "look":
        media.run_ffmpeg(["-i", str(frames / f"{shot.frames[0]:05d}.png"), "-filter_complex", look, "-frames:v", "1",
                          "-q:v", "3", str(part)])
    else:
        media.run_ffmpeg(["-framerate", str(shot.rate), "-start_number", "0", "-i", str(frames / "%05d.png"),
                          "-filter_complex", f"{look},fps={shot.fps}", "-frames:v", str(max(1, math.ceil(shot.length * shot.fps - 1e-6))),
                          "-c:v", "libx264", "-preset", "medium", "-crf", "24" if shot.quality.name == "preview" else "15",
                          "-movflags", "+faststart", str(part)])
    os.replace(part, shot.result)


def prune(limit: int = KEEP_BYTES) -> None:
    """Finished clips nobody asked for in the longest time go first. A stopped render is never touched."""
    clips = home() / "clips"
    finished = [d for d in clips.iterdir() if d.is_dir() and not (d / "frames").is_dir()]
    sized = sorted(((d.stat().st_mtime, sum(f.stat().st_size for f in d.iterdir() if f.is_file()), d) for d in finished),
                   reverse=True)
    total = 0
    for _when, size, d in sized:
        total += size
        if total > limit:
            shutil.rmtree(d, ignore_errors=True)


def render_clip(scene: StageScene, length: float, out: str | Path | None = None, *, quality: str = "auto",
                width: int = 1080, height: int = 1920, fps: int = 30, name: str = "The 3D scene") -> Path:
    made = make(shot_for(scene, length, quality, width=width, height=height, fps=fps), name=name)
    return _copy(made, out)


def render_still(scene: StageScene, length: float, out: str | Path | None = None, *, width: int = 1080,
                 height: int = 1920, fps: int = 30) -> Path:
    return _copy(make(shot_for(scene, length, "look", width=width, height=height, fps=fps), name="Quick look"), out)


def _copy(made: Path, out: str | Path | None) -> Path:
    if out is None:
        return made
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(made, out)
    return out


# ── for the director ──────────────────────────────────────────────────────────

def layer_clip(layer: Any, shot: Any, plan: Any, out: Path, length: float, quality: Callable[[], str] | None = None) -> Path:
    """One layer of a shot plan: a full 3D shot, or the mascot alone on a see-through background."""
    scene = layer.stage or StageScene(character=catalog.default_character())
    name = f"Shot {shot.index + 1} in 3D"
    if layer.tool == "mascot":
        from .cutout import overlay_clip

        return overlay_clip(scene, length, out.with_suffix(".mov"), fps=plan.fps, name=f"Shot {shot.index + 1}")
    return render_clip(scene, length, width=plan.width, height=plan.height, fps=plan.fps,
                       quality=quality() if quality else "auto", name=name)
