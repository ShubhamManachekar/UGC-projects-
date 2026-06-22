"""Prompt construction for the script writer."""
from __future__ import annotations

from ..models import Trend

SYSTEM = (
    "You are a senior short-form UGC scriptwriter for vertical video (Reels/Shorts). "
    "You write punchy, hook-first scripts for a SYNTHETIC AI persona creator. "
    "Content must be strictly SFW: no sexual, explicit, or suggestive material. "
    "Return ONLY valid JSON matching the requested schema — no prose, no markdown fences."
)


def build_user_prompt(
    *,
    channel_name: str,
    niche: str,
    tone: str,
    persona_desc: str,
    trend: Trend,
    max_duration_sec: int,
    needs_youtube_metadata: bool,
    max_hashtags: int,
) -> str:
    yt_fields = ""
    if needs_youtube_metadata:
        yt_fields = (
            '  "youtube_title": "<=100 chars, hooky",\n'
            '  "youtube_description": "2-3 lines + 3-5 hashtags incl #Shorts",\n'
            '  "youtube_tags": ["tag1", "tag2", "..."],\n'
        )

    return f"""Write a {max_duration_sec}-second vertical video script for the "{channel_name}" channel.

Persona: {persona_desc}
Niche: {niche}
Tone: {tone}
Trending topic to ride: "{trend.title}" (source: {trend.source})
Suggested hashtags from trend: {", ".join(trend.hashtags) or "none"}

Constraints:
- Strictly SFW. No sexual/suggestive content.
- Hook must land in the first 2 seconds.
- voiceover = the exact words the persona speaks (this drives TTS + lip-sync).
- shot_list = 3-6 concrete visual directions.
- Max {max_hashtags} hashtags.

Return JSON with EXACTLY these keys:
{{
  "hook": "first line, 1 sentence",
  "body": "the full on-screen script",
  "caption": "post caption",
  "hashtags": ["#..."],
  "shot_list": ["shot 1", "shot 2"],
  "voiceover": "spoken narration text",
{yt_fields}}}"""
