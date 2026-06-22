"""Real Google Trends provider via pytrends (no API key required)."""
from __future__ import annotations

from ..models import Trend
from ..registry import register
from .base import TrendProvider


@register("trends", "google_trends")
class GoogleTrendsProvider(TrendProvider):
    source = "google_trends"

    def fetch(self, niche: str, limit: int = 10) -> list[Trend]:
        from pytrends.request import TrendReq

        py = TrendReq(hl="en-US", tz=330)  # tz=330 -> IST
        # Related rising queries for the niche keyword.
        keyword = niche.split("/")[0].strip() or niche
        py.build_payload([keyword], timeframe="now 7-d", geo="IN")
        related = py.related_queries().get(keyword) or {}
        rising = related.get("rising")

        trends: list[Trend] = []
        if rising is not None:
            for _, row in rising.head(limit).iterrows():
                query = str(row["query"])
                value = float(row.get("value", 0) or 0)
                trends.append(
                    Trend(
                        title=query,
                        source=self.source,
                        score=value,
                        hashtags=["#" + "".join(w.capitalize() for w in query.split())],
                        raw={"value": value},
                    )
                )
        return trends
