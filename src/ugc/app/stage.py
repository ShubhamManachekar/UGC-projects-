"""3D sets and the mascot, for the Shots step: what you can pick for a shot, how it looks so far, and
how long the real render takes on this PC. The rendering itself is `ugc.stage3d`.

Your picks for a shot are kept in the video's `choices.json` beside its tool and camera move. The
quick looks and previews you made are kept in the video's `stage/` folder, named after the exact
scene, so a picture never shows next to choices it wasn't made from.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..director import stage_pick
from ..stage3d import catalog, cutout, render
from ..stage3d.models import FRAMINGS, PLACES, STAGE_MOVES, StageScene
from . import videos

if TYPE_CHECKING:
    from ..direction.models import Beat
    from ..director.plan import PlannedShot, ShotPlan

# choices.json key -> the field of the scene it sets. The camera move is the shot's own `move`.
FIELDS = {"set": "set", "character": "character", "emotion": "emotion", "emotion_to": "emotion_to", "light": "light",
          "light_to": "light_to", "framing": "framing", "guide": "place"}
NONE = "none"                                                  # a picked "nobody" or "no change"; "" is not picked
WHAT = {"look": "look", "preview": "preview", "full": "full"}
# The mascot can stand in front of these. On a word card it would cover the words.
CAN_HAVE_GUIDE = ("picture", "three", "speaker", "screen", "gemini_image", "openai_image", "antigravity_image",
                  "codex_image", "omni_clip")


def allowed() -> dict[str, tuple[str, ...]]:
    emotions, lights = tuple(catalog.emotions()), tuple(catalog.LIGHTS)
    return {"set": tuple(catalog.sets()), "character": (NONE, *catalog.CHARACTERS), "emotion": emotions,
            "emotion_to": (NONE, *emotions), "light": lights, "light_to": (NONE, *lights), "framing": FRAMINGS,
            "guide": (NONE, *PLACES)}


def apply(shot: PlannedShot, beat: Beat, pick: dict[str, str]) -> None:
    """Put your choices on a shot: into its 3D set, or as the mascot over its picture."""
    base = shot.base
    if base.tool == "blender":
        scene = _changed(base.stage or stage_pick.build(beat, shot.index), pick)
        base.stage = scene
        shot.camera = stage_pick.camera_of(scene)
        shot.technique, shot.technique_note = stage_pick.technique(shot.camera)
        return
    overlay = next((x for x in shot.layers if x.tool == "mascot"), None)
    if overlay and pick.get("guide") == NONE:                  # the director put it there, you said nobody
        shot.layers = [x for x in shot.layers if x is not overlay]
    elif (overlay or pick.get("guide", NONE) != NONE) and base.tool in CAN_HAVE_GUIDE:
        scene = _changed((overlay and overlay.stage) or stage_pick.build(beat, shot.index), pick)
        shot.layers = [x for x in shot.layers if x is not overlay] + [stage_pick.mascot_layer(scene)]


def _changed(scene: StageScene, pick: dict[str, str]) -> StageScene:
    new: dict[str, Any] = {FIELDS[k]: "" if v == NONE else v for k, v in pick.items() if k in FIELDS}
    new = {k: v for k, v in new.items() if k != "place" or v}
    if pick.get("move") in STAGE_MOVES:
        new["camera"] = pick["move"]
    if "set" in new and "light" not in new and new["set"] != scene.set:
        without = catalog.sets()[new["set"]]["without"]
        if scene.light in without:
            new["light"] = catalog.sets()[new["set"]]["light"]
    return StageScene.model_validate({**scene.model_dump(), **new})


# ── how it looks so far ───────────────────────────────────────────────────────

def lengths(plan: ShotPlan) -> list[float]:
    """Seconds that each shot's clip really needs, with the part under its transitions."""
    from ..director.render import shot_length

    return [shot_length(plan, i) for i in range(len(plan.shots))]


def keep_lengths(video: videos.Video, script_hash: str, plan: ShotPlan) -> None:
    """With music the cuts move to the beat. Finding the beat is slow, so the screens reuse the answer
    until something that decides the lengths is changed."""
    videos.write_json(video.dir / "stage" / "lengths.json", {
        "for": _length_key(video, script_hash), "lengths": lengths(plan)})


def _length_key(video: videos.Video, script_hash: str) -> str:
    """The script, the music, the lead's plan and your joins between shots: what the lengths depend on."""
    h = hashlib.sha256(script_hash.encode())
    for path in (video.upload("music"), video.dir / "lead_plan.json"):
        at = path.stat() if path and path.is_file() else None
        h.update(f"{path.name}:{at.st_size}:{at.st_mtime_ns};".encode() if at else b"-;")
    mine = videos.read_json(video.dir / "choices.json", {}) or {}
    joins = {i: c["transition"] for i, c in sorted(mine.items()) if c.get("transition")}
    h.update(repr(joins).encode())
    return h.hexdigest()


def _length(video: videos.Video, script_hash: str, plan: ShotPlan, i: int) -> float:
    kept = videos.read_json(video.dir / "stage" / "lengths.json", {}) or {}
    if kept.get("for") == _length_key(video, script_hash) and i < len(kept["lengths"]):
        return kept["lengths"][i]
    return lengths(plan)[i]


