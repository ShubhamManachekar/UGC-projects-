"""The rule-based director: picks a tool, layers and a camera move for every beat, from what
runs on this machine. The crew lead (Opus) can rewrite the plan; `enforce` then swaps any tool
that can't run here for its fallback, so a plan always renders.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..direction.models import Beat, BeatKind, DirectedScript, shows_number
from ..motion.models import MotionScene
from . import beatsync
from .plan import Camera, Layer, PlannedShot, ShotPlan
from .tools import TOOLS, resolve, tool_status

VISUAL_TO_TOOL = {"face": "speaker", "screen": "screen", "slide": "card", "photo": "gemini_image",
                  "clip": "omni_clip"}

THREE_NAMES = {"windows": ("Stacked pop-ups with overshoot", "windows land one by one and settle"),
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
MAKER = {"card": "haiku", "three": "sonnet", "manim": "sonnet", "gemini_image": "gemini",
         "antigravity_image": "gemini", "openai_image": "chatgpt", "codex_image": "chatgpt",
         "omni_clip": "gemini"}

_NUM = re.compile(r"(\d[\d,]*\.?\d*)")


def first_number(text: str) -> float | None:
    m = _NUM.search(text or "")
    if not m:
        return None
    try:
        return float(m.group(1).replace(",", ""))
    except ValueError:
        return None


def _is_file(text: str) -> bool:
    return bool(text) and Path(text).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".mp4",
                                                         ".mov", ".webm"} and Path(text).is_file()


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
        return "gemini_image", "proof needs a picture of the thing itself"
    if beat.kind == BeatKind.CTA and "speaker" in footage:
        return "speaker", "the ask lands better from a face"
    return "card", "a short headline card keeps the list moving"


def motion_for(tool: str, beat: Beat, width: int, height: int, length: float) -> MotionScene:
    if beat.motion:
        spec = beat.motion.model_copy()
    elif tool == "manim":
        n = first_number(beat.on_screen)
        spec = MotionScene(renderer="manim", kind="counter" if n is not None else "steps",
                           title=beat.label or "", values=[n] if n is not None else [],
                           labels=[] if n is not None else [beat.on_screen or beat.vo[:30]])
    else:
        kind = "bars" if beat.kind == BeatKind.PAYOFF else "debris"
        spec = MotionScene(renderer="three", kind=kind, title=beat.on_screen,
                           subtitle=beat.label)
    spec.renderer = tool  # type: ignore[assignment]
    if spec.kind not in spec.kinds():
        spec.kind = spec.kinds()[0]
    spec.width, spec.height, spec.duration_sec = width, height, round(length + 0.6, 2)
    return spec


def choose_camera(beat: Beat, tool: str, has_overlay: bool, n_item: int, prev: str | None) -> Camera:
    k = beat.kind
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
    if tool == "manim" and spec:
        return MANIM_NAMES.get(spec.kind, ("Animated diagram", ""))
    name = MOVE_NAMES[cam.move]
    notes = {"parallax": "the front layer slides faster, so the picture gets depth",
             "handheld": "a small shake makes it feel caught on camera",
             "pull_out": "pulling back shows the whole result",
             "push_in": "moving closer tells you where to look"}
    return name, notes.get(cam.move, "the frame keeps moving so the eye stays with it")


def plan_shots(script: DirectedScript, *, footage: dict[str, str] | None = None,
               music: str | None = None, bpm: float | None = None, width: int = 1080,
               height: int = 1920, fps: int = 30, status: dict[str, str | None] | None = None,
               step_cards: bool = True, beats: list[float] | None = None) -> ShotPlan:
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
        starts = [0.0, *beatsync.snap(starts[1:], grid)]

    items = [i for i, b in enumerate(script.beats) if b.kind == BeatKind.ITEM]
    shots: list[PlannedShot] = []
    prev_move: str | None = None
    for i, beat in enumerate(script.beats):
        start = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else total
        length = end - start
        want, why = wanted_tool(beat, footage)
        source = beat.broll if _is_file(beat.broll) else footage.get(want, "")
        tool, swapped = resolve(want, status, has_source=bool(source))
        if swapped:
            notes.append(f"Shot {i + 1}: {swapped}; used {tool}.")
        spec = motion_for(tool, beat, width, height, length) if tool in ("three", "manim") else None
        base = Layer(tool=tool, text=beat.on_screen or beat.vo, prompt=beat.broll if not
                     _is_file(beat.broll) else "", source=source if TOOLS[tool].needs_source else "",
                     motion=spec)
        layers = [base]
        n = first_number(beat.on_screen)
        if (n is not None and tool not in ("manim", "three") and status.get("manim") is None):
            layers.append(Layer(tool="manim", role="overlay", box=(0.10, 0.02, 0.80),
                                motion=MotionScene(renderer="manim", kind="counter", values=[n],
                                                   title=beat.label, width=width, height=height,
                                                   duration_sec=round(length + 0.6, 2))))
        cam = choose_camera(beat, tool, len(layers) > 1, items.index(i) if i in items else 0,
                            prev_move)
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
        step = script.counter_for(i) if step_cards and len(items) >= 2 else ""
        shots.append(PlannedShot(
            index=i, beat=i, start=start, end=end, layers=layers, camera=cam, transition=trans,
            transition_sec=tsec, technique=tech, technique_note=note, step=step,
            worker=MAKER.get(tool, ""), reason=why if not swapped else f"{why}; {swapped}",
            fallback_from=want if swapped else ""))
    return ShotPlan(title=script.title, width=width, height=height, fps=fps, music=music,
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
                layer = layer.model_copy(update={"tool": tool})
                if tool in ("three", "manim") and (layer.motion is None or
                                                   layer.motion.renderer != tool):
                    spec = (layer.motion or MotionScene(renderer=tool, kind="counter"))
                    spec = spec.model_copy(update={"renderer": tool})
                    if spec.kind not in spec.kinds():
                        spec.kind = spec.kinds()[0]
                    layer = layer.model_copy(update={"motion": spec})
            kept.append(layer)
        shot.layers = kept
    return plan
