"""SQLite persistence for content items (one JSON blob per item, plus queryable columns)."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from typing import Iterator

from .config import workspace
from .models import ContentItem, Status

_SCHEMA = """
CREATE TABLE IF NOT EXISTS content (
    id          TEXT PRIMARY KEY,
    channel     TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    data        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_status ON content(status);
CREATE INDEX IF NOT EXISTS idx_channel ON content(channel);
"""


def _db_path() -> str:
    return str(workspace() / "ugc.db")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def save(item: ContentItem) -> None:
    item.touch()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO content (id, channel, status, created_at, updated_at, data) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET status=excluded.status, "
            "updated_at=excluded.updated_at, data=excluded.data",
            (
                item.id,
                item.channel,
                item.status.value,
                item.created_at,
                item.updated_at,
                item.model_dump_json(),
            ),
        )


def get(item_id: str) -> ContentItem | None:
    with _conn() as conn:
        row = conn.execute("SELECT data FROM content WHERE id=?", (item_id,)).fetchone()
    return ContentItem.model_validate_json(row["data"]) if row else None


def list_items(status: Status | None = None, channel: str | None = None) -> list[ContentItem]:
    q = "SELECT data FROM content"
    clauses, args = [], []
    if status:
        clauses.append("status=?")
        args.append(status.value)
    if channel:
        clauses.append("channel=?")
        args.append(channel)
    if clauses:
        q += " WHERE " + " AND ".join(clauses)
    q += " ORDER BY updated_at DESC"
    with _conn() as conn:
        rows = conn.execute(q, args).fetchall()
    return [ContentItem.model_validate_json(r["data"]) for r in rows]
