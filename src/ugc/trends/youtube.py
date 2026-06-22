"""Real YouTube Data API v3 trend provider (uses search by relevance + view stats)."""
from __future__ import annotations

from .. import config
from ..models import Trend
from ..registry import register
from .base import TrendProvider


@register("trends", "youtube")
class YouTubeTrendProvider(TrendProvider):
    source = "youtube"

    def fetch(self, niche: str, limit: int = 10) -> list[Trend]:
        from googleapiclient.discovery import build

        api_key = config.require_env("YOUTUBE_API_KEY")
        yt = build("youtube", "v3", developerKey=api_key, cache_discovery=False)

        search = (
            yt.search()
            .list(
                q=f"{niche} shorts",
                part="snippet",
                type="video",
                order="viewCount",
                publishedAfter=_seven_days_ago(),
                maxResults=min(limit, 25),
                regionCode="IN",
            )
            .execute()
        )

        trends: list[Trend] = []
        for item in search.get("items", []):
            sn = item["snippet"]
            title = sn["title"]
            tags = [t for t in sn.get("title", "").split() if t.startswith("#")]
            trends.append(
                Trend(
                    title=title,
                    source=self.source,
                    score=1.0,  # ordered by viewCount already
                    hashtags=tags or ["#Shorts"],
                    raw={"videoId": item["id"].get("videoId"), "channel": sn.get("channelTitle")},
                )
            )
        return trends


def _seven_days_ago() -> str:
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
