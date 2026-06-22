"""Real Instagram Reels publishing via the Instagram Graph API.

Requires a Business/Creator account, a Facebook app, IG_ACCESS_TOKEN and IG_BUSINESS_ACCOUNT_ID.
The video must be reachable via a public URL — set item.notes to include a hosted URL, or host
the file yourself. Graph API does not accept raw local uploads for Reels; it pulls from a URL.
"""
from __future__ import annotations

import requests

from .. import config
from ..models import ContentItem
from ..registry import register
from ..utils import poll_until
from .base import Publisher

_GRAPH = "https://graph.facebook.com/v21.0"


@register("publisher", "instagram_graph")
class InstagramGraphPublisher(Publisher):
    def publish(self, item: ContentItem) -> str:
        token = config.require_env("IG_ACCESS_TOKEN")
        ig_id = config.require_env("IG_BUSINESS_ACCOUNT_ID")

        video_url = _hosted_url(item)
        caption = item.script.caption if item.script else ""
        if item.script and item.script.hashtags:
            caption = f"{caption}\n\n{' '.join(item.script.hashtags)}"

        # 1) Create a media container for the Reel.
        create = requests.post(
            f"{_GRAPH}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "access_token": token,
            },
            timeout=60,
        )
        create.raise_for_status()
        container_id = create.json()["id"]

        # 2) Wait for the container to finish processing.
        def status() -> dict:
            r = requests.get(
                f"{_GRAPH}/{container_id}",
                params={"fields": "status_code", "access_token": token},
                timeout=30,
            )
            r.raise_for_status()
            return r.json()

        poll_until(
            status,
            is_done=lambda d: d.get("status_code") in {"FINISHED", "ERROR"},
            interval=5.0,
            timeout=600.0,
        )

        # 3) Publish the container.
        pub = requests.post(
            f"{_GRAPH}/{ig_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=60,
        )
        pub.raise_for_status()
        media_id = pub.json()["id"]
        return f"ig:{media_id}"


def _hosted_url(item: ContentItem) -> str:
    for note in item.notes:
        if note.startswith("hosted_url="):
            return note.split("=", 1)[1]
    raise RuntimeError(
        "Instagram Graph API needs a public video URL. Host the file and add a note "
        "'hosted_url=<https url>' to the item (e.g. via S3/GCS) before publishing."
    )
