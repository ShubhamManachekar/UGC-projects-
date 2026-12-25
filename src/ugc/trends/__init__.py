"""Trend finding: query the configured real sources, merge and rank."""
from __future__ import annotations

from .. import config
from ..models import Trend
from ..registry import get_provider

# Import providers so they self-register.
from . import google_trends, youtube  # noqa: F401


def find_trends(niche: str, limit: int = 10) -> list[Trend]:
    sources = config.providers().get("trends", {}).get("sources", ["google_trends"])
    merged: list[Trend] = []
    for src in sources:
        provider = get_provider("trends", src)
        try:
            merged.extend(provider.fetch(niche, limit=limit))
        except Exception as exc:  # noqa: BLE001 - one source failing shouldn't kill the run
            print(f"[trends] source '{src}' failed: {exc}")
    # Highest score first; stable across sources.
    merged.sort(key=lambda t: t.score, reverse=True)
    return merged[:limit]


def pick_top(niche: str) -> Trend | None:
    found = find_trends(niche, limit=10)
    return found[0] if found else None
