"""Real 3D sets and the channel's mascot, rendered by Blender on this computer. Free.

    from ugc.stage3d import StageScene, render_clip, render_still
    scene = StageScene(set="train", emotion="nervous", emotion_to="shocked", light="flicker", camera="push_in")
    render_still(scene, 4.0, "look.png")        # one quick picture
    render_clip(scene, 4.0, "shot.mp4")         # the shot, on the graphics card when there is one

Blender itself isn't part of the project: `ugc stage` says how to install it.
"""
from __future__ import annotations

from .blender import available
from .models import StageScene

__all__ = ["StageScene", "available", "render_clip", "render_still"]


def render_clip(*args, **kwargs):
    from .render import render_clip as _clip

    return _clip(*args, **kwargs)


def render_still(*args, **kwargs):
    from .render import render_still as _still

    return _still(*args, **kwargs)
