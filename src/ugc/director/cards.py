"""The director's own title card: words wrapped to fit the frame, sized so the longest line
fits, set in the upper-middle safe zone over a dark gradient with an accent bar."""
from __future__ import annotations

import shutil
import textwrap
from pathlib import Path

from ..editor import media


def safe_fit(strength: float) -> float:
    """Share of the width the words may take so a camera move of this strength never cuts them:
    zoomed by z = 1 + strength and panned to either edge, centred text of share f stays inside
    while z * (1 + f) / 2 <= 1."""
    return max(0.4, min(0.86, 2 / (1 + strength) - 1 - 0.04))


def layout(text: str, width: int, *, max_chars: int = 14,
           fit: float = 0.86) -> tuple[list[str], int]:
    """(lines, font size in px) so the longest line takes at most `fit` of the width."""
    words = " ".join((text or " ").split())
    lines = textwrap.wrap(words, max_chars, break_long_words=False) or [" "]
    longest = max(len(line) for line in lines)
    size = int(min(width * 0.13, width * fit / (0.56 * max(longest, 1))))
    return lines[:4], max(size, 24)


def title_card(text: str, out: Path, width: int, height: int, *, accent: str = "0xffb347",
               fit: float = 0.86) -> Path:
    from ..editor.render import find_font

    out = out.with_suffix(".png")
    work = out.parent
    shutil.copy(find_font(), work / "_card_font.ttf")
    lines, size = layout(text, width, fit=fit)
    lead = int(size * 1.18)
    top = int(height * 0.30) - (len(lines) * lead) // 2
    draws = []
    for i, line in enumerate(lines):
        name = f"{out.stem}_l{i}.txt"
        (work / name).write_text(line, encoding="utf-8")
        draws.append(f"drawtext=fontfile=_card_font.ttf:textfile={name}:fontsize={size}:"
                     f"fontcolor=0xf4f1ea:x=(w-text_w)/2:y={top + i * lead}")
    bar_y = top + len(lines) * lead + int(size * 0.25)
    draws.append(f"drawbox=x=(iw-{int(width * 0.18)})/2:y={bar_y}:w={int(width * 0.18)}:"
                 f"h={max(4, int(height * 0.006))}:color={accent}:t=fill")
    media.run_ffmpeg([
        "-f", "lavfi", "-i",
        f"gradients=s={width}x{height}:c0=0x14151c:c1=0x262a44:x0=0:y0=0:x1={width}:y1={height}:d=1",
        "-vf", ",".join(draws), "-frames:v", "1", out.name], cwd=work)
    return out
