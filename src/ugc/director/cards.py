"""Cards the director draws: the full-frame title card and the small technique card (name, one
plain line and an optional STEP 02/05 bar, reels 20 and 22). Words are sized and wrapped so they
always fit their box, in Latin or Devanagari script."""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..editor import media
from .fonts import font_for, text_width, wrap

SAFE_BOTTOM = 350 / 1920     # share of the height kept clear for the app's buttons (rule Q10)


def safe_fit(strength: float) -> float:
    """Share of the width the words may take so a camera move of this strength never cuts them:
    zoomed by z = 1 + strength and panned to either edge, centred text of share f stays inside
    while z * (1 + f) / 2 <= 1."""
    return max(0.4, min(0.86, 2 / (1 + strength) - 1 - 0.04))


def layout(text: str, width: int, *, fit: float = 0.86, max_lines: int = 4,
           max_size: float | None = None) -> tuple[list[str], int]:
    """(lines, font size in px) so every line takes at most `fit` of the width."""
    words = " ".join((text or " ").split()) or " "
    size = min(width * 0.13, max_size or width)
    while True:
        lines = wrap(words, size, width * fit, max_lines)
        if max(text_width(line, size) for line in lines) <= width * fit or size < 24:
            return lines, max(int(size), 24)
        size *= 0.92


def title_card(text: str, out: Path, width: int, height: int, *, accent: str = "0xffb347",
               fit: float = 0.86) -> Path:
    out = out.with_suffix(".png")
    work = out.parent
    shutil.copy(font_for(text), work / "_card_font.ttf")
    lines, size = layout(text, width, fit=fit)
    lead = int(size * 1.25)
    top = int(height * 0.30) - (len(lines) * lead) // 2
    draws = []
    for i, line in enumerate(lines):
        name = f"{out.stem}_l{i}.txt"
        (work / name).write_text(line, encoding="utf-8")
        draws.append(f"drawtext=fontfile=_card_font.ttf:expansion=none:textfile={name}:fontsize={size}:"
                     f"fontcolor=0xf4f1ea:x=(w-text_w)/2:y={top + i * lead}")
    bar_y = top + len(lines) * lead + int(size * 0.25)
    draws.append(f"drawbox=x=(iw-{int(width * 0.18)})/2:y={bar_y}:w={int(width * 0.18)}:"
                 f"h={max(4, int(height * 0.006))}:color={accent}:t=fill")
    media.run_ffmpeg([
        "-f", "lavfi", "-i",
        f"gradients=s={width}x{height}:c0=0x14151c:c1=0x262a44:x0=0:y0=0:x1={width}:y1={height}:d=1",
        "-vf", ",".join(draws), "-frames:v", "1", out.name], cwd=work)
    return out


@dataclass
class CardLine:
    key: str
    text: str
    size: int
    x: int
    y: int


@dataclass
class CardLayout:
    x: int
    y: int
    w: int
    h: int
    pad: int
    lines: list[CardLine] = field(default_factory=list)
    step: tuple[int, int] | None = None          # (current, total)
    step_y: int = 0

    def inner_width(self) -> int:
        return self.w - 2 * self.pad


def technique_layout(technique: str, note: str, step: str, width: int, height: int, *,
                     avoid: tuple[int, int, int, int] | None = None,
                     reserve_bottom: int = 0) -> CardLayout:
    """Where the technique card and its words go, sized so nothing runs outside the box.
    `avoid` is a box (x, y, w, h) the card should not cover, such as a diagram."""
    k = width / 1080
    margin, pad = int(70 * k), int(30 * k)
    max_inner = width - 2 * margin - 2 * pad
    name_size = 54 * k
    while text_width(technique, name_size) > max_inner and name_size > 34 * k:
        name_size *= 0.94
    name_lines = wrap(technique, name_size, max_inner, 2)
    note_size = 30 * k
    note_lines = wrap(note, note_size, max_inner, 3) if note else []
    while note_lines and max(text_width(n, note_size) for n in note_lines) > max_inner and \
            note_size > 22 * k:
        note_size *= 0.94
        note_lines = wrap(note, note_size, max_inner, 3)
    widths = [text_width(n, name_size) for n in name_lines] + \
             [text_width(n, note_size) for n in note_lines]
    step_pair = None
    if step:
        cur, total = (int(p) for p in step.split("/"))
        step_pair = (cur, total)
        widths.append(520 * k)
    inner = int(min(max_inner, max(widths or [0])))
    y = int(height * 0.60)
    cl = CardLayout(x=margin, y=y, w=inner + 2 * pad, h=0, pad=pad, step=step_pair)
    cy = y + int(24 * k)
    if step_pair:
        cl.step_y = cy
        cy += int(48 * k)
    for n in name_lines:
        cl.lines.append(CardLine("name", n, int(name_size), margin + pad, cy))
        cy += int(name_size * 1.3)
    for n in note_lines:
        cl.lines.append(CardLine("note", n, int(note_size), margin + pad, cy))
        cy += int(note_size * 1.45)
    cl.h = cy - y + int(14 * k)
    limit = int(height * (1 - SAFE_BOTTOM)) - reserve_bottom
    top_safe = int(height * 200 / 1920)
    if avoid:
        ay, ah = avoid[1], avoid[3]
        gap = int(30 * k)
        if ay + ah + gap + cl.h <= limit:           # room below the diagram
            target = ay + ah + gap
        elif ay - gap - cl.h >= top_safe:           # else above it
            target = ay - gap - cl.h
        else:
            target = cl.y
        shift = cl.y - target
        cl.y -= shift
        cl.step_y -= shift
        for line in cl.lines:
            line.y -= shift
    if cl.y + cl.h > limit:                         # lift the card above the app's buttons
        shift = cl.y + cl.h - limit
        cl.y -= shift
        cl.step_y -= shift
        for line in cl.lines:
            line.y -= shift
    return cl


def source_line(source: str, width: int, height: int) -> tuple[str, int, int, int]:
    """("Source: X", font size, x, y) for the attribution under everything else, just above the
    app's buttons (rule Q32)."""
    k = width / 1080
    size = int(28 * k)
    text = f"Source: {source.strip()}"
    while text_width(text, size) > width - 2 * 70 * k and size > 18 * k:
        size = int(size * 0.92)
    y = int(height * (1 - SAFE_BOTTOM)) - int(size * 1.9)
    return text, size, int(70 * k), y
