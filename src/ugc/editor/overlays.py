"""Everything drawn over the speaker as ffmpeg filters: the top panel, titles and progress bar.

Text goes through files in the work folder, so no line needs escaping inside a filter.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

from ..direction.models import Template, shows_number
from ..utils import existing_path
from .layout import ACCENT, BG, LABEL, SAFE_TOP, H, W
from .timeline import BeatSpan

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".gif"}


def _txt(work: Path, name: str, text: str) -> str:
    (work / name).write_text(text, encoding="utf-8")
    return name


def _wrap(text: str, width: int) -> str:
    """Wrap to at most `width` chars a line, with the lines balanced (no lone last word)."""
    lines = textwrap.wrap(text, width=width, break_long_words=False)
    if len(lines) > 1:
        target = -(-len(text) // len(lines))            # ceil: even split over the same line count
        for w in range(target, width + 1):
            bal = textwrap.wrap(text, width=w, break_long_words=False)
            if len(bal) == len(lines):
                lines = bal
                break
    return "\n".join(lines) or text


def between(a: float, b: float) -> str:
    return f"enable='between(t,{a:.3f},{b:.3f})'"


def broll_kind(path: str) -> str:
    p = existing_path(path)
    if p is None or not p.is_file():
        return ""
    ext = p.suffix.lower()
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else ""


def panel_filters(spans: list[BeatSpan], work: Path, template: Template) -> list[str]:
    """drawbox/drawtext filters for the top panel (split) or title text (talking head)."""
    f: list[str] = []
    font = "font.ttf"
    items = [s for s in spans if s.counter]
    if template == Template.SPLIT_LISTICLE:
        # Progress row: one square per list item, filled once the item starts.
        x0, y0, size, gap = 270, SAFE_TOP + 10, 34, 10
        for k, s in enumerate(items):
            x = x0 + k * (size + gap)
            f.append(f"drawbox=x={x}:y={y0}:w={size}:h={size}:color=white@0.35:t=3")
            f.append(f"drawbox=x={x}:y={y0}:w={size}:h={size}:color={ACCENT}@1:t=fill:"
                     f"enable='gte(t,{s.start:.3f})'")
    for s in spans:
        en = between(s.start, s.end)
        fade = f"alpha='min(1,(t-{s.start:.3f})/0.18)'"
        if template == Template.SPLIT_LISTICLE:
            if s.counter:
                f.append(f"drawbox=x=60:y={SAFE_TOP}:w=180:h=56:color=white@1:t=fill:{en}")
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'c{s.index}.txt', s.counter)}:"
                         f"expansion=none:fontsize=38:fontcolor=0x111111:x=60+(180-text_w)/2:"
                         f"y={SAFE_TOP}+(56-text_h)/2:{en}")
            has_broll = bool(broll_kind(s.broll))
            if s.headline:
                y = "715" if has_broll else "(960-text_h)/2-60"
                f.append(f"drawtext=fontfile={font}:textfile="
                         f"{_txt(work, f'h{s.index}.txt', _wrap(s.headline, 24 if has_broll else 16))}:expansion=none:"
                         f"fontsize={64 if has_broll else 92}:fontcolor=white:line_spacing=12:"
                         f"x=(w-text_w)/2:y={y}:{fade}:{en}")
            if s.label:
                ly = "805" if has_broll else "600"
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'l{s.index}.txt', s.label)}:"
                         f"expansion=none:fontsize=40:fontcolor={LABEL}:x=(w-text_w)/2:y={ly}:{fade}:{en}")
        elif s.headline:   # talking head: a boxed title near the top
            f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'h{s.index}.txt', _wrap(s.headline, 18))}:"
                     f"expansion=none:fontsize=76:fontcolor=white:line_spacing=10:box=1:"
                     f"boxcolor=black@0.55:boxborderw=26:x=(w-text_w)/2:y=300:{fade}:{en}")
            if s.counter:
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'c{s.index}.txt', s.counter)}:"
                         f"expansion=none:fontsize=40:fontcolor=0x111111:box=1:boxcolor=white@1:"
                         f"boxborderw=14:x=60:y={SAFE_TOP}:{en}")
    return f


# ── progress bar (idea from reel 18): show where the video is and what is still to come ──

BAR_X, BAR_W, BAR_Y, BAR_H = 120, W - 240, H - 350 - 60, 8
TRACK = "0x3a3f4a"


def progress_markers(spans: list[BeatSpan], duration: float) -> list[tuple[float, str]]:
    """(time, label) for each promised beat: proof and payoff beats, and any beat with a number."""
    out = []
    for s in spans:
        if s.kind in ("proof", "payoff") or shows_number(s.headline):
            label = "NUMBER" if shows_number(s.headline) else s.kind.upper()
            if 0 < s.start < duration:
                out.append((s.start, label))
    return out[-4:]                                   # a few promises, not a ruler


def progress_graph(spans: list[BeatSpan], duration: float, fps: int, cur: str) -> list[str]:
    d = max(duration, 0.1)
    g = [f"color=c={TRACK}:s={BAR_W}x{BAR_H}:r={fps}:d={d:.3f}[pbtrack]",
         f"color=c={ACCENT}:s={BAR_W}x{BAR_H}:r={fps}:d={d:.3f}[pbfill]",
         f"[pbtrack][pbfill]overlay=x='-w+w*t/{d:.3f}':y=0:eval=frame[pbbar]",
         f"[{cur}][pbbar]overlay={BAR_X}:{BAR_Y}:shortest=1[pbar]"]
    return g


def progress_labels(spans: list[BeatSpan], duration: float, work: Path) -> list[str]:
    """A flag per promised beat: white with a "?" until the video reaches it, then filled in."""
    f = []
    font = "font.ttf"                                 # copied into the work folder by render_edit()
    for k, (t, label) in enumerate(progress_markers(spans, duration)):
        x = BAR_X + int(BAR_W * t / max(duration, 0.1))
        f.append(f"drawbox=x={x - 2}:y={BAR_Y - 34}:w=4:h={34 + BAR_H}:color=white@0.9:t=fill")
        for suffix, color, enable in ((" ?", "white", f"lt(t,{t:.3f})"), ("", ACCENT, f"gte(t,{t:.3f})")):
            name = _txt(work, f"pb{k}{'q' if suffix else 'd'}.txt", label + suffix)
            f.append(f"drawtext=fontfile={font}:textfile={name}:expansion=none:fontsize=24:"
                     f"fontcolor={color}:box=1:boxcolor={BG}@0.85:boxborderw=6:"
                     f"x={x + 8}:y={BAR_Y - 34}:enable='{enable}'")
    return f
