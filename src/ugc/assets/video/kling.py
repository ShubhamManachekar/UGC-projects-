"""Real Kling image-to-video motion provider via the fal.ai API.

fal hosts Kling (and Seedance, etc.) behind a uniform queue API, so one integration covers
several motion models — swap the `model` slug to use Seedance/others without code changes.
Requires FAL_KEY.
"""
from __future__ import annotations

from pathlib import Path

import requests

from ... import config
from ...registry import register
from ...utils import download, poll_until
from .base import MotionProvider

_FAL_RUN = "https://queue.fal.run"
# Kling image-to-video on fal.
_MODEL = "fal-ai/kling-video/v1.6/standard/image-to-video"


@register("motion", "kling")
class KlingMotion(MotionProvider):
    model = _MODEL

    def render(self, *, image_path: Path, prompt: str, duration_sec: int, out_path: Path) -> Path:
        key = config.require_env("FAL_KEY")
        headers = {"Authorization": f"Key {key}", "Content-Type": "application/json"}

        image_url = _upload_to_fal(key, image_path)
        submit = requests.post(
            f"{_FAL_RUN}/{self.model}",
            headers=headers,
            json={
                "image_url": image_url,
                "prompt": prompt,
                "duration": str(duration_sec),
                "aspect_ratio": "9:16",
            },
            timeout=60,
        )
        submit.raise_for_status()
        req_id = submit.json()["request_id"]
        status_url = f"{_FAL_RUN}/{self.model}/requests/{req_id}/status"
        result_url = f"{_FAL_RUN}/{self.model}/requests/{req_id}"

        def status() -> dict:
            r = requests.get(status_url, headers=headers, timeout=30)
            r.raise_for_status()
            return r.json()

        poll_until(
            status,
            is_done=lambda d: d.get("status") in {"COMPLETED", "FAILED"},
            interval=6.0,
            timeout=900.0,
        )
        res = requests.get(result_url, headers=headers, timeout=60)
        res.raise_for_status()
        video_url = res.json()["video"]["url"]
        download(video_url, out_path)
        return out_path


@register("motion", "seedance")
class SeedanceMotion(KlingMotion):
    """ByteDance Seedance via fal — same integration, different model slug."""

    model = "fal-ai/bytedance/seedance/v1/pro/image-to-video"


def _upload_to_fal(key: str, path: Path) -> str:
    """Upload a local file to fal storage, return its URL."""
    init = requests.post(
        "https://rest.fal.run/storage/upload/initiate",
        headers={"Authorization": f"Key {key}", "Content-Type": "application/json"},
        json={"file_name": path.name, "content_type": "image/png"},
        timeout=60,
    )
    init.raise_for_status()
    info = init.json()
    put = requests.put(info["upload_url"], data=path.read_bytes(), timeout=120)
    put.raise_for_status()
    return info["file_url"]
