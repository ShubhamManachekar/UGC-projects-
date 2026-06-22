"""SFW guardrails.

Design: a channel selects a *policy profile* (config/policies/<name>.yaml). Every profile is
merged OVER the non-removable `_base_sfw` floor. The floor's `blocked_terms`,
`require_synthetic_persona`, and `require_adult_persona` rules ALWAYS apply and cannot be
disabled by a profile. There is intentionally no switch to permit explicit generation.

`check_generation_prompt()` runs BEFORE any (paid) provider call. `check_publish()` runs before
publishing. Both raise SafetyError on violation.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from . import config


class SafetyError(Exception):
    """Raised when content/prompt violates the SFW policy."""


@lru_cache(maxsize=None)
def _base_floor() -> dict[str, Any]:
    floor = config._load_yaml("config/policies/_base_sfw.yaml")
    if not floor.get("hard_floor"):
        raise SafetyError("_base_sfw.yaml must declare hard_floor: true — refusing to run.")
    return floor


@lru_cache(maxsize=None)
def load_policy(profile_name: str) -> dict[str, Any]:
    """Merge a named profile over the immutable base floor."""
    floor = _base_floor()
    profile = config._load_yaml(f"config/policies/{profile_name}.yaml")

    blocked = set(t.lower() for t in floor.get("blocked_terms", []))
    blocked |= set(t.lower() for t in profile.get("extra_blocked_terms", []))

    return {
        "name": profile.get("name", profile_name),
        "blocked_terms": sorted(blocked),
        # Floor rules are taken from the floor ONLY — profiles cannot override them off.
        "require_synthetic_persona": floor.get("require_synthetic_persona", True),
        "require_adult_persona": floor.get("require_adult_persona", True),
        "moderation_strictness": profile.get("moderation_strictness", "standard"),
        "max_hashtags": profile.get("max_hashtags", 30),
    }


def _scan(text: str, blocked: list[str]) -> list[str]:
    low = (text or "").lower()
    return [term for term in blocked if term in low]


def check_persona(persona_cfg: dict[str, Any], policy: dict[str, Any]) -> None:
    if policy["require_synthetic_persona"] and not persona_cfg.get("synthetic_owned"):
        raise SafetyError(
            "Persona must set synthetic_owned: true (fictional, owned, not a real person). "
            "Real-person likeness/voice generation is not supported."
        )


def check_generation_prompt(text: str, policy: dict[str, Any]) -> None:
    """Block disallowed generation requests before spending on any provider."""
    hits = _scan(text, policy["blocked_terms"])
    if hits:
        raise SafetyError(
            f"Generation prompt blocked by SFW policy '{policy['name']}'. "
            f"Disallowed terms: {', '.join(hits)}. This floor cannot be disabled."
        )


def check_publish(item_text: str, policy: dict[str, Any]) -> None:
    """Final pre-publish content check."""
    hits = _scan(item_text, policy["blocked_terms"])
    if hits:
        raise SafetyError(
            f"Publish blocked by SFW policy '{policy['name']}'. Disallowed terms: {', '.join(hits)}."
        )
