"""Real HeyGen lip-sync via the Photo Avatar + audio API.

Flow: upload the persona image as a talking-photo asset, submit a video generation job with
the provided audio, poll until complete, download the mp4.
"""
from __future__ import annotations

from pathlib import Path

import requests

from ... import config
from ...registry import register
from ...utils import download, poll_until
from .base import LipsyncProvider

_BASE = "https://api.heygen.com"
_UPLOAD = "https://upload.heygen.com/v1/asset"


@register("lipsync", "heygen")
class HeyGenLipsync(LipsyncProvider):
    def render(self, *, image_path: Path, audio_path: Path, out_path: Path) -> Path:
        api_key = config.require_env("HEYGEN_API_KEY")
        headers = {"x-api-key": api_key}

        # 1) Upload persona image and audio as assets.
        photo_id = _upload(headers, image_path, "image/png", "image")
        audio_id = _upload(headers, audio_path, "audio/mpeg", "audio")

        # 2) Create a talking-photo video driven by the uploaded audio.
        payload = {
            "video_inputs": [
                {
                    "character": {"type": "talking_photo", "talking_photo_id": photo_id},
                    "voice": {"type": "audio", "audio_asset_id": audio_id},
                }
            ],
            "dimension": {"width": 1080, "height": 1920},
        }
        gen = requests.post(
            f"{_BASE}/v2/video/generate", headers=headers, json=payload, timeout=60
        )
        gen.raise_for_status()
        video_id = gen.json()["data"]["video_id"]

        # 3) Poll for completion.
        def status() -> dict:
            r = requests.get(
                f"{_BASE}/v1/video_status.get",
                headers=headers,
                params={"video_id": video_id},
                timeout=30,
            )
            r.raise_for_status()
            return r.json()["data"]

        final = poll_until(
            status,
            is_done=lambda d: d.get("status") in {"completed", "failed"},
            interval=6.0,
            timeout=900.0,
        )
        if final.get("status") != "completed":
            raise RuntimeError(f"HeyGen render failed: {final.get('error')}")
        download(final["video_url"], out_path)
        return out_path


def _upload(headers: dict, path: Path, content_type: str, _kind: str) -> str:
    r = requests.post(
        _UPLOAD,
        headers={**headers, "Content-Type": content_type},
        data=path.read_bytes(),
        timeout=120,
    )
    r.raise_for_status()
    data = r.json()["data"]
    # HeyGen returns id under different keys depending on asset type.
    return data.get("talking_photo_id") or data.get("id") or data.get("asset_id")
