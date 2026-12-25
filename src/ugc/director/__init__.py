"""The director's shot plan: which tool makes each shot, how the camera moves, how shots join,
and which crew member did the work.

    from ugc.director import plan_shots, render_plan
    plan = plan_shots(script, music="song.mp3")     # rule-based; the crew lead can rewrite it
    render_plan(plan, "out/preview.mp4")

The plan is plain JSON (docs/shot-plan.md) so other tools, such as the browser interface, can
read and edit it.
"""
from __future__ import annotations

from .plan import Camera, Layer, PlannedShot, ShotPlan
from .planner import plan_shots
from .tools import TOOLS, tool_status

__all__ = ["TOOLS", "Camera", "Layer", "PlannedShot", "ShotPlan", "plan_shots", "render_plan",
           "tool_status"]


def render_plan(plan: ShotPlan, out, **kwargs):
    from .render import render_plan as _render

    return _render(plan, out, **kwargs)
