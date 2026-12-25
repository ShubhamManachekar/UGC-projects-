"""Motion scenes drawn in code: Three.js for 3D pieces (windows piling up, debris, 3D bars) and
Manim for animated numbers, charts and step diagrams. Both render locally and cost nothing.

    from ugc.motion import MotionScene, render_motion
    render_motion(MotionScene(renderer="manim", kind="counter", title="Saved", values=[1240]),
                  "out/counter.mp4")
"""
from __future__ import annotations

from pathlib import Path

from .models import MANIM_KINDS, THREE_KINDS, MotionPalette, MotionScene

RENDERERS = ("three", "manim")


def availability() -> dict[str, str | None]:
    """Each renderer mapped to None (ready) or the reason it can't run here."""
    from . import manim_scenes, three

    return {"three": three.available(), "manim": manim_scenes.available()}


def render_motion(spec: MotionScene, out: str | Path) -> Path:
    """Render one scene to an MP4 and return its path."""
    if spec.kind not in spec.kinds():
        raise ValueError(f"{spec.renderer} has no scene {spec.kind!r}; use one of {', '.join(spec.kinds())}")
    out = Path(out)
    if spec.renderer == "three":
        from .three import render_three

        return render_three(spec, out)
    from .manim_scenes import render_manim

    return render_manim(spec, out)


__all__ = ["MANIM_KINDS", "RENDERERS", "THREE_KINDS", "MotionPalette", "MotionScene",
           "availability", "render_motion"]
