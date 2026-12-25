"""A motion scene the director can ask for: drawn in code, rendered locally, free."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Renderer = Literal["three", "manim"]

# Neither renderer finds Hindi letters on Windows by itself, so both use the project's own font.
HINDI_FILE = Path(__file__).parents[1] / "app" / "static" / "fonts" / "AnekDevanagari-Bold.ttf"


def has_hindi(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


THREE_KINDS = ("windows", "debris", "bars", "stage")   # code-drawn 3D; stage = lit set (reel 22)
MANIM_KINDS = ("counter", "bars", "steps")       # animated numbers, charts and diagrams


class MotionPalette(BaseModel):
    bg: str = "#11131a"
    ink: str = "#f4f1ea"
    accent: str = "#ff5a36"


class MotionScene(BaseModel):
    """One scene. `values` and `labels` feed charts, counters and step diagrams."""

    renderer: Renderer
    kind: str
    title: str = ""
    subtitle: str = ""
    values: list[float] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    duration_sec: float = 4.0
    width: int = 1080
    height: int = 1920
    fps: int = 30
    palette: MotionPalette = Field(default_factory=MotionPalette)
    flat_background: bool = False   # plain palette.bg behind the scene, so it can be keyed out

    def kinds(self) -> tuple[str, ...]:
        return THREE_KINDS if self.renderer == "three" else MANIM_KINDS
