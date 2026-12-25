"""One place that knows how to read a shot: which tool draws it and how the camera moves.

The interface asks this module, never the script models directly. When the director's plan
gains fields of its own (`camera`, `worker`, more tools), they show up here without changes to
the screens: known fields are read when the model has them, and guessed from the shot's
camera note when it doesn't.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from ..direction.models import Beat, DirectedScript
from ..direction.validate import AI_VISUALS, VISUALS
from ..motion.models import MotionScene
from ..visuals.broll import wants_broll

# id -> (name, what it means, does making one cost money)
TOOLS: dict[str, tuple[str, str, bool]] = {
    "face": ("You on camera", "Your own clip fills the frame. Nothing is made.", False),
    "screen": ("Screen recording", "A recording or screenshot that you add.", False),
    "slide": ("Word card", "A designed card with the key words, made on this PC.", False),
    "motion": ("Drawn animation", "Charts, counters or 3D shapes drawn in code on this PC.", False),
    "photo": ("AI picture", "A picture made by Gemini or ChatGPT.", True),
    "clip": ("AI video clip", "A picture that Gemini turns into a short moving clip.", True),
}

# id -> (name, what the viewer feels, words that mean it in a camera note)
CAMERA: dict[str, tuple[str, str, str]] = {
    "still": ("Hold still", "Calm. Lets the words land.", r"\b(static|locked|still|tripod|hold)\b"),
    "push_in": ("Push in", "Moves closer. Says: this matters.",
                r"\bpush[- ]?in\b|\bdolly in\b|\bzoom[- ]?in\b|\blean in\b|\bcloser\b|\bpush\b"),
    "pull_out": ("Pull out", "Moves back. Shows the bigger picture.",
                 r"\bpull[- ]?(out|back)\b|\bdolly out\b|\bzoom[- ]?out\b"),
    "punch_in": ("Punch in", "Jumps closer in one cut. Wakes people up.",
                 r"\bpunch[- ]?in\b|\bsnap\b|\bcrash zoom\b"),
    "pan": ("Pan", "Slides sideways. Reveals what's next.", r"\bpan(s|ning)?\b|\bslide\b|\btruck\b"),
    "tilt": ("Tilt", "Moves up or down. Shows height or scale.", r"\btilt\b|\bpedestal\b"),
    "orbit": ("Orbit", "Circles around. Makes a thing feel solid.", r"\borbit\b|\barc\b|\bcircl"),
    "parallax": ("Parallax", "Front and back move apart. Adds depth to a flat picture.", r"\bparallax\b"),
    "handheld": ("Handheld", "Small shakes. Feels live and close.", r"\bhand[- ]?held\b|\bshak"),
}
_ALIAS = {"zoom": "push_in", "zoom_in": "push_in", "zoom_out": "pull_out", "push": "push_in",
          "static": "still", "none": "still", "dolly_in": "push_in", "dolly_out": "pull_out"}

KIND_NAMES = {"hook": "Hook", "setup": "Setup", "item": "Point", "proof": "Proof",
              "payoff": "Payoff", "cta": "Ask"}

CAMERA_FIELD = next((f for f in ("camera", "camera_move") if f in Beat.model_fields), None)


def camera_of(beat: Beat) -> dict[str, Any]:
    """The shot's camera move, and whether it is a real setting or only a note for the shoot."""
    raw = getattr(beat, CAMERA_FIELD, None) if CAMERA_FIELD else None
    if raw is not None and not isinstance(raw, str):
        raw = raw if isinstance(raw, dict) else raw.model_dump(mode="json")
        raw = raw.get("move") or raw.get("type") or raw.get("kind")
    if raw:
        move = _move_id(str(raw))
        return {"move": move, "name": CAMERA[move][0] if move in CAMERA else str(raw), "source": "plan"}
    found = [(m.start(), move) for move, (_n, _why, pattern) in CAMERA.items()
             if (m := re.search(pattern, beat.shot or "", re.IGNORECASE))]
    if not found:
        return {"move": "", "name": "", "source": ""}
    move = min(found)[1]                       # the note's first move is the one that counts
    return {"move": move, "name": CAMERA[move][0], "source": "note"}


