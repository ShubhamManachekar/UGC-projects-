"""What a 3D shot asks for: plain names only, so a plan stays readable and editable."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

StageMove = Literal["static", "push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down",
                    "orbit", "parallax", "handheld", "snap_zoom", "vertigo", "rise"]
STAGE_MOVES: tuple[str, ...] = StageMove.__args__  # type: ignore[attr-defined]
Framing = Literal["wide", "medium", "close"]
FRAMINGS: tuple[str, ...] = Framing.__args__  # type: ignore[attr-defined]
Place = Literal["left", "centre", "right"]
PLACES: tuple[str, ...] = Place.__args__  # type: ignore[attr-defined]


class StageScene(BaseModel):
    """A set with the mascot in it, or the mascot alone to lay over a picture."""

    set: str = "study"                  # a file in scene/sets, see `ugc stage list`
    character: str = "jugnu"            # "" for an empty set
    emotion: str = "curious"
    emotion_to: str = ""                # the emotion it changes to during the shot
    light: str = ""                     # a light look; "" = the set's own
    light_to: str = ""                  # the look it changes to, at the same moment
    change_at: float = Field(0.45, ge=0.05, le=0.95)        # when both change, share of the shot
    camera: StageMove = "push_in"
    framing: Framing = "wide"
    amount: float = Field(1.0, ge=0.2, le=2.0)              # how far the camera travels
    turn: float = Field(0.0, ge=-180, le=180)               # degrees the mascot is turned away
    place: Place = "right"              # over a picture: where it stands

    @field_validator("set")
    @classmethod
    def _known_set(cls, value: str) -> str:
        from .catalog import sets

        if value not in sets():
            raise ValueError(f"no set called {value!r}; use one of {', '.join(sets())}")
        return value

    @field_validator("character")
    @classmethod
    def _known_character(cls, value: str) -> str:
        from .catalog import CHARACTERS

        if value and value not in CHARACTERS:
            raise ValueError(f"no character called {value!r}; use one of {', '.join(CHARACTERS)}")
        return value

    @field_validator("emotion", "emotion_to")
    @classmethod
    def _known_emotion(cls, value: str) -> str:
        from .catalog import emotions

        if value and value not in emotions():
            raise ValueError(f"no emotion called {value!r}; see `ugc stage list`")
        return value

    @field_validator("light", "light_to")
    @classmethod
    def _known_light(cls, value: str) -> str:
        from .catalog import LIGHTS

        if value and value not in LIGHTS:
            raise ValueError(f"no light look called {value!r}; use one of {', '.join(LIGHTS)}")
        return value
