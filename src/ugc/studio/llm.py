"""Claude calls for the crew: one place for models, effort, refusal fallback, JSON parsing and cost.

The director runs on Opus and the workers on Sonnet by default (config/providers.yaml -> crew).
Every call is counted so a run can say what it cost.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .. import config

T = TypeVar("T", bound=BaseModel)

DEFAULTS = {
    "director_model": "claude-opus-5-6",
    "worker_model": "claude-sonnet-5-6",
    "director_effort": "high",
    "worker_effort": "medium",
    "blind_reviewers": 2,
    "max_revisions": 2,
    "fallbacks": "default",
    "prices": {"claude-opus-5-6": [4.0, 20.0], "claude-sonnet-5-6": [2.0, 10.0]},
}
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class CrewError(RuntimeError):
    """A model call ended without usable output (refusal, cut off, unparseable)."""


def crew_config() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(config.providers().get("crew", {}) or {})
    return cfg


@dataclass
class ModelUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0


@dataclass
class Ledger:
    """Token use per model and per role, priced from the crew config."""

    prices: dict
    by_model: dict[str, ModelUsage] = field(default_factory=dict)
    by_role: dict[str, int] = field(default_factory=dict)

    def add(self, model: str, role: str, usage) -> None:
        u = self.by_model.setdefault(model, ModelUsage())
        u.calls += 1
        u.input_tokens += int(getattr(usage, "input_tokens", 0) or 0)
        u.output_tokens += int(getattr(usage, "output_tokens", 0) or 0)
        u.cache_read_tokens += int(getattr(usage, "cache_read_input_tokens", 0) or 0)
        self.by_role[role] = self.by_role.get(role, 0) + 1

    def cost_usd(self) -> float:
        total = 0.0
        for model, u in self.by_model.items():
            p_in, p_out = self.prices.get(model, [0.0, 0.0])
            total += (u.input_tokens * p_in + u.output_tokens * p_out) / 1_000_000
        return round(total, 4)

    def summary(self) -> dict:
        return {
            "cost_usd": self.cost_usd(),
            "models": {m: vars(u) for m, u in self.by_model.items()},
            "calls_by_role": dict(self.by_role),
        }


def image_block(path: str | Path) -> dict:
    p = Path(path)
    media = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    data = base64.standard_b64encode(p.read_bytes()).decode("utf-8")
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}}


class LLM:
    def __init__(self, client=None, cfg: dict | None = None):
        self.cfg = cfg or crew_config()
        if client is None:
            from ..auth import anthropic_client

            client = anthropic_client()
        self.client = client
        self.ledger = Ledger(prices=self.cfg["prices"])

    def _model(self, tier: str) -> tuple[str, str]:
        return self.cfg[f"{tier}_model"], self.cfg[f"{tier}_effort"]

    def ask(self, *, role: str, tier: str, system: str, content: list | str,
            max_tokens: int = 16000) -> str:
        model, effort = self._model(tier)
        kwargs = {
            "model": model, "max_tokens": max_tokens, "system": system,
            "thinking": {"type": "adaptive"}, "output_config": {"effort": effort},
            "messages": [{"role": "user", "content": content}],
        }
        if self.cfg.get("fallbacks"):
            resp = self.client.beta.messages.create(
                betas=[FALLBACK_BETA], fallbacks=self.cfg["fallbacks"], **kwargs)
        else:
            resp = self.client.messages.create(**kwargs)
        self.ledger.add(getattr(resp, "model", model) or model, role, getattr(resp, "usage", None))
        if resp.stop_reason == "refusal":
            raise CrewError(f"{role}: the model declined this request.")
        if resp.stop_reason == "max_tokens":
            raise CrewError(f"{role}: reply was cut off at {max_tokens} tokens.")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        if not text:
            raise CrewError(f"{role}: empty reply ({resp.stop_reason}).")
        return text

    def ask_json(self, model_cls: type[T], *, role: str, tier: str, system: str,
                 content: list | str, max_tokens: int = 16000) -> T:
        """Ask for JSON matching `model_cls`; one retry with the validation error if it doesn't."""
        schema = json.dumps(model_cls.model_json_schema(), indent=1)
        sys = f"{system}\n\nReply with ONLY one JSON object matching this JSON Schema, no prose:\n{schema}"
        text = self.ask(role=role, tier=tier, system=sys, content=content, max_tokens=max_tokens)
        try:
            return model_cls.model_validate(parse_json(text))
        except (ValueError, ValidationError) as err:
            retry = _as_list(content) + [{"type": "text", "text":
                     f"Your previous reply could not be used ({str(err)[:400]}). "
                     f"Previous reply:\n{text[:6000]}\n\nReturn the corrected JSON object only."}]
            text = self.ask(role=role, tier=tier, system=sys, content=retry, max_tokens=max_tokens)
            try:
                return model_cls.model_validate(parse_json(text))
            except (ValueError, ValidationError) as err2:
                raise CrewError(f"{role}: reply was not valid JSON twice: {err2}") from err2


def _as_list(content: list | str) -> list:
    return [{"type": "text", "text": content}] if isinstance(content, str) else list(content)


def parse_json(text: str) -> dict:
    t = text.strip()
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in reply")
    return json.loads(t[start : end + 1])