def shot_of(video: videos.Video, script_hash: str, plan: ShotPlan, i: int, what: str) -> render.Shot | None:
    stage = plan.shots[i].base.stage if plan.shots[i].base.tool == "blender" else None
    if stage is None:
        return None
    quality = render.final_quality(video.settings.stage_quality, ask=False) if what == "full" else what
    return render.shot_for(stage, _length(video, script_hash, plan, i), quality, width=plan.width, height=plan.height,
                           fps=plan.fps)


def shown(video: videos.Video, shot: render.Shot) -> Path:
    return video.dir / "stage" / f"{shot.folder.name}{shot.result.suffix}"


def show(video: videos.Video, shot: render.Shot) -> Path:
    """Put a finished look or clip in the video's folder, where the page can load it. It is the same
    file under a second name where the disk can do that, so it takes no more room."""
    dest = shown(video, shot)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.unlink(missing_ok=True)
    try:
        os.link(shot.result, dest)
    except OSError:
        shutil.copyfile(shot.result, dest)
    return dest


def show_made(video: videos.Video, script_hash: str, plan: ShotPlan) -> None:
    """The clips that were rendered while the video was made also show in the Shots step."""
    for i in range(len(plan.shots)):
        shot = shot_of(video, script_hash, plan, i, "full")
        if shot and shot.result.is_file() and not shown(video, shot).is_file():
            show(video, shot)


def describe(video: videos.Video, script_hash: str, plan: ShotPlan, i: int, pick: dict[str, str], url: Any) -> dict[str, Any]:
    """What the Shots step shows for one shot's 3D part, or {} when it has none and can't have one."""
    planned = plan.shots[i]
    if planned.base.tool != "blender":
        overlay = next((x for x in planned.layers if x.tool == "mascot"), None)
        if not overlay and planned.base.tool not in CAN_HAVE_GUIDE:
            return {}
        scene = overlay.stage.model_dump() if overlay else {}
        return {"kind": "guide", "on": bool(overlay), "scene": scene, "picked": _picked(pick),
                "ready": any(cutout.available(c) is None for c in catalog.CHARACTERS)}
    out: dict[str, Any] = {"kind": "set", "scene": planned.base.stage.model_dump(), "picked": _picked(pick)}
    for what in WHAT:
        shot = shot_of(video, script_hash, plan, i, what)
        path = shown(video, shot)
        if not path.is_file() and shot.result.is_file():     # the same scene was rendered for another video
            show(video, shot)
        if path.is_file():
            out[what] = url(path)
        if what != "look":
            left = render.seconds_left(shot)
            out[f"{what}_time"] = "" if left == 0 else render.in_words(left)
            if what == "full":
                out.update(finished=left == 0, done=shot.done, frames=len(shot.frames), seconds_left=left)
    return out


def _picked(pick: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in pick.items() if k in FIELDS}


def note(rows: list[dict[str, Any]]) -> str:
    """One line for the button that makes the video: what is left to render and how long it takes here."""
    sets = [r["stage"] for r in rows if (r.get("stage") or {}).get("kind") == "set"]
    left = [s for s in sets if not s["finished"]]
    if not left:
        return "The 3D shots are ready." if sets else ""
    n = f"{len(left)} shot{'s' if len(left) > 1 else ''} to render in 3D"
    times = [s["seconds_left"] for s in left]
    if None in times:
        return f"{n}. Press Quick look on one of them to find out how long that takes on this PC."
    return f"{n}, {render.in_words(sum(times))} on this PC. You can stop it, and it carries on from there."


# ── the step that draws ───────────────────────────────────────────────────────

def run(video: videos.Video, plan: ShotPlan, script_hash: str, options: dict[str, Any], doing: Any) -> dict[str, Any]:
    """`what`: look, preview or full. `shot`: one shot, or every 3D shot when it isn't given."""
    what = options.get("what", "look")
    if what not in WHAT:
        raise ValueError(f"Unknown 3D step {what!r}.")
    render.tell = doing
    render.device()                                            # known from here on, so "auto" picks the right size
    only = options.get("shot")
    made = []
    for i in range(len(plan.shots)):
        shot = shot_of(video, script_hash, plan, i, what) if only is None or i == only else None
        if shot is None:
            continue
        render.make(shot, name=f"Shot {i + 1}")
        show(video, shot)
        made.append(i + 1)
    if not made:
        raise RuntimeError("Pictures: this shot isn't a 3D set.")
    return {"made": made, "what": what}


def catalogue(status: dict[str, str | None]) -> dict[str, Any]:
    qualities = {"auto": ("Best for this PC", "720p on a graphics card, 540p without one."), "fast": ("Fast", "540p, sharpened."),
                 "good": ("Good", "720p, sharpened."), "best": ("Best", "Full size. The slowest.")}
    return {**catalog.options(), "off": bool(status.get("blender")), "guide_off": bool(status.get("mascot")),
            "qualities": [{"id": k, "name": n, "about": a} for k, (n, a) in qualities.items()],
            "places": [{"id": "left", "name": "Left"}, {"id": "centre", "name": "Middle"}, {"id": "right", "name": "Right"}],
            "on": list(CAN_HAVE_GUIDE),
            "guides": [c for c in catalog.CHARACTERS if cutout.available(c) is None]}
