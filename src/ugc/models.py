"""Core data models for a unit of content as it moves through the pipeline."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Status(str, Enum):
    NEW = "new"
    TREND_PICKED = "trend_picked"
    SCRIPTED = "scripted"
    ASSETS_READY = "assets_ready"
    ASSEMBLED = "assembled"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    FAILED = "failed"
    REJECTED = "rejected"


class Trend(BaseModel):
    title: str
    source: str
    score: float = 0.0
    hashtags: list[str] = Field(default_factory=list)
    audio_hint: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class Script(BaseModel):
    hook: str
    body: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    shot_list: list[str] = Field(default_factory=list)
    voiceover: str
    # Channel-specific extras (e.g. YouTube title/description/tags)
    youtube_title: str | None = None
    youtube_description: str | None = None
    youtube_tags: list[str] = Field(default_factory=list)


class Assets(BaseModel):
    persona_image: str | None = None     # path
    voiceover_audio: str | None = None    # path
    clips: list[str] = Field(default_factory=list)  # paths (lipsync and/or motion)


class ContentItem(BaseModel):
    id: str
    channel: str
    status: Status = Status.NEW
    created_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)

    trend: Trend | None = None
    script: Script | None = None
    assets: Assets = Field(default_factory=Assets)
    final_video: str | None = None        # path to assembled mp4
    published_ref: str | None = None      # remote id / url after publish
    error: str | None = None
    notes: list[str] = Field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = _now()
