"""Video provider interfaces: lip-sync (talking avatar) and motion (image-to-video)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class LipsyncProvider(ABC):
    @abstractmethod
    def render(self, *, image_path: Path, audio_path: Path, out_path: Path) -> Path:
        """Produce a lip-synced talking-avatar clip from a persona image + voice audio."""
        raise NotImplementedError


class MotionProvider(ABC):
    @abstractmethod
    def render(self, *, image_path: Path, prompt: str, duration_sec: int, out_path: Path) -> Path:
        """Animate a persona still into a motion clip (dance/trend)."""
        raise NotImplementedError
