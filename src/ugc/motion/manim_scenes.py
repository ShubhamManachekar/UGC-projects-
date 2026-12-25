"""Manim scenes: numbers that count, bars that grow, steps that connect.

Manim Community (MIT) renders with Cairo and Pango, so text needs no LaTeX. Install with the
`motion` extra: `pip install -e ".[motion]"` (Linux also needs the Pango headers to build).
"""
from __future__ import annotations

import shutil
import tempfile
from itertools import pairwise
from pathlib import Path

from .models import MotionScene

FRAME_H = 16.0                                   # scene units; width follows the aspect ratio
# Windows has no bold font that Manim finds Hindi letters in, so the project brings one.
HINDI_FILE = Path(__file__).parents[1] / "app" / "static" / "fonts" / "AnekDevanagari-Bold.ttf"


def _font(text: str) -> str:
    return "Anek Devanagari" if any("\u0900" <= ch <= "\u097f" for ch in text) else "Inter"


def available() -> str | None:
    """None when Manim can render, else the reason it can't."""
    try:
        import manim  # noqa: F401
    except ImportError:
        return 'Manim is not installed: pip install -e ".[motion]"'
    return None


def render_manim(spec: MotionScene, out: Path) -> Path:
    import manim as m

    reason = available()
    if reason:
        raise RuntimeError(reason)
    pal = spec.palette
    frame_w = FRAME_H * spec.width / spec.height
    body = _BUILDERS[spec.kind]

    class _Scene(m.Scene):
        def construct(self):
            self.camera.background_color = pal.bg
            title = None
            if spec.title:
                title = m.Text(spec.title, font=_font(spec.title), weight=m.BOLD, color=pal.ink)
                title.scale_to_fit_width(min(title.width, frame_w * 0.86))
                title.to_edge(m.UP, buff=FRAME_H * 0.12)
                self.play(m.FadeIn(title, shift=m.DOWN * 0.3), run_time=0.5)
            used = 0.5 if title else 0.0
            used += body(self, m, spec, frame_w, below=title)
            rest = spec.duration_sec - used
            if rest > 0.05:
                self.wait(rest)

    with tempfile.TemporaryDirectory() as tmp, m.register_font(str(HINDI_FILE)), m.tempconfig({
        "pixel_width": spec.width, "pixel_height": spec.height, "frame_rate": spec.fps,
        "frame_height": FRAME_H, "frame_width": frame_w, "media_dir": tmp,
        "output_file": "scene", "disable_caching": True, "verbosity": "ERROR",
        "progress_bar": "none", "write_to_movie": True,
    }):
        scene = _Scene()
        scene.render()
        made = Path(scene.renderer.file_writer.movie_file_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(made, out)
    return out


# ── scene bodies: each animates and returns the seconds it used ─────────────────

def _counter(self, m, spec: MotionScene, frame_w: float, *, below=None) -> float:
    target = spec.values[0] if spec.values else 100
    fmt = "{:,.0f}" if float(target).is_integer() else "{:,.1f}"
    tracker = m.ValueTracker(0)

    def draw():
        t = m.Text(fmt.format(tracker.get_value()), font="Inter", weight=m.BOLD, font_size=200,
                   color=spec.palette.accent)
        if t.width > frame_w * 0.86:
            t.scale_to_fit_width(frame_w * 0.86)
        return t.move_to(m.ORIGIN)

    num = m.always_redraw(draw)
    said = spec.labels[0] if spec.labels else spec.subtitle or ""
    label = m.Text(said, font=_font(said),
                   color=spec.palette.ink, font_size=56).move_to(m.DOWN * 2.2)
    self.add(num)
    run = max(1.0, spec.duration_sec * 0.5)
    self.play(tracker.animate.set_value(target), rate_func=m.rate_functions.ease_out_cubic,
              run_time=run)
    self.play(m.FadeIn(label, shift=m.UP * 0.2), run_time=0.6)
    return run + 0.6


def _bars(self, m, spec: MotionScene, frame_w: float, *, below=None) -> float:
    vals = spec.values or [3, 5, 2, 8, 6]
    labels = spec.labels or [""] * len(vals)
    top = max(vals) or 1
    width = frame_w * 0.8 / len(vals)
    max_h = FRAME_H * 0.42
    bars = m.VGroup()
    for v in vals:
        color = spec.palette.accent if v == top else spec.palette.ink
        bars.add(m.Rectangle(width=width * 0.72, height=max(0.02, v / top * max_h),
                             fill_color=color, fill_opacity=1, stroke_width=0))
    bars.arrange(m.RIGHT, buff=width * 0.28, aligned_edge=m.DOWN).move_to(m.DOWN * 1.2)
    texts = m.VGroup(*[m.Text(str(lab), font=_font(str(lab)), font_size=30, color=spec.palette.ink)
                       .next_to(b, m.DOWN, buff=0.25) for b, lab in zip(bars, labels, strict=False)])
    nums = m.VGroup(*[m.Text(f"{v:g}", font="Inter", weight=m.BOLD, font_size=36,
                             color=spec.palette.ink).next_to(b, m.UP, buff=0.2)
                      for b, v in zip(bars, vals, strict=False)])
    self.play(m.LaggedStart(*[m.GrowFromEdge(b, m.DOWN) for b in bars], lag_ratio=0.15),
              m.FadeIn(texts), run_time=1.6, rate_func=m.rate_functions.ease_out_cubic)
    self.play(m.LaggedStart(*[m.FadeIn(n, shift=m.UP * 0.2) for n in nums], lag_ratio=0.1), run_time=0.7)
    return 2.3


def _steps(self, m, spec: MotionScene, frame_w: float, *, below=None) -> float:
    names = spec.labels or ["Idea", "Script", "Edit", "Post"]
    boxes = m.VGroup()
    for i, name in enumerate(names[:6]):
        t = m.Text(name, font=_font(name), weight=m.BOLD, font_size=44,
                   color=spec.palette.bg if i == len(names) - 1 else spec.palette.ink)
        r = m.RoundedRectangle(corner_radius=0.25, width=max(t.width + 1.0, frame_w * 0.55),
                               height=t.height + 0.9, stroke_color=spec.palette.ink, stroke_width=4,
                               fill_color=spec.palette.accent if i == len(names) - 1 else spec.palette.bg,
                               fill_opacity=1)
        boxes.add(m.VGroup(r, t))
    boxes.arrange(m.DOWN, buff=0.9).move_to(m.DOWN * 0.8)
    arrows = [m.Arrow(a.get_bottom(), b.get_top(), buff=0.12, color=spec.palette.accent,
                      stroke_width=8, max_tip_length_to_length_ratio=0.35)
              for a, b in pairwise(boxes)]
    used = 0.0
    self.play(m.FadeIn(boxes[0], shift=m.UP * 0.3), run_time=0.45)
    used += 0.45
    for arrow, nxt in zip(arrows, boxes[1:], strict=False):
        self.play(m.GrowArrow(arrow), run_time=0.3)
        self.play(m.FadeIn(nxt, shift=m.UP * 0.3), run_time=0.35)
        used += 0.65
    return used


_BUILDERS = {"counter": _counter, "bars": _bars, "steps": _steps}
