"""Real Nano Banana (Google Gemini 2.5 Flash Image) persona stills.

Uses reference images from persona.reference_images_dir to keep the character consistent
(Nano Banana is strong at reference-based identity). Requires GEMINI_API_KEY.
"""
from __future__ import annotations

import base64
from pathlib import Path

import requests

from ... import config
from ...registry import register
from .base import ImageProvider

_MODEL = "gemini-2.5-flash-image"
_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


@register("image", "nano_banana")
class NanoBananaImage(ImageProvider):
    def generate(self, *, prompt, persona_cfg, out_path: Path, target_resolution: int = 2160):
        api_key = config.require_env("GEMINI_API_KEY")
        full_prompt = (
            f"{persona_cfg.get('description', '').strip()} {prompt}. "
            "Photorealistic, vertical 9:16, SFW."
        )

        parts: list[dict] = [{"text": full_prompt}]
        for ref in _reference_images(persona_cfg):
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/png",
                        "data": base64.b64encode(ref.read_bytes()).decode(),
                    }
                }
            )

        resp = requests.post(
            _ENDPOINT.format(model=_MODEL),
            params={"key": api_key},
            json={"contents": [{"parts": parts}]},
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        b64 = _extract_image(data)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(base64.b64decode(b64))
        return out_path


def _reference_images(persona_cfg: dict) -> list[Path]:
    rel = persona_cfg.get("reference_images_dir")
    if not rel:
        return []
    d = config.ROOT / rel
    if not d.is_dir():
        return []
    return sorted([p for p in d.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg"}])[:3]


def _extract_image(data: dict) -> str:
    for cand in data.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inline_data") or part.get("inlineData")
            if inline and inline.get("data"):
                return inline["data"]
    raise RuntimeError(f"No image returned by Nano Banana: {data}")
