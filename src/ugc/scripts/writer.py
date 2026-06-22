"""Script writer backed by the real Anthropic Claude API."""
from __future__ import annotations

import json

from .. import config
from ..models import Script, Trend
from ..safety import check_generation_prompt
from . import prompts


def write_script(
    *,
    channel_cfg: dict,
    persona_cfg: dict,
    trend: Trend,
    policy: dict,
) -> Script:
    import anthropic

    api_key = config.require_env("ANTHROPIC_API_KEY")
    prov = config.providers().get("script", {})
    model = prov.get("model", "claude-sonnet-4-6")

    user_prompt = prompts.build_user_prompt(
        channel_name=channel_cfg.get("display_name", "channel"),
        niche=channel_cfg.get("niche", ""),
        tone=channel_cfg.get("tone", ""),
        persona_desc=persona_cfg.get("description", ""),
        trend=trend,
        max_duration_sec=int(channel_cfg.get("max_duration_sec", 60)),
        needs_youtube_metadata=bool(channel_cfg.get("needs_youtube_metadata")),
        max_hashtags=int(policy.get("max_hashtags", 30)),
    )

    # Guardrail: block disallowed generation intent before spending tokens.
    check_generation_prompt(f"{trend.title} {channel_cfg.get('niche','')} {user_prompt}", policy)

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=1500,
        system=prompts.SYSTEM,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text = "".join(block.text for block in resp.content if block.type == "text").strip()
    data = _parse_json(text)

    script = Script(
        hook=data.get("hook", ""),
        body=data.get("body", ""),
        caption=data.get("caption", ""),
        hashtags=data.get("hashtags", [])[: int(policy.get("max_hashtags", 30))],
        shot_list=data.get("shot_list", []),
        voiceover=data.get("voiceover", data.get("body", "")),
        youtube_title=data.get("youtube_title"),
        youtube_description=data.get("youtube_description"),
        youtube_tags=data.get("youtube_tags", []),
    )

    # Post-generation safety pass on produced text.
    check_generation_prompt(
        f"{script.hook} {script.body} {script.caption} {script.voiceover}", policy
    )
    return script


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{") : text.rfind("}") + 1]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start : end + 1])
        raise