def _move_id(raw: str) -> str:
    move = re.sub(r"[\s-]+", "_", raw.strip().lower())
    return _ALIAS.get(move, move)


def tool_of(beat: Beat) -> str:
    """The tool a shot uses now: the planned one, else what `ugc visuals` would do with it."""
    if beat.visual:
        return beat.visual
    return "auto" if wants_broll(beat.kind) else "face"


def describe(script: DirectedScript) -> list[dict[str, Any]]:
    shots, t = [], 0.0
    known = {"kind", "vo", "on_screen", "label", "shot", "broll", "visual", "claim", "visual_proof",
             "source", "sfx", "duration_sec", "motion"}
    for i, beat in enumerate(script.beats):
        secs = beat.est_duration()
        data = beat.model_dump(mode="json")
        shots.append({
            **{k: data.get(k) for k in known},
            "index": i, "start": round(t, 2), "seconds": round(secs, 2),
            "kind_name": KIND_NAMES.get(data["kind"], str(data["kind"]).title()),
            "counter": script.counter_for(i), "tool": tool_of(beat),
            "tool_name": TOOLS[tool_of(beat)][0] if tool_of(beat) in TOOLS else "Picture",
            "cost": "paid" if tool_of(beat) in AI_VISUALS else "free", "camera": camera_of(beat),
            "worker": str(getattr(beat, "worker", "") or ""),
            "extra": {k: v for k, v in data.items()
                      if k not in known and k not in ("worker", CAMERA_FIELD) and v not in (None, "", [], {})},
        })
        t += secs
    return shots


def catalogue(ready: Callable[[str], bool]) -> dict[str, Any]:
    """What you can pick for a shot filmed on camera, and why some of it can't be picked yet."""
    needs = {"photo": ("gemini", "openai"), "clip": ("gemini",), "motion": ("three", "manim")}
    tools = [{"id": "", "name": "Decide for me", "about": "A picture if one is needed, otherwise you on camera.",
              "cost": "free", "off": ""}]
    for v in VISUALS:
        name, about = TOOLS.get(v, (v.replace("_", " ").capitalize(), ""))[:2]
        off = v in needs and not any(ready(n) for n in needs[v])
        tools.append({"id": v, "name": name, "about": about, "cost": "paid" if v in AI_VISUALS else "free",
                      "off": "" if not off else "Not installed yet, see Tools" if v == "motion"
                      else "Not signed in, see Tools"})
    return {"tools": tools, "camera": [{"id": k, "name": n, "about": why} for k, (n, why, _p) in CAMERA.items()],
            "transitions": [], "camera_renders": CAMERA_FIELD is not None}


def set_tool(beat: Beat, visual: str) -> None:
    """Pick a visual, and fill in what the script check wants to know about it."""
    if visual not in ("", *VISUALS):
        raise ValueError(f"There's no tool called {visual}.")
    beat.visual = visual
    if visual:
        beat.visual_proof = beat.visual_proof or beat.broll or beat.on_screen
        beat.claim = beat.claim or beat.vo
    if visual != "motion":
        beat.motion = None
    elif beat.motion is None:
        beat.motion = MotionScene(renderer="manim", kind="steps", title=beat.on_screen)


def set_move(beat: Beat, move: str) -> None:
    """Put the move at the front of the filming note, in place of one put there before."""
    if move not in ("", *CAMERA):
        raise ValueError(f"There's no camera move called {move}.")
    names = "|".join(name for name, _why, _p in CAMERA.values())
    rest = re.sub(rf"^({names})\.\s*", "", beat.shot or "", flags=re.IGNORECASE)
    beat.shot = f"{CAMERA[move][0]}. {rest}".strip() if move else rest
