"""The files you post with a video: caption, hashtags and a first comment.

Idea from aslanzubairaev/reels-factory (MIT), which ends each project with a ready-to-post set
of files. Code here is this repo's own.
"""
from __future__ import annotations

from pathlib import Path


def first_comment(script) -> str:
    if script.comment_keyword:
        return f'Comment "{script.comment_keyword}" and I\'ll send it to you.'
    return "Which one are you trying first?"


def write_post_package(script, out_dir: str | Path, *, credit: str = "") -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tags = " ".join(t if t.startswith("#") else f"#{t}" for t in script.hashtags)
    caption = script.caption.strip()
    if credit:
        caption += f"\n\nMusic: {credit}"
    if tags:
        caption += f"\n\n{tags}"
    files = {"caption.txt": caption.strip() + "\n", "hashtags.txt": tags + "\n",
             "first_comment.txt": first_comment(script) + "\n"}
    paths = []
    for name, text in files.items():
        (out / name).write_text(text, encoding="utf-8")
        paths.append(out / name)
    return paths
