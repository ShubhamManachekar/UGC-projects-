"""Short generated clips with Gemini Omni Flash (`gemini-omni-1.1-flash`) on the Gemini API.

Google retired the Veo 3.1 preview models on Oct 22, 2026 and points to Omni Flash instead.
OpenAI shut down its Sora video API on Sep 24, 2026, so there is no OpenAI clip provider.
About $0.10 per second of 720p video (Gemini API pricing page). Off unless configured.
"""
from __future__ import annotations

import base64
import time
from pathlib import Path

import requests

from .. import auth

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-omni-1.1-flash"


def omni_clip(prompt: str, out: Path, *, first_frame: Path | None = None, aspect: str = "9:16",
              resolution: str = "720p", model: str = MODEL, timeout: float = 900) -> Path:
    """Text-to-video, or image-to-video when `first_frame` is given. Saves an mp4."""
    if first_frame:
        mime = "image/png" if first_frame.suffix.lower() == ".png" else "image/jpeg"
        inp = [{"type": "image", "data": base64.b64encode(first_frame.read_bytes()).decode(),
                "mime_type": mime}, {"type": "text", "text": prompt}]
    else:
        inp = prompt
    headers = auth.google_headers()
    body = {"model": model, "input": inp,
            "response_format": {"type": "video", "aspect_ratio": aspect, "resolution": resolution,
                                "delivery": "uri"}}
    resp = requests.post(URL, headers=headers, json=body, timeout=600)
    if resp.status_code >= 400:
        raise RuntimeError(f"Omni Flash request failed ({resp.status_code}): {resp.text[:300]}")
    video = find_video(resp.json())
    out.parent.mkdir(parents=True, exist_ok=True)
    if video.get("data"):
        out.write_bytes(base64.b64decode(video["data"]))
        return out
    uri = video.get("uri")
    if not uri:
        raise RuntimeError("Omni Flash returned no video.")
    name = "files/" + uri.rstrip("/").split("/")[-1].split(":")[0]
    deadline = time.time() + timeout
    while True:
        info = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{name}",
                            headers=headers, timeout=60).json()
        state = (info.get("state") or "").upper()
        if state == "ACTIVE":
            break
        if state == "FAILED" or time.time() > deadline:
            raise RuntimeError(f"Omni Flash video not ready: {state or info}")
        time.sleep(5)
    dl = requests.get(info.get("downloadUri") or uri, headers=headers, timeout=600,
                      params={"alt": "media"})
    dl.raise_for_status()
    out.write_bytes(dl.content)
    return out


def find_video(data: dict) -> dict:
    """The output video part of an interaction, whichever key the reply uses."""
    for key in ("output_video", "outputVideo"):
        if isinstance(data.get(key), dict):
            return data[key]
    for item in data.get("outputs", []) or data.get("output", []) or []:
        if isinstance(item, dict) and item.get("type") == "video":
            return item
    raise RuntimeError("Omni Flash reply held no video.")
