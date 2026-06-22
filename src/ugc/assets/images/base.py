"""Persona image provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class ImageProvider(ABC):
    @abstractmethod
    def generate(
        self,
        *,
        prompt: str,
        persona_cfg: dict,
        out_path: Path,
        target_resolution: int = 2160,
    ) -> Path:
        """Generate a photorealistic persona still consistent with persona_cfg, save to out_path."""
        raise NotImplementedError
