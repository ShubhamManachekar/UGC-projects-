"""Real FLUX.1 image generation via Replicate, using the persona's trained character LoRA.

Set persona.lora_ref to the trained LoRA (e.g. a Replicate version or weights URL) so every
render is the same face. If no LoRA is set yet, falls back to base FLUX with the persona
description + fixed seed (less identity-stable — train the LoRA in Phase 2 for consistency).
"""
from __future__ import annotations

from pathlib import Path

from ... import config
from ...registry import register
from ...utils import download
from .base import ImageProvider

# Base FLUX dev model on Replicate.
_BASE_MODEL = "black-forest-labs/flux-dev"


@register("image", "flux_replicate")
class FluxReplicateImage(ImageProvider):
    def generate(self, *, prompt, persona_cfg, out_path: Path, target_resolution: int = 2160):
        import replicate

        config.require_env("REPLICATE_API_TOKEN")  # client reads it from env

        full_prompt = f"{persona_cfg.get('description', '').strip()} {prompt}".strip()
        seed = int(persona_cfg.get("base_seed") or 0) or None

        lora_ref = persona_cfg.get("lora_ref")
        inputs = {
            "prompt": full_prompt,
            "aspect_ratio": "9:16",
            "output_format": "png",
            "num_outputs": 1,
        }
        if seed is not None:
            inputs["seed"] = seed

        if lora_ref:
            # Trained LoRA path: identity-stable renders.
            inputs["lora_weights"] = lora_ref
            model = _BASE_MODEL
        else:
            model = _BASE_MODEL

        output = replicate.run(model, input=inputs)
        url = _first_url(output)
        download(url, out_path)
        return out_path


def _first_url(output) -> str:
    if isinstance(output, str):
        return output
    if isinstance(output, (list, tuple)) and output:
        first = output[0]
        return first if isinstance(first, str) else getattr(first, "url", str(first))
    return getattr(output, "url", str(output))
