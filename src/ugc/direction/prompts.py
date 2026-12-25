"""Prompt for the director-grade script writer.

The rules encode the techniques seen in strong short-form reels: a hook that states the payoff
in under two seconds, a numbered list with a visible counter, a visual change every few seconds,
open loops that pay off, and one comment-keyword call to action.
"""
from __future__ import annotations

import json

from ..models import Trend

SYSTEM = (
    "You are a creative director and senior scriptwriter for vertical short-form video "
    "(Instagram Reels, YouTube Shorts). You write the words AND direct the shots and edit. "
    "Content must be strictly SFW. Return ONLY valid JSON matching the schema: no prose, no fences."
)

CRAFT_RULES = """Craft rules:
1. Hook (beat 1, kind "hook"): <= 12 spoken words, lands in under 2 seconds. Use one formula:
   - number + payoff ("5 free tools that replace your paid apps")
   - contrarian ("Stop paying for X")
   - result first ("This one prompt edited my whole video")
   - curiosity gap ("Nobody talks about the fifth one")
   Never open with a greeting, "in this video", or filler.
2. Give the hook strong on-screen text; most viewers watch muted.
3. Something visible changes at least every 3-4 seconds: new panel, punch-in, b-roll, counter.
4. For a list: each item is its own beat (kind "item"), says "Number one/two/...", names the thing,
   and gives one concrete benefit. The editor shows a 01/05 counter from these beats.
5. Story loop: state the stakes, open one question early ("the last one is the best"), keep it
   open, add one small turn the viewer didn't expect, re-hook mid-video before attention dips,
   and pay the question off just before the call to action.
6. End with ONE call to action (kind "cta"). If a comment keyword is used, the CTA says it,
   e.g. 'Comment "DIRECTOR" and I'll send you the list.'
7. Spoken words are natural speech for TTS/lip-sync: short sentences, no emojis, no hashtags.
8. shot = camera direction (framing, move, energy), e.g. "MCU, slight push-in, leans forward".
   broll = what the top panel shows: screen recording, product close-up, logo grid, chart.
9. visual = what fills the panel, cheapest first: face, screen, slide, motion, photo, clip.
   Use motion for numbers, charts, steps and 3D moments, drawn in code and free:
   motion = {"renderer": "manim", "kind": "counter | bars | steps", ...} for numbers and diagrams,
   or {"renderer": "three", "kind": "windows | debris | bars", ...} for 3D pieces. Give it a
   title, and values or labels from the brief only. Every visual other than face names its claim
   and visual_proof.
10. A boring topic becomes news when the first line is a reveal: open on what the viewer believes,
   show it is wrong, contrast belief with fact, give the number, end on the proof. Every proof
   beat and every number on screen names its source (from the brief only).
11. Describe a picture by its techniques, never "realistic", "cinematic" or "high quality": say
   what glows, what reflects, where the light comes from and what is in focus.
"""

SCHEMA = {
    "title": "internal working title",
    "template": "split_listicle | talking_head",
    "hook_style": "which hook formula you used",
    "beats": [
        {
            "kind": "hook | setup | item | proof | payoff | cta",
            "vo": "exact spoken words",
            "on_screen": "short headline for the panel (<= 6 words)",
            "label": "optional small label, e.g. a product or repo name",
            "shot": "camera direction",
            "broll": "what the panel / cutaway shows",
            "sfx": "optional: whoosh | pop | ding | ''",
            "visual": "optional: face | screen | slide | motion | photo | clip",
            "claim": "what this visual proves (needed unless visual is face)",
            "visual_proof": "what the viewer sees that proves it",
            "source": "for a proof or a number: where it comes from, e.g. 'IRS.gov' or 'Neuron, 2006'",
            "motion": "only for visual motion: {renderer, kind, title, values, labels}",
        }
    ],
    "caption": "post caption, 1-3 short lines",
    "hashtags": ["#tag"],
    "comment_keyword": "ONE WORD or ''",
    "music_mood": "e.g. upbeat lo-fi, 100 bpm",
}


def build_user_prompt(
    *,
    channel_name: str,
    niche: str,
    tone: str,
    persona_desc: str,
    max_duration_sec: int,
    max_hashtags: int,
    template: str,
    trend: Trend | None = None,
    brief: str = "",
    style_notes: str = "",
    needs_youtube_metadata: bool = False,
) -> str:
    schema = dict(SCHEMA)
    if needs_youtube_metadata:
        schema |= {
            "youtube_title": "<= 100 chars",
            "youtube_description": "2-3 lines + 3-5 hashtags incl #Shorts",
            "youtube_tags": ["tag"],
        }
    topic = []
    if brief:
        topic.append(f"Brief from the creator: {brief}")
    if trend:
        topic.append(f'Trending topic to ride: "{trend.title}" (source: {trend.source}); '
                     f"trend hashtags: {', '.join(trend.hashtags) or 'none'}")
    ref = f"\nMatch this reference reel's pacing and structure:\n{style_notes}\n" if style_notes else ""
    return f"""Write and direct a vertical video of at most {max_duration_sec} seconds for "{channel_name}".

Persona on camera: {persona_desc}
Niche: {niche}
Tone: {tone}
Edit template: {template}
{chr(10).join(topic)}
{ref}
{CRAFT_RULES}
Max {max_hashtags} hashtags. Aim for 150 spoken words per minute when sizing the script.

Return JSON with exactly this shape:
{json.dumps(schema, indent=2)}"""
