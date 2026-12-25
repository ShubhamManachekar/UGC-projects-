"""Find a bold font on this machine, including one that can draw Indian and Arabic scripts."""
from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path


def _fc_match(pattern: str) -> Path | None:
    """The font file fontconfig picks for `pattern`; None without fontconfig or a match."""
    if not shutil.which("fc-match"):
        return None
    out = subprocess.run(["fc-match", "-f", "%{file}", pattern],
                         capture_output=True, text=True, check=False)
    path = Path(out.stdout.strip())
    return path if out.returncode == 0 and path.is_file() else None


def find_font(preferred: str | None = None) -> Path:
    if preferred and Path(preferred).is_file():
        return Path(preferred)
    for name in ("Inter:bold", "Montserrat:bold", "DejaVu Sans:bold", "sans:bold"):
        if (match := _fc_match(name)):
            return match
    candidates = {
        "Windows": [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"],
        "Darwin": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                   "/Library/Fonts/Arial Bold.ttf"],
    }.get(platform.system(), ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
    for c in candidates:
        if Path(c).is_file():
            return Path(c)
    raise RuntimeError("No bold font found. Pass font='path/to/font.ttf'.")


# Scripts that Latin fonts like Inter don't cover, and the fontconfig language that finds one.
_SCRIPTS = {
    "hi": (0x0900, 0x097F),   # Devanagari: Hindi, Marathi
    "bn": (0x0980, 0x09FF),   # Bengali
    "gu": (0x0A80, 0x0AFF),   # Gujarati
    "pa": (0x0A00, 0x0A7F),   # Gurmukhi
    "ta": (0x0B80, 0x0BFF),   # Tamil
    "te": (0x0C00, 0x0C7F),   # Telugu
    "ar": (0x0600, 0x06FF),   # Arabic, Urdu
}


# Shipped with the app: Windows has no Hindi letters in its bold fonts, only inside a font collection.
HINDI_FONT = Path(__file__).parents[1] / "app" / "static" / "fonts" / "AnekDevanagari-Bold.ttf"


def font_for_text(text: str, preferred: str | None = None) -> Path:
    """A bold font that can draw `text`: Inter for Latin, a matching font for Indian scripts."""
    if preferred and Path(preferred).is_file():
        return Path(preferred)
    for lang, (lo, hi) in _SCRIPTS.items():
        if any(lo <= ord(ch) <= hi for ch in text):
            if lang == "hi":
                return HINDI_FONT
            if match := _fc_match(f":lang={lang}:bold"):
                return match
    return find_font(preferred)


def font_family(path: Path) -> str:
    """Family name of a font file (for the caption style); 'Arial' when it can't be read."""
    if shutil.which("fc-scan"):
        out = subprocess.run(["fc-scan", "-f", "%{family[0]}", str(path)],
                             capture_output=True, text=True, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    return "Arial"
