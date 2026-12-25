"""The shot plan format. One JSON file per video; docs/shot-plan.md describes every field.

A shot has one base layer (what fills the frame), optional overlay layers on top of it, one
camera move with timing and easing, the transition into the next shot, the named technique it
shows (reels 20 and 22), and who made it (crew worker) and why (director's reason).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from ..motion.models import MotionScene
from ..stage3d.models import StageScene

PLAN_VERSION = "1"

CameraMove = Literal[
    "static",      # locked off
    "push_in",     # slow zoom toward the subject
    "pull_out",    # zoom back to reveal
    "pan_left", "pan_right",
    "tilt_up", "tilt_down",
    "orbit",       # arc around the subject (real 3D orbit for Three.js, an arc move otherwise)
    "parallax",    # layers slide at different speeds, so flat pictures get depth
    "handheld",    # small organic shake, for proof and "caught on camera" moments
]
CAMERA_MOVES: tuple[str, ...] = CameraMove.__args__  # type: ignore[attr-defined]

Ease = Literal["linear", "ease_in", "ease_out", "ease_in_out"]
Transition = Literal["cut", "wipe", "light_sweep", "whip", "fade"]
TRANSITIONS: tuple[str, ...] = Transition.__args__  # type: ignore[attr-defined]
Role = Literal["base", "overlay", "foreground"]
# What kind of video it is. Explainers and technique videos name each technique on screen
# (rule Q36); a story or a music video never shows those labels, since they break the spell.
Genre = Literal["explainer", "technique", "story", "music"]
LABELLED_GENRES = ("explainer", "technique")


class Camera(BaseModel):
    move: CameraMove = "static"
    strength: float = Field(0.12, ge=0.0, le=0.6)   # zoom or travel, as a share of the frame
    ease: Ease = "ease_in_out"
    start: float = Field(0.0, ge=0.0, le=1.0)       # when the move starts, share of the shot
    end: float = Field(1.0, ge=0.0, le=1.0)         # when it settles
    shake_px: float = Field(0.0, ge=0.0, le=40.0)   # handheld amplitude at 1080 wide

    @model_validator(mode="after")
    def _order(self) -> Camera:
        if self.end <= self.start:
            raise ValueError("camera end must come after start")
        return self


class Layer(BaseModel):
    tool: str                                  # a name from ugc.director.tools.TOOLS
    role: Role = "base"
    text: str = ""                             # words for a card, or the subject of a picture
    prompt: str = ""                           # picture/clip prompt (named looks, rule Q35)
    source: str = ""                           # a file to use as is (footage, picture)
    motion: MotionScene | None = None          # for the three and manim tools
    stage: StageScene | None = None            # for the blender and mascot tools
    box: tuple[float, float, float] = (0.08, 0.30, 0.84)   # overlay x, y, width as frame shares
    key_background: bool = True                # overlays: drop a motion scene's flat background
    depth: float = Field(1.0, ge=0.0, le=4.0)  # parallax speed relative to the base layer


class PlannedShot(BaseModel):
    index: int
    beat: int | None = None                    # beat of the directed script it shows
    start: float
    end: float
    layers: list[Layer]
    camera: Camera = Field(default_factory=Camera)
    transition: Transition = "cut"             # how this shot hands over to the next one
    transition_sec: float = Field(0.0, ge=0.0, le=1.0)
    technique: str = ""                        # named technique shown, e.g. "Eased number roll"
    technique_note: str = ""                   # one plain line: what it does for the viewer
    step: str = ""                             # "02/05" step card (reel 22); "" for none
    source: str = ""                           # where the shot's claim comes from (rule Q32)
    worker: str = ""                           # crew member that made the asset
    reason: str = ""                           # why the director chose this tool and move
    fallback_from: str = ""                    # tool asked for but not available here

    @property
    def length(self) -> float:
        return round(self.end - self.start, 3)

    @property
    def base(self) -> Layer:
        return next(layer for layer in self.layers if layer.role == "base")

    @model_validator(mode="after")
    def _check(self) -> PlannedShot:
        if self.end <= self.start:
            raise ValueError(f"shot {self.index}: end must be after start")
        if sum(1 for layer in self.layers if layer.role == "base") != 1:
            raise ValueError(f"shot {self.index}: needs exactly one base layer")
        return self


class ShotPlan(BaseModel):
    version: str = PLAN_VERSION
    title: str = ""
    genre: Genre = "explainer"
    width: int = 1080
    height: int = 1920
    fps: int = 30
    music: str | None = None                   # own or free-licensed track (rule Q17)
    bpm: float | None = None
    beats: list[float] = Field(default_factory=list)   # beat grid the cuts snap to (rule Q6)
    shots: list[PlannedShot]
    notes: list[str] = Field(default_factory=list)      # fallbacks and other things to know

    @property
    def duration(self) -> float:
        return round(self.shots[-1].end, 3) if self.shots else 0.0

    @property
    def shows_labels(self) -> bool:
        return self.genre in LABELLED_GENRES

    def cuts(self) -> list[float]:
        return [s.start for s in self.shots[1:]]

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path: str | Path) -> ShotPlan:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))

    @classmethod
    def json_schema_text(cls) -> str:
        return json.dumps(cls.model_json_schema(), indent=2)
