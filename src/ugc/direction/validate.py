"""Hard checks on a directed script before anything is generated or shot.

Ideas from aslanzubairaev/reels-factory (MIT): a schema plus business rules run as a gate
(total length, visual = proof, cheapest reliable visual first). Code here is this repo's own.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from .humanize import find_tells
from .models import DirectedScript

MAX_TOTAL_SEC = 90
VISUALS = ("face", "screen", "slide", "motion", "photo", "clip")
AI_VISUALS = ("photo", "clip")
_NUMBER = re.compile(r"\d")


class Problem(BaseModel):
    level: str          # error | warn
    beat: int | None = None
    message: str


def validate_script(script: DirectedScript, *, max_total_sec: int = MAX_TOTAL_SEC,
                    brief: str = "") -> list[Problem]:
    out: list[Problem] = []
    total = script.est_duration()
    limit = min(max_total_sec, MAX_TOTAL_SEC)
    if total > limit:
        out.append(Problem(level="error", message=f"Runs about {total:.0f}s; the limit is {limit}s."))
    explicit = [b.duration_sec for b in script.beats if b.duration_sec]
    if explicit and len(explicit) == len(script.beats) and abs(sum(explicit) - total) > 0.5:
        out.append(Problem(level="error", message="Beat lengths don't add up to the total."))
    ai = 0
    for i, b in enumerate(script.beats):
        if b.visual and b.visual not in VISUALS:
            out.append(Problem(level="error", beat=i,
                               message=f"Unknown visual {b.visual!r}; use one of {', '.join(VISUALS)}."))
        if b.visual and b.visual != "face" and not (b.claim and b.visual_proof):
            out.append(Problem(level="error", beat=i,
                               message="A visual must prove something: fill in claim and visual_proof."))
        if b.visual == "motion":
            if b.motion is None:
                out.append(Problem(level="error", beat=i,
                                   message="A motion visual needs a scene: renderer, kind and title."))
            elif b.motion.kind not in b.motion.kinds():
                out.append(Problem(level="error", beat=i,
                                   message=f"{b.motion.renderer} has no scene {b.motion.kind!r}; use "
                                           f"one of {', '.join(b.motion.kinds())}."))
        if b.visual in AI_VISUALS:
            ai += 1
        nums = _NUMBER.findall(b.on_screen)
        if nums and brief and not any(tok in brief for tok in re.findall(r"\d[\d.,%]*", b.on_screen)):
            out.append(Problem(level="warn", beat=i,
                               message=f"On-screen number in {b.on_screen!r} isn't in the brief; "
                                       "show only numbers you can source."))
        for t in find_tells(b.vo):
            out.append(Problem(level="warn", beat=i, message=f"Sounds machine-written ({t.kind}: {t.text})."))
    if ai > max(1, len(script.beats) // 5):
        out.append(Problem(level="warn", message=f"{ai} AI pictures or clips; use at most one per five "
                                                 "beats and prefer face, screen or slide."))
    if sum(b.visual == "clip" for b in script.beats) > 1:
        out.append(Problem(level="warn", message="More than one AI clip; they're slow and paid."))
    for t in find_tells(script.caption):
        out.append(Problem(level="warn", message=f"Caption sounds machine-written ({t.kind}: {t.text})."))
    return out
