"""Real ElevenLabs TTS via REST API."""
from __future__ import annotations

from pathlib import Path

import requests

from ... import config
from ...registry import register
from .base import TTSProvider

_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


@register("tts", "elevenlabs")
class ElevenLabsTTS(TTSProvider):
    def synthesize(self, *, text: str, voice_id: str, out_path: Path) -> Path:
        api_key = config.require_env("ELEVENLABS_API_KEY")
        if not voice_id:
            raise RuntimeError("No ElevenLabs voice_id set (providers.yaml tts.voice_id or persona.voice_id).")

        resp = requests.post(
            _URL.format(voice_id=voice_id),
            headers={"xi-api-key": api_key, "accept": "audio/mpeg"},
            json={
                "text": text,
                "model_id": "eleven_multilingual_v2",
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
            },
            timeout=120,
        )
        resp.raise_for_status()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(resp.content)
        return out_path
