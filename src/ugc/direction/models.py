"""Data models for directed scripts and reference-reel breakdowns.

A *directed script* is a script plus direction: every beat says what is spoken, what is on
screen, how it is shot and how long it runs. The editor turns one into a timeline.
"""
from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from ..models import Script
from ..motion.models import MotionScene

_STAT = re.compile(r"\d[\d,.]*\s*(%|x\b|k\b|m\b|lakh|crore)|[$₹€£]\s*\d|\d{2,}", re.IGNORECASE)


def shows_number(text: str) -> bool:
    """True when on-screen text states a figure (40%, ₹500, 1,240, 3x), not a small list count."""
    return bool(_STAT.search(text or ""))


# Average speaking pace for short-form voiceover (words per minute).
DEFAULT_WPM = 155


class BeatKind(str, Enum):
    HOOK = "hook"
    SETUP = "setup"
    ITEM = "item"          # one entry of a numbered list ("Number one ...")
    PROOF = "proof"        # demo, screen recording, result
    PAYOFF = "payoff"
    CTA = "cta"


class Template(str, Enum):
    """Edit styles. `split_listicle` is the top-panel / bottom-speaker layout with a 01/05 counter."""

    SPLIT_LISTICLE = "split_listicle"
    TALKING_HEAD = "talking_head"


class Beat(BaseModel):
    kind: BeatKind = BeatKind.SETUP
    vo: str                                    # exact words spoken
    on_screen: str = ""                        # headline shown in the panel / as a title
    label: str = ""                            # small sub-label (e.g. a repo or product name)
    shot: str = ""                             # camera direction: framing, move, energy
    broll: str = ""                            # what the top panel / cutaway shows; may be a file path
    sfx: str = ""                              # e.g. "whoosh", "pop" (file supplied by the user)
    # Visual = proof (idea from aslanzubairaev/reels-factory, MIT): what fills the panel and
    # what it proves. Cheapest, most reliable first: face < screen < slide < motion < photo < clip.
    # motion = a scene drawn in code (Three.js 3D or Manim numbers/diagrams), free and local.
    visual: str = ""                           # face | screen | slide | motion | photo | clip ("" = old)
    claim: str = ""                            # the statement this visual has to prove
    visual_proof: str = ""                     # what the viewer sees that proves it
    source: str = ""                           # where a proof or number comes from, shown on screen
    duration_sec: float | None = None          # explicit length; otherwise estimated from vo
    motion: MotionScene | None = None          # for visual "motion": a scene drawn in code

    def est_duration(self, wpm: int = DEFAULT_WPM) -> float:
        if self.duration_sec:
            return float(self.duration_sec)
        return max(1.0, round(word_count(self.vo) / wpm * 60, 2))


class DirectedScript(BaseModel):
    title: str
    template: Template = Template.SPLIT_LISTICLE
    hook_style: str = ""                       # which hook formula was used
    beats: list[Beat]
    caption: str = ""
    hashtags: list[str] = Field(default_factory=list)
    comment_keyword: str = ""                  # "Comment DIRECTOR and I'll send ..."
    music_mood: str = ""
    youtube_title: str | None = None
    youtube_description: str | None = None
    youtube_tags: list[str] = Field(default_factory=list)

    @property
    def items(self) -> list[Beat]:
        return [b for b in self.beats if b.kind == BeatKind.ITEM]

    def counter_for(self, index: int) -> str:
        """'02/05' for the 2nd of 5 list items, '' for beats that are not items."""
        beat = self.beats[index]
        if beat.kind != BeatKind.ITEM:
            return ""
        items = self.items
        pos = next(i for i, b in enumerate(items) if b is beat) + 1
        return f"{pos:02d}/{len(items):02d}"

    def voiceover(self) -> str:
        return " ".join(b.vo.strip() for b in self.beats if b.vo.strip())

    def est_duration(self, wpm: int = DEFAULT_WPM) -> float:
        return round(sum(b.est_duration(wpm) for b in self.beats), 2)

    def all_text(self) -> str:
        parts = [self.title, self.caption, " ".join(self.hashtags)]
        for b in self.beats:
            parts += [b.vo, b.on_screen, b.label, b.shot, b.broll]
        return " ".join(p for p in parts if p)

    def to_script(self) -> Script:
        """Down-convert to the pipeline's plain Script (keeps the existing stages working)."""
        hook = self.beats[0].vo if self.beats else ""
        return Script(
            hook=hook,
            body="\n".join(b.on_screen or b.vo for b in self.beats),
            caption=self.caption,
            hashtags=self.hashtags,
            shot_list=[b.shot for b in self.beats if b.shot],
            voiceover=self.voiceover(),
            youtube_title=self.youtube_title,
            youtube_description=self.youtube_description,
            youtube_tags=self.youtube_tags,
        )


class Shot(BaseModel):
    start: float
    end: float

    @property
    def length(self) -> float:
        return round(self.end - self.start, 3)


class ReelBreakdown(BaseModel):
    """What a reference reel does, measured locally (ffmpeg, optional faster-whisper)."""

    source: str
    duration_sec: float
    width: int
    height: int
    fps: float
    shots: list[Shot] = Field(default_factory=list)
    avg_shot_sec: float = 0.0
    cuts_per_min: float = 0.0
    longest_shot_sec: float = 0.0
    silence_ratio: float = 0.0                 # share of the reel with no speech/sound
    loudness_lufs: float | None = None
    transcript: str = ""
    hook_text: str = ""                        # words spoken in the first ~3 seconds
    words_per_min: float | None = None
    keyframes: list[str] = Field(default_factory=list)   # paths of extracted stills

    @property
    def aspect(self) -> str:
        from math import gcd

        g = gcd(self.width, self.height) or 1
        return f"{self.width // g}:{self.height // g}"

    def style_notes(self) -> str:
        """A short brief the script writer can follow to match this reel's pacing."""
        lines = [
            (f"Reference reel: {self.duration_sec:.0f}s, {self.aspect}, "
             f"{len(self.shots)} shots, avg shot {self.avg_shot_sec:.1f}s "
             f"({self.cuts_per_min:.0f} cuts/min), longest {self.longest_shot_sec:.1f}s."),
        ]
        if self.words_per_min:
            lines.append(f"Speaking pace about {self.words_per_min:.0f} words per minute.")
        if self.hook_text:
            lines.append(f'Its hook (first 3s): "{self.hook_text}". Match the structure, not the words.')
        lines.append(f"Dead air: {self.silence_ratio:.0%} of the runtime.")
        return " ".join(lines)


def word_count(text: str) -> int:
    return len([w for w in (text or "").split() if any(c.isalnum() for c in w)])
