"""Fonts that can draw the words on a card (Latin, Devanagari and other Indian scripts), and a
width estimate used to fit words inside their box without measuring libraries."""
from __future__ import annotations

import platform
from pathlib import Path

DEVANAGARI = (0x0900, 0x097F)
# Marks that sit on or under a letter and add little or no width.
_MARKS = set(range(0x0900, 0x0904)) | set(range(0x093A, 0x0950)) | set(range(0x0951, 0x0958)) | {
    0x0962, 0x0963}


def has_script(text: str, lo_hi: tuple[int, int] = DEVANAGARI) -> bool:
    lo, hi = lo_hi
    return any(lo <= ord(c) <= hi for c in text or "")


def font_for(text: str) -> Path:
    """A bold font that covers `text`. Uses the editor's script-aware picker."""
    try:
        from ..editor.fonts import font_for_text  # after the editor split
    except ImportError:
        from ..editor.render import font_for_text
    font = font_for_text(text)
    if has_script(text) and platform.system() == "Windows":
        nirmala = Path(r"C:\Windows\Fonts\NirmalaB.ttf")
        if nirmala.is_file():
            return nirmala
    return font


def text_width(text: str, size: float) -> float:
    """A safe (slightly generous) estimate of the drawn width of `text` in a bold sans."""
    w = 0.0
    for ch in text or "":
        o = ord(ch)
        if ch == " ":
            w += 0.30
        elif o in _MARKS:
            w += 0.12
        elif DEVANAGARI[0] <= o <= DEVANAGARI[1]:
            w += 0.72
        elif ch.isupper() or ch in "mwMW@%&":
            w += 0.74
        elif ch.isdigit():
            w += 0.62
        elif ch in "il.,:;'!|1":
            w += 0.32
        else:
            w += 0.60
    return w * size


def wrap(text: str, size: float, max_w: float, max_lines: int = 3) -> list[str]:
    """Greedy word wrap by estimated width."""
    words, lines, cur = (text or "").split(), [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if cur and text_width(trial, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines[:max_lines] if len(lines) <= max_lines else [*lines[: max_lines - 1],
                                                                " ".join(lines[max_lines - 1:])]
