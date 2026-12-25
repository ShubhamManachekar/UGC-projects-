"""Each video is one folder in the workspace: `content/videos/<id>/`.

    video.json           name, brief, choices, takes
    script.json          the directed script (the same format every other command reads)
    script_media.json    the same script with its pictures filled in
    broll/  uploads/     pictures; your clip, music and reference reel
    takes/01/ ...        one folder per render, so an old take is never overwritten
    jobs/                what ran, with its log
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .. import config, store
from ..direction.models import Beat, BeatKind, DirectedScript, Template
from ..direction.writer import load_outline, save_script
from ..utils import existing_path

_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,70}$")
_lock = threading.RLock()
# What the editor can put on a shot.
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".gif"}


class NotFound(KeyError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Take(BaseModel):
    n: int
    made_at: str = Field(default_factory=now)
    stand_in: bool = False              # rendered over a placeholder, not your own clip
    duration: float = 0.0
    score: int | None = None
    script_hash: str = ""
    settings: dict[str, Any] = Field(default_factory=dict)


class Settings(BaseModel):
    """Choices for the edit. Names match the editor's own `Style` fields."""

    grade: str = "none"
    look: str = ""
    sound_design: bool = True
    progress_bar: bool = False
    cut_silence: bool = True
    captions: bool = True               # videos without filming: the words on screen
    technique_cards: bool = False       # ... and a card that names each move, for how-to videos
    stage_quality: str = "auto"         # 3D sets: auto | fast | good | best
    music_volume: float = Field(default=0.22, ge=0.0, le=0.6)


class Video(BaseModel):
    id: str
    title: str = ""
    brief: str = ""
    channel: str = "instagram"
    template: Template = Template.SPLIT_LISTICLE
    mode: str = "clip"                  # clip: over your own clip; pictures: no filming (app/director.py)
    created_at: str = Field(default_factory=now)
    updated_at: str = Field(default_factory=now)
    settings: Settings = Field(default_factory=Settings)
    uploads: dict[str, str] = Field(default_factory=dict)      # footage | music | reference -> file name
    music_license: str = ""
    music_credit: str = ""
    shots_ok: bool = False              # the shot plan was looked at and accepted
    spent_usd: float = 0.0
    takes: list[Take] = Field(default_factory=list)

    @property
    def dir(self) -> Path:
        return root() / self.id

    @property
    def script_path(self) -> Path:
        return self.dir / "script.json"

    @property
    def media_path(self) -> Path:
        return self.dir / "script_media.json"

    def upload(self, kind: str) -> Path | None:
        name = self.uploads.get(kind)
        path = self.dir / "uploads" / name if name else None
        return path if path and path.is_file() else None

    def take_dir(self, n: int) -> Path:
        return self.dir / "takes" / f"{n:02d}"


def root() -> Path:
    path = config.workspace() / "videos"
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, data: Any) -> None:
    """Write beside the file, then swap, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{store.new_id()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ── videos ────────────────────────────────────────────────────────────────────

def _slug(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:40].strip("-")
    return slug or "video"


def _name_from(brief: str) -> str:
    words = brief.split()
    name = ""
    for word in words:
        if len(name) + len(word) > 70:
            return name + "…"
        name = f"{name} {word}".strip()
    return name or "Untitled video"


STYLES = ("split_listicle", "talking_head", "pictures")


def style_fields(style: str) -> dict[str, Any]:
    """A style the screens offer -> how it is kept. Without filming there is no split layout."""
    if style not in STYLES:
        raise ValueError(f"Unknown style {style!r}. Use one of: {', '.join(STYLES)}.")
    if style == "pictures":
        return {"template": Template.TALKING_HEAD, "mode": "pictures"}
    return {"template": Template(style), "mode": "clip"}


def create(*, title: str = "", brief: str = "", channel: str = "instagram",
           style: str = "split_listicle") -> Video:
    config.channel(channel)
    title = title.strip() or _name_from(brief)
    video = Video(id=f"{_slug(title)}-{store.new_id()[:6]}", title=title[:120], brief=brief.strip(),
                  channel=channel, **style_fields(style))
    save(video)
    return video


def save(video: Video) -> Video:
    video.updated_at = now()
    with _lock:
        write_json(video.dir / "video.json", video.model_dump(mode="json"))
    return video


def get(video_id: str) -> Video:
    if not _ID.match(video_id or ""):
        raise NotFound(video_id)
    data = read_json(root() / video_id / "video.json")
    if data is None:
        raise NotFound(video_id)
    data["id"] = video_id
    return Video.model_validate(data)


def update(video_id: str, change) -> Video:
    """Read, change and save under one lock, so a finishing job and a click can't undo each other."""
    with _lock:
        video = get(video_id)
        change(video)
        return save(video)


def list_all() -> list[Video]:
    found = []
    for path in root().glob("*/video.json"):
        try:
            found.append(get(path.parent.name))
        except (NotFound, ValueError):
            continue
    return sorted(found, key=lambda v: v.updated_at, reverse=True)


def bin_video(video_id: str) -> Path:
    """Move a video out of the list. Its files stay in `videos/_bin`."""
    video = get(video_id)
    dest = root() / "_bin" / f"{video.id}-{store.new_id()[:4]}"
    dest.parent.mkdir(exist_ok=True)
    os.replace(video.dir, dest)
    return dest


# ── scripts ───────────────────────────────────────────────────────────────────

def script_hash(script: DirectedScript) -> str:
    return hashlib.sha256(script.model_dump_json().encode("utf-8")).hexdigest()[:16]


def load_script(video: Video) -> DirectedScript | None:
    return load_outline(video.script_path) if video.script_path.is_file() else None


