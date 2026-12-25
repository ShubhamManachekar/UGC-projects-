"""Frame size, panel geometry and colours shared by the renderer, the overlays and the
OpenFilm export."""
from __future__ import annotations

W, H = 1080, 1920
PANEL_H = 960
# Instagram and TikTok draw their own title bar over the top ~200px: keep key text below it.
SAFE_TOP = 200
BROLL_W, BROLL_H, BROLL_Y = 736, 414, 280   # 16:9, even sizes for the encoder
BG = "0x0e0f13"
ACCENT = "0xffd400"
LABEL = "0xff5a4e"
