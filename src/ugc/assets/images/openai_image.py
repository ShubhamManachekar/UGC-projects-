"""OpenAI GPT Image persona stills (`providers.image: openai`). API key only.

Model: config/providers.yaml -> visuals.openai_image_model. Token priced; see README.
"""
from __future__ import annotations

from pathlib import Path

from ...registry import register
from .base import ImageProvider


@register("image", "openai")
class OpenAIImage(ImageProvider):
    def generate(self, *, prompt, persona_cfg, out_path: Path, target_resolution: int = 2160):
        from ...visuals.images import openai_image, visuals_config

        cfg = visuals_config()
        full = (f"{persona_cfg.get('description', '').strip()} {prompt}. "
                "Photorealistic, vertical 9:16, SFW.")
        return openai_image(full, out_path, model=cfg["openai_image_model"], size=cfg["openai_size"])