def put_script(video_id: str, script: DirectedScript, order: list[int | None] | None = None) -> Video:
    """Save the script. `order` says which old shot each new one came from, so pictures
    and choices follow their shots when you move, add or delete one."""
    video = get(video_id)
    before = read_json(video.script_path, {}) or {}
    save_script(script, video.script_path)
    if order is not None:
        with _lock:
            for name in ("pictures.json", "choices.json"):
                kept = read_json(video.dir / name, {}) or {}
                if kept:
                    write_json(video.dir / name, {str(new): kept[str(old)] for new, old in enumerate(order)
                                                  if old is not None and str(old) in kept})

    def change(v: Video) -> None:
        if v.mode == "clip":
            v.template = script.template
        own_name = v.title not in (_name_from(v.brief)[:120], str(before.get("title", "")).strip()[:120])
        if script.title.strip() and not own_name:           # a name you typed stays
            v.title = script.title.strip()[:120]

    return update(video_id, change)


def media_script(video: Video, script: DirectedScript) -> DirectedScript:
    """The current script with every picture that still exists put on its shot."""
    out = script.model_copy(deep=True)
    for i, path in pictures(video).items():
        if i < len(out.beats):
            out.beats[i].broll = str(path)
    return out


def pictures(video: Video) -> dict[int, Path]:
    """Shot number (from 0) -> its picture or clip file."""
    names = read_json(video.dir / "pictures.json", {}) or {}
    found = {}
    for key, name in names.items():
        path = video.dir / "broll" / name
        if path.is_file():
            found[int(key)] = path
    return found


def set_picture(video: Video, shot: int, path: Path | None) -> None:
    with _lock:
        names = read_json(video.dir / "pictures.json", {}) or {}
        if path is None:
            names.pop(str(shot), None)
        else:
            names[str(shot)] = path.resolve().relative_to((video.dir / "broll").resolve()).as_posix()
        write_json(video.dir / "pictures.json", names)


def adopt_pictures(video_id: str) -> None:
    """A script made elsewhere can name picture files that already exist. Copy them in, so they
    count as this video's pictures and can be changed here like any other."""
    video = get(video_id)
    script, have = load_script(video), pictures(video)
    if script is None:
        return
    found = False
    for i, beat in enumerate(script.beats):
        path = existing_path(beat.broll)
        if i in have or path is None or path.suffix.lower() not in IMAGE_EXT | VIDEO_EXT or not path.is_file():
            continue
        dest = video.dir / "broll" / "yours" / f"picture-{store.new_id()[:8]}{path.suffix.lower()}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        set_picture(video, i, dest)
        beat.broll, found = "", True
    if found:
        put_script(video_id, script)


_CTA = re.compile(r"\b(comment|follow|subscribe|save this|share this|dm me|link in bio)\b"
                  r"|कमेंट|कॉमेंट|फ़ॉलो|फॉलो|सब्सक्राइब|शेयर कर", re.IGNORECASE)
_NUMBERED = re.compile(r"^\s*(number\s+\w+|\d+\s*[.):]|नंबर|पहला|पहली|दूसरा|दूसरी|तीसरा|तीसरी|चौथा|चौथी)",
                       re.IGNORECASE)
_CARD = re.compile(r"^\s*\[([^\]]+)\]\s*(.*)$", re.DOTALL)


def script_from_text(text: str, *, title: str = "", template: str | None = None) -> DirectedScript:
    """Turn pasted words into shots: one paragraph (or line) each. `[Words]` at the start of one
    becomes its on-screen text. A pasted JSON or YAML script is read as it is."""
    text = text.replace("\r\n", "\n").strip()
    if not text:
        raise ValueError("Paste or type at least two lines, one for each shot.")
    pasted = _outline_from_text(text)
    if pasted is not None:
        return pasted
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) < 2:
        blocks = [b for b in text.split("\n") if b.strip()]
    beats = []
    for i, block in enumerate(blocks):
        card, vo = "", " ".join(block.split())
        m = _CARD.match(vo)
        if m:
            card, vo = m.group(1).strip(), m.group(2).strip() or m.group(1).strip()
        if i == 0:
            kind = BeatKind.HOOK
        elif _CTA.search(vo) and i == len(blocks) - 1:
            kind = BeatKind.CTA
        elif _NUMBERED.match(vo):
            kind = BeatKind.ITEM
        else:
            kind = BeatKind.SETUP
        beats.append(Beat(kind=kind, vo=vo, on_screen=card))
    items = sum(b.kind == BeatKind.ITEM for b in beats)
    chosen = Template(template) if template else (
        Template.SPLIT_LISTICLE if items >= 2 else Template.TALKING_HEAD)
    return DirectedScript(title=title or " ".join(beats[0].vo.split()[:8]), template=chosen, beats=beats)


def _outline_from_text(text: str) -> DirectedScript | None:
    import yaml

    fenced = re.search(r"```(?:json|ya?ml)?\s*\n(.*?)```", text, re.DOTALL)
    body = fenced.group(1) if fenced else text
    if "beats" not in body:
        return None
    try:
        data = yaml.safe_load(body)          # JSON is YAML too
    except yaml.YAMLError:
        return None
    if isinstance(data, dict) and isinstance(data.get("beats"), list):
        return DirectedScript.model_validate(data)
    return None


def starter_script(title: str, template: str) -> DirectedScript:
    """Empty shots with the right shape, for someone writing by hand."""
    middle = BeatKind.ITEM if template == Template.SPLIT_LISTICLE.value else BeatKind.SETUP
    kinds = [BeatKind.HOOK, middle, middle, BeatKind.PAYOFF, BeatKind.CTA]
    return DirectedScript(title=title or "Untitled video", template=Template(template),
                          beats=[Beat(kind=k, vo="") for k in kinds])
