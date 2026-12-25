"""The rule-based director: picks a tool, layers and a camera move for every beat, from what
runs on this machine. The crew lead (Opus) can rewrite the plan; `enforce` then swaps any tool
that can't run here for its fallback, so a plan always renders.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..direction.models import Beat, BeatKind, DirectedScript, shows_number
from ..motion.models import MotionScene
from ..utils import existing_path
from . import beatsync, stage_pick
from .plan import Camera, Layer, PlannedShot, ShotPlan
from .tools import TOOLS, resolve, tool_status

# Pictures go to your Google sign-in first (no key, plan limits), then the paid APIs.
VISUAL_TO_TOOL = {"face": "speaker", "screen": "screen", "slide": "card", "photo": "antigravity_image",
                  "clip": "omni_clip"}

THREE_NAMES = {"stage": ("Lit set with a glowing core", "a warm light inside lights the stone around it"),
               "windows": ("Stacked pop-ups with overshoot", "windows land one by one and settle"),
               "debris": ("Rigid-body debris", "pieces fall, tumble and come to rest"),
               "bars": ("Orbiting 3D bars", "the camera circles as the bars grow")}
MANIM_NAMES = {"counter": ("Eased number roll", "the number counts up and slows as it lands"),
               "bars": ("Growing bar chart", "each bar rises to its value"),
               "steps": ("Step diagram build", "each step appears in order")}
MOVE_NAMES = {"push_in": "Slow push-in", "pull_out": "Pull-back reveal", "pan_left": "Lateral pan",
              "pan_right": "Lateral pan", "tilt_up": "Tilt reveal", "tilt_down": "Tilt reveal",
              "orbit": "Orbit move", "parallax": "Two-layer parallax", "handheld": "Handheld shake",
              "static": "Locked-off frame"}
ITEM_MOVES = ("pan_left", "tilt_up", "pan_right", "push_in")
ALT_MOVES = ("push_in", "pan_left", "pan_right", "tilt_up", "pull_out", "tilt_down")

# Which crew member makes each kind of asset (see director/crew.py ROUTES).
MAKER = {"card": "haiku", "blender": "sonnet", "three": "sonnet", "manim": "sonnet", "gemini_image": "gemini",
         "antigravity_image": "gemini", "openai_image": "chatgpt", "codex_image": "chatgpt",
         "omni_clip": "gemini"}

_NUM = re.compile(r"(?<!\w)([-\u2212]?\d[\d,]*\.?\d*)")


def first_number(text: str) -> float | None:
    m = _NUM.search(text or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", "").replace("\u2212", "-"))
    except ValueError:
        return None


MEDIA = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"}


def picture_layers(text: str) -> list[str]:
    """Files to use for a beat: one file, or a folder of pictures used as layers back to front
    (sorted by name: 0_back.png, 1_mid.png, 2_front.png)."""
    p = existing_path(text)
    if p is None:
        return []
    if p.is_file() and p.suffix.lower() in MEDIA:
        return [str(p)]
    if p.is_dir():
        return [str(f) for f in sorted(p.iterdir()) if f.suffix.lower() in MEDIA]
    return []


def _is_file(text: str) -> bool:
    return bool(picture_layers(text))


# Words in a beat that ask for a camera move, so the move matches what the shot says.
MOVE_WORDS = (("push_in", ("push in", "push-in", "zoom in", "closer")),
              ("pull_out", ("pull back", "pull out", "zoom out", "reveal")),
              ("parallax", ("parallax", "layers", "depth")),
              ("orbit", ("orbit", "circle around", "around it")),
              ("handheld", ("handheld", "hand-held", "caught on camera")),
              ("tilt_up", ("tilt up", "look up")), ("tilt_down", ("tilt down", "look down")),
              ("pan_left", ("pan left",)), ("pan_right", ("pan right", "pan across")))


def move_from_text(*texts: str) -> str | None:
    blob = " ".join(t.lower() for t in texts if t)
    for move, words in MOVE_WORDS:
        if any(w in blob for w in words):
            return move
    return None


def wanted_tool(beat: Beat, footage: dict[str, str]) -> tuple[str, str]:
    """(tool the director wants, why), before checking what runs here."""
    if _is_file(beat.broll):
        return "picture", "you supplied this file"
    if beat.visual == "motion" and beat.motion:
        return beat.motion.renderer, "the script asks for a scene drawn in code"
    if beat.visual in VISUAL_TO_TOOL:
        return VISUAL_TO_TOOL[beat.visual], f"the script asks for a {beat.visual}"
    if beat.kind == BeatKind.HOOK:
        if shows_number(beat.on_screen):
            return "manim", "a number in the hook reads best as a counter"
        return "three", "a moving 3D scene stops the scroll in the first second"
    if shows_number(beat.on_screen):
        return "manim", "a figure lands harder when it counts up"
    if beat.kind == BeatKind.PROOF:
        if "screen" in footage:
            return "screen", "proof is clearest as the real screen"
        return "antigravity_image", "proof needs a picture of the thing itself"
    if beat.kind == BeatKind.CTA and "speaker" in footage:
        return "speaker", "the ask lands better from a face"
    return "card", "a short headline card keeps the list moving"


# A scene of one renderer redrawn by the other: same kind where both have it, otherwise the
# nearest kind that invents nothing (no counter without a number from the script).
_SAME = {"bars": "bars"}


def convert_scene(spec: MotionScene, tool: str, text: str = "") -> MotionScene:
    """`spec` redrawn by `tool` ("three" or "manim") without making up a statistic."""
    spec = spec.model_copy(update={"renderer": tool})
    if spec.kind in spec.kinds():
        return spec
    if tool == "manim":
        if spec.values and spec.kind in _SAME:
            spec.kind = _SAME[spec.kind]
        elif len(spec.values) == 1:
            spec.kind = "counter"
        else:
            spec.kind = "steps"
            spec.labels = spec.labels or [spec.title or text or " "]
            spec.values = []
    else:
        spec.kind = "bars" if spec.values and len(spec.values) > 1 else "stage"
    return spec


def motion_for(tool: str, beat: Beat, width: int, height: int, length: float) -> MotionScene:
    if beat.motion:
        spec = beat.motion.model_copy()
    elif tool == "manim":
        n = first_number(beat.on_screen)
        # The counter shows the number; the line under it keeps the whole claim with its unit
        # ("40% faster"), so the animation never changes what the statistic says.
        spec = MotionScene(renderer="manim", kind="counter" if n is not None else "steps",
                           title=beat.label or "", values=[n] if n is not None else [],
                           labels=[beat.on_screen] if n is not None else
                           [beat.on_screen or beat.vo[:30]])
    else:
        kind = {BeatKind.PAYOFF: "bars", BeatKind.HOOK: "stage"}.get(beat.kind, "debris")
        spec = MotionScene(renderer="three", kind=kind, title=beat.on_screen,
                           subtitle=beat.label)
    spec = convert_scene(spec, tool, beat.on_screen or beat.vo)
    spec.width, spec.height, spec.duration_sec = width, height, round(length + 0.6, 2)
    return spec


def choose_camera(beat: Beat, tool: str, has_overlay: bool, n_item: int, prev: str | None) -> Camera:
    k = beat.kind
    asked = move_from_text(beat.shot, beat.on_screen)
    if asked:                                   # the shot or its words name the move
        strength = {"push_in": 0.14, "pull_out": 0.16, "parallax": 0.10, "orbit": 0.12,
                    "handheld": 0.05}.get(asked, 0.12)
        return Camera(move=asked, strength=strength, shake_px=9 if asked == "handheld" else 0)
    if has_overlay and TOOLS[tool].makes == "picture":
        cam = Camera(move="parallax", strength=0.10)
    elif tool in ("three", "manim"):
        cam = Camera(move="push_in", strength=0.06, ease="ease_out")   # the scene moves itself
    elif k == BeatKind.HOOK:
        cam = Camera(move="push_in", strength=0.18, ease="ease_out", end=0.6)
    elif k == BeatKind.PROOF:
        cam = (Camera(move="push_in", strength=0.06) if tool == "screen"
               else Camera(move="handheld", strength=0.05, shake_px=9))
    elif k == BeatKind.PAYOFF:
        cam = Camera(move="pull_out", strength=0.16)
    elif k == BeatKind.CTA:
        cam = Camera(move="push_in", strength=0.05)
    elif k == BeatKind.ITEM:
        cam = Camera(move=ITEM_MOVES[n_item % len(ITEM_MOVES)], strength=0.12)
    else:
        cam = Camera(move="pan_right", strength=0.10)
    if prev and cam.move == prev:
        alt = next(m for m in ALT_MOVES if m != prev)
        cam = cam.model_copy(update={"move": alt})
    return cam


def technique_for(tool: str, spec: MotionScene | None, cam: Camera) -> tuple[str, str]:
    if tool == "three" and spec:
        return THREE_NAMES.get(spec.kind, ("3D scene", ""))
    if tool == "blender":
        return stage_pick.technique(cam)
    if tool == "manim" and spec:
        return MANIM_NAMES.get(spec.kind, ("Animated diagram", ""))
    name = MOVE_NAMES[cam.move]
    notes = {"parallax": "the front layer slides faster, so the picture gets depth",
             "handheld": "a small shake makes it feel caught on camera",
             "pull_out": "pulling back shows the whole result",
             "push_in": "moving closer tells you where to look",
             "tilt_up": "tilting up shows what sits above", "tilt_down": "tilting down lands on the detail",
             "pan_left": "the frame travels sideways across the scene",
             "pan_right": "the frame travels sideways across the scene",
             "orbit": "circling the subject shows it from more than one side",
             "static": "a still frame lets the words land"}
    return name, notes.get(cam.move, "the frame keeps moving so the eye stays with it")


def plan_shots(script: DirectedScript, *, footage: dict[str, str] | None = None,
               music: str | None = None, bpm: float | None = None, width: int = 1080,
               height: int = 1920, fps: int = 30, status: dict[str, str | None] | None = None,
               step_cards: bool = True, beats: list[float] | None = None,
               genre: str = "explainer") -> ShotPlan:
    footage = {k: v for k, v in (footage or {}).items() if v}
    status = status if status is not None else tool_status()
    notes: list[str] = []

    starts, t = [], 0.0
    for b in script.beats:
        starts.append(round(t, 3))
        t += b.est_duration()
    total = round(t, 3)
    grid: list[float] = list(beats or [])
    if music and not grid and Path(music).is_file():
        bpm, grid, how = beatsync.detect(music, bpm=bpm)
        notes.append(f"Beat grid from {how}: {len(grid)} beats at {bpm:.0f} BPM.")
    if grid:
        starts = [0.0, *beatsync.snap(starts[1:], grid, end=total)]

    items = [i for i, b in enumerate(script.beats) if b.kind == BeatKind.ITEM]
    shots: list[PlannedShot] = []
    prev_move: str | None = None
    for i, beat in enumerate(script.beats):
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else total
        length = end - start
        want, why = wanted_tool(beat, footage)
        stage = stage_pick.scene_for(beat, want, status, genre, i, len(script.beats), prev_move,
                                     shots[-1].base.stage if shots else None)
        if stage:
            want, why = "blender", stage_pick.why(stage)
        files = picture_layers(beat.broll)
        source = files[0] if files else footage.get(want, "")
        tool, swapped = resolve(want, status, has_source=bool(source))
        if swapped:
            notes.append(f"Shot {i + 1}: {swapped}; used {tool}.")
        spec = motion_for(tool, beat, width, height, length) if tool in ("three", "manim") else None
        base = Layer(tool=tool, text=beat.on_screen or beat.vo,
                     prompt="" if files else beat.broll,
                     source=source if TOOLS[tool].needs_source else "", motion=spec,
                     stage=stage if tool == "blender" else None)
        layers = [base]
        if tool == "picture":
            layers += [Layer(tool="picture", role="foreground", source=f, depth=min(float(d), 4.0))
                       for d, f in enumerate(files[1:], start=1)]
        n = first_number(beat.on_screen)
        guide = stage_pick.guide_for(beat, tool, status)
        if guide:                               # the words name the mascot, so it joins the picture
            layers.append(guide)
        if (n is not None and not guide and tool not in ("manim", "three", "blender") and status.get("manim") is None):
            layers.append(Layer(tool="manim", role="overlay", box=(0.10, 0.02, 0.80),
                                # over a picture the headline above keeps the claim's words
                                motion=MotionScene(renderer="manim", kind="counter", values=[n],
                                                   title=beat.label, width=width, height=height,
                                                   duration_sec=round(length + 0.6, 2))))
        cam = choose_camera(beat, tool, len(layers) > 1, items.index(i) if i in items else 0,
                            prev_move)
        if tool == "blender":
            cam = stage_pick.camera_of(layers[0].stage)
        prev_move = cam.move
        tech, note = technique_for(tool, spec, cam)
        nxt = script.beats[i + 1] if i + 1 < len(script.beats) else None
        if nxt is None:
            trans, tsec = "cut", 0.0
        elif nxt.kind == BeatKind.PAYOFF:
            trans, tsec = "wipe", 0.5             # before/after reveal (reel 20)
        elif beat.kind == BeatKind.ITEM and nxt.kind == BeatKind.ITEM:
            trans, tsec = "light_sweep", 0.4      # step to step (reel 22)
        else:
            trans, tsec = "cut", 0.0
        step = (script.counter_for(i) if step_cards and genre in ("explainer", "technique")
                and len(items) >= 2 else "")
        shots.append(PlannedShot(
            index=i, beat=i, start=start, end=end, layers=layers, camera=cam, transition=trans,
            transition_sec=tsec, technique=tech, technique_note=note, step=step,
            source=beat.source,
            worker=MAKER.get(tool, ""), reason=why if not swapped else f"{why}; {swapped}",
            fallback_from=want if swapped else ""))
    return ShotPlan(title=script.title, genre=genre, width=width, height=height, fps=fps, music=music,
                    bpm=bpm, beats=grid, shots=shots, notes=notes)


def enforce(plan: ShotPlan, status: dict[str, str | None] | None = None) -> ShotPlan:
    """Swap every layer whose tool can't run here for its fallback; note each swap."""
    status = status if status is not None else tool_status()
    plan = plan.model_copy(deep=True)
    for shot in plan.shots:
        kept = []
        for layer in shot.layers:
            if layer.tool not in TOOLS and layer.role != "base":
                plan.notes.append(f"Shot {shot.index + 1}: dropped unknown tool {layer.tool}.")
                continue
            tool, swapped = resolve(layer.tool, status, has_source=bool(layer.source))
            if swapped:
                if layer.role != "base" and tool == "card":
                    plan.notes.append(f"Shot {shot.index + 1}: dropped overlay, {swapped}.")
                    continue
                plan.notes.append(f"Shot {shot.index + 1}: {swapped}; used {tool}.")
                shot.fallback_from = shot.fallback_from or layer.tool
                layer = layer.model_copy(update={"tool": tool, "stage": None})
                if tool in ("three", "manim") and (layer.motion is None or
                                                   layer.motion.renderer != tool):
                    spec = layer.motion or MotionScene(renderer=tool, kind="steps",
                                                       labels=[layer.text or " "])
                    layer = layer.model_copy(update={"motion": convert_scene(spec, tool, layer.text)})
            if tool == "blender":               # one camera for both: the set's own move decides
                layer = layer.model_copy(update={"stage": stage_pick.with_move(layer.stage, shot.camera)})
                shot.camera = stage_pick.camera_of(layer.stage)
            elif tool == "mascot":
                layer = layer.model_copy(update={"stage": stage_pick.with_move(layer.stage, None)})
                if why := stage_pick.cutout.can_play(layer.stage):
                    plan.notes.append(f"Shot {shot.index + 1}: {why}; left the mascot out.")
                    continue
            kept.append(layer)
        shot.layers = kept
        relabel(shot)
    return plan


def relabel(shot: PlannedShot) -> None:
    """Keep a camera-move label in step with the move the shot really makes."""
    names = set(MOVE_NAMES.values())
    if shot.technique in names and shot.technique != MOVE_NAMES[shot.camera.move]:
        tool = shot.base.tool
        shot.technique, shot.technique_note = technique_for(
            tool, shot.base.motion if tool in ("three", "manim") else None, shot.camera)
