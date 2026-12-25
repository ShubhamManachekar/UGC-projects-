"""Gemini Omni Flash image-to-video as a motion provider (`providers.motion: gemini_omni`).

Replaces Veo, whose preview models Google retired on Oct 22, 2026. About $0.10 per second at
720p, no free tier. Needs GEMINI_API_KEY or Google sign-in. The clip length is set by the model;
`duration_sec` is passed to the prompt as a hint.
"""
from __future__ import annotations

from pathlib import Path

from ...registry import register
from ...visuals.clips import omni_clip
from .base import MotionProvider


@register("motion", "gemini_omni")
class GeminiOmniMotion(MotionProvider):
    def render(self, *, image_path: Path, prompt: str, duration_sec: int, out_path: Path) -> Path:
        return omni_clip(f"{prompt}. About {duration_sec} seconds. Vertical 9:16, SFW.", out_path,
                         first_frame=image_path, aspect="9:16")
