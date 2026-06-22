"""Tiny provider registry so capabilities are swappable via config (no mocks).

Usage:
    from .registry import register, get_provider

    @register("image", "flux_replicate")
    class FluxReplicateImage(ImageProvider):
        ...

    provider = get_provider("image", "flux_replicate")
"""
from __future__ import annotations

from typing import Any

_REGISTRY: dict[str, dict[str, type]] = {}


def register(capability: str, name: str):
    def deco(cls: type) -> type:
        _REGISTRY.setdefault(capability, {})[name] = cls
        return cls

    return deco


def get_provider(capability: str, name: str, **kwargs: Any):
    caps = _REGISTRY.get(capability, {})
    if name not in caps:
        available = ", ".join(sorted(caps)) or "(none registered)"
        raise KeyError(
            f"No '{name}' provider for capability '{capability}'. Available: {available}"
        )
    return caps[name](**kwargs)


def available(capability: str) -> list[str]:
    return sorted(_REGISTRY.get(capability, {}))
