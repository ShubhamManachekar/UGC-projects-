"""Text-to-speech provider interface."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class TTSProvider(ABC):
    @abstractmethod
    def synthesize(self, *, text: str, voice_id: str, out_path: Path) -> Path:
        """Render `text` to speech audio at out_path (wav/mp3)."""
        raise NotImplementedError
