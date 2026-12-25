"""Director-grade script writer.

Two ways in:
- `direct_script()` asks Claude (existing ANTHROPIC_API_KEY) to write and direct the video,
  reviews the result with the free rule-based director's review, and asks once for a revision
  when the review finds errors.
- `load_outline()` turns a hand-written YAML/JSON outline into a directed script with no API
  call at all, so a script can be written by hand and still go through review and the editor.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .. import config
from ..models import Trend
from ..safety import check_generation_prompt
from . import prompts
from .models import DirectedScript, ReelBreakdown, Template
from .review import Review, review_script


def load_outline(path: str | Path) -> DirectedScript:
    """Read a directed script / outline from .yaml, .yml or .json."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    data = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    if not isinstance(data, dict):
        raise TypeError(f"{p} must hold a mapping with at least 'title' and 'beats'.")
    return DirectedScript.model_validate(data)


def save_script(script: DirectedScript, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(script.model_dump_json(indent=2), encoding="utf-8")
    return p


def direct_script(
    *,
    channel_cfg: dict,
    persona_cfg: dict,
    policy: dict,
    trend: Trend | None = None,
    brief: str = "",
    template: Template | str = Template.SPLIT_LISTICLE,
    style_ref: ReelBreakdown | None = None,
    premium: bool = False,
    revise: bool = True,
) -> tuple[DirectedScript, Review]:
    """Write a directed script with Claude, then review (and revise once if needed)."""
    import anthropic

    if not (trend or brief):
        raise ValueError("Give a trend or a brief to write about.")
    template = Template(template)
    api_key = config.require_env("ANTHROPIC_API_KEY")
    prov = config.providers().get("script", {})
    model = prov.get("premium_model" if premium else "model", "claude-sonnet-4-6")
    max_sec = int(channel_cfg.get("max_duration_sec", 60))

    user_prompt = prompts.build_user_prompt(
        channel_name=channel_cfg.get("display_name", "channel"),
        niche=channel_cfg.get("niche", ""),
        tone=channel_cfg.get("tone", ""),
        persona_desc=persona_cfg.get("description", ""),
        max_duration_sec=max_sec,
        max_hashtags=int(policy.get("max_hashtags", 30)),
        template=template.value,
        trend=trend,
        brief=brief,
        style_notes=style_ref.style_notes() if style_ref else "",
        needs_youtube_metadata=bool(channel_cfg.get("needs_youtube_metadata")),
    )
    # Guardrail before spending tokens.
    check_generation_prompt(f"{brief} {trend.title if trend else ''} {user_prompt}", policy)

    client = anthropic.Anthropic(api_key=api_key)
    messages = [{"role": "user", "content": user_prompt}]
    script = _ask(client, model, messages, template)
    review = review_script(script, max_duration_sec=max_sec)

    if revise and not review.passed:
        messages += [
            {"role": "assistant", "content": script.model_dump_json()},
            {"role": "user", "content": "A director's review found these problems. Fix every "
                                        "error and as many warnings as you can, keep what works, "
                                        "and return the full JSON again.\n" + review.summary()},
        ]
        script = _ask(client, model, messages, template)
        review = review_script(script, max_duration_sec=max_sec)

    check_generation_prompt(script.all_text(), policy)
    script.hashtags = script.hashtags[: int(policy.get("max_hashtags", 30))]
    return script, review


def _ask(client, model: str, messages: list[dict], template: Template) -> DirectedScript:
    resp = client.messages.create(
        model=model, max_tokens=3000, system=prompts.SYSTEM, messages=messages
    )
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    data = parse_json(text)
    data.setdefault("template", template.value)
    return DirectedScript.model_validate(data)


def parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model reply held no JSON object.")
    return json.loads(text[start : end + 1])
