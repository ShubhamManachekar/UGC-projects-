"""Camera moves as ffmpeg filters that really render: per-frame zoom and crop, easing, shake.

Each move is three curves over the shot's progress e (0..1, eased): zoom z(e) >= 1, and where
the crop window sits inside the zoomed frame, fx(e) and fy(e) from 0 (left/top) to 1. Handheld
adds a sum of slow sines on top. The frame is first fitted to the output size, so every move
works the same on a still, a motion scene or footage.
"""
from __future__ import annotations

from .plan import Camera

PI = "PI"


def progress(cam: Camera, length: float) -> str:
    """Eased progress 0..1 as an ffmpeg expression of t (seconds into the shot)."""
    a, b = cam.start * length, cam.end * length
    p = f"clip((t-{a:.4f})/{max(b - a, 1e-3):.4f},0,1)"
    if cam.ease == "linear":
        return p
    if cam.ease == "ease_in":
        return f"pow({p},2)"
    if cam.ease == "ease_out":
        return f"(1-pow(1-{p},2))"
    return f"(pow({p},2)*(3-2*{p}))"          # smoothstep


def curves(cam: Camera, e: str) -> tuple[str, str, str]:
    """(zoom, fx, fy) expressions for a move, given the eased progress expression e."""
    s = cam.strength
    hold = f"{1 + s:.4f}"
    m = cam.move
    if m == "push_in":
        return f"(1+{s:.4f}*{e})", "0.5", "0.5"
    if m == "pull_out":
        return f"(1+{s:.4f}*(1-{e}))", "0.5", "0.5"
    if m == "pan_left":                         # camera travels left: window slides right->left
        return hold, f"(1-{e})", "0.5"
    if m == "pan_right":
        return hold, f"{e}", "0.5"
    if m == "tilt_up":
        return hold, "0.5", f"(1-{e})"
    if m == "tilt_down":
        return hold, "0.5", f"{e}"
    if m == "orbit":                            # an arc: sideways travel with a gentle push
        return (f"(1+{s:.4f}*(0.7+0.3*sin({PI}*{e})))", f"(0.5-0.5*cos({PI}*{e}))",
                f"(0.5-0.25*sin({PI}*{e}))")
    if m == "parallax":                         # base layer: slow drift, overlays move faster
        return f"(1+{s:.4f})", f"(0.25+0.5*{e})", "0.5"
    if m == "handheld":
        return f"(1+{max(s, 0.04):.4f})", "0.5", "0.5"
    return "1", "0.5", "0.5"


def _shake(cam: Camera, width: int, axis: int) -> str:
    if cam.move != "handheld" and not cam.shake_px:
        return "0"
    amp = (cam.shake_px or 10.0) * width / 1080
    f1, f2, ph = (0.9, 2.3, 0.0) if axis == 0 else (0.7, 1.9, 1.3)
    return f"({amp:.2f}*(0.7*sin(2*{PI}*{f1}*t+{ph})+0.3*sin(2*{PI}*{f2}*t+{ph + 0.5})))"


def camera_filter(cam: Camera, length: float, width: int, height: int) -> str:
    """Filter chain: fit to WxH, zoom per frame, crop back to WxH along the move."""
    w, h = width, height
    fit = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1")
    if cam.move == "static" and not cam.shake_px:
        return fit
    e = progress(cam, length)
    z, fx, fy = curves(cam, e)
    # Shake needs a margin even without zoom; keep at least 3% headroom.
    zz = f"max({z},1.03)" if (cam.move == "handheld" or cam.shake_px) else z
    zoom = (f"scale=w='trunc({w}*{zz}/2)*2':h='trunc({h}*{zz}/2)*2':eval=frame:"
            f"flags=bicubic")
    sx, sy = _shake(cam, w, 0), _shake(cam, w, 1)
    x = f"clip((in_w-{w})*{fx}+{sx},0,in_w-{w})"
    y = f"clip((in_h-{h})*{fy}+{sy},0,in_h-{h})"
    crop = f"crop={w}:{h}:x='{x}':y='{y}'"
    return f"{fit},{zoom},{crop},setsar=1"


def overlay_x(cam: Camera, length: float, x0_px: float, width: int, depth: float) -> str:
    """Overlay x for parallax: a foreground layer travels `depth` times the base layer's drift."""
    if cam.move not in ("parallax", "pan_left", "pan_right"):
        return f"{x0_px:.1f}"
    e = progress(cam, length)
    travel = cam.strength * width * depth
    sign = 1 if cam.move == "pan_left" else -1
    return f"{x0_px:.1f}+{sign}*{travel:.1f}*({e}-0.5)"
