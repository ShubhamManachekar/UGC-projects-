"""Export publisher for the Instagram membership channel.

Instagram has no API for subscriber-only posts, so we export the finished video plus a
caption/schedule sidecar into an `exports/` folder and append to a posting calendar (CSV)
for the user to post manually.
"""
from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from ..models import ContentItem
from ..registry import register
from .base import Publisher


@register("publisher", "export")
class ExportPublisher(Publisher):
    def publish(self, item: ContentItem) -> str:
        export_dir = config.workspace() / "exports" / item.channel
        export_dir.mkdir(parents=True, exist_ok=True)

        src = Path(item.final_video)
        dest = export_dir / f"{item.id}{src.suffix}"
        shutil.copy(src, dest)

        sidecar = export_dir / f"{item.id}.json"
        sc = item.script
        sidecar.write_text(
            json.dumps(
                {
                    "id": item.id,
                    "channel": item.channel,
                    "caption": sc.caption if sc else "",
                    "hashtags": sc.hashtags if sc else [],
                    "video": dest.name,
                },
                indent=2,
            )
        )

        # Append to a simple posting calendar.
        calendar = config.workspace() / "exports" / "posting_calendar.csv"
        new = not calendar.exists()
        with calendar.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            if new:
                writer.writerow(["exported_at", "channel", "id", "file", "caption"])
            writer.writerow(
                [
                    datetime.now(timezone.utc).isoformat(),
                    item.channel,
                    item.id,
                    str(dest),
                    (sc.caption if sc else "")[:120],
                ]
            )
        return f"export:{dest}"
