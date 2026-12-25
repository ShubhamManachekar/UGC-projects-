"""Image generation for b-roll panels and backgrounds.

Providers (config/providers.yaml -> visuals):
- gemini: Gemini image models on the Gemini API (API key or Google sign-in).
- openai: GPT Image models on the OpenAI Images API (API key).
- gemini_signin, chatgpt_signin: pictures on your own plan, through the sign-in of the tool on
  this PC (`director/signin.py`). No key and no bill, so they're only used when asked for by name.
- local:  a designed title card drawn with ffmpeg. Free, no network.
`auto` picks gemini, then openai, then local, by which sign-in is available.
"""
from __future__ import annotations

import base64
import shutil
from pathlib import Path

import requests

from .. import auth, config
from ..director.cards import layout
from ..editor import media
from ..editor.fonts import font_for_text
from .look import with_look

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
OPENAI_URL = "https://api.openai.com/v1/images/generations"

ON_YOUR_PLAN = ("gemini_signin", "chatgpt_signin")

DEFAULTS = {
    "image_provider": "auto",
    "gemini_image_model": "gemini-nano-banana-2.1",
    "openai_image_model": "gpt-image-2.6-flare",
    "openai_size": "1024x1536",
    "style": "clean modern editorial illustration, bold shapes, high contrast, no text",
}


def visuals_config() -> dict:
    cfg = dict(DEFAULTS)
    cfg.update(config.providers().get("visuals", {}) or {})
    return cfg


def pick_provider(name: str = "auto") -> str:
    if name != "auto":
        return name
    if auth.has_google():
        return "gemini"
    if auth.has_openai():
        return "openai"
    return "local"


def generate_image(prompt: str, out: Path, *, provider: str = "auto", aspect: str = "16:9",
                   title: str = "", cfg: dict | None = None) -> tuple[Path, str]:
    """Make one picture; returns (path, provider used)."""
    cfg = cfg or visuals_config()
    used = pick_provider(provider if provider != "auto" else cfg["image_provider"])
    out.parent.mkdir(parents=True, exist_ok=True)
    full = f"{with_look(prompt, cfg.get('look'))}. {cfg['style']}. SFW."
    if used == "gemini":
        return gemini_image(full, out, model=cfg["gemini_image_model"], aspect=aspect), used
    if used in ON_YOUR_PLAN:
        from ..director import signin_pictures as own

        make, ready = ((own.antigravity_picture, own.antigravity_ready) if used == "gemini_signin"
                       else (own.codex_picture, own.codex_ready))
        if why := ready():                        # switched off, signed out, or on a key that sends a bill
            raise RuntimeError(why)
        width, height = (1280, 720) if aspect == "16:9" else (1080, 1920)
        return make(full, out, width=width, height=height), used
    if used == "openai":
        size = cfg["openai_size"] if aspect == "9:16" else "1536x1024"
        return openai_image(full, out, model=cfg["openai_image_model"], size=size), used
    return local_card(title or prompt, out, aspect=aspect), "local"


def gemini_image(prompt: str, out: Path, *, model: str, aspect: str = "16:9") -> Path:
    resp = requests.post(
        GEMINI_URL.format(model=model), headers=auth.google_headers(), timeout=180,
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseModalities": ["IMAGE"],
                                   "imageConfig": {"aspectRatio": aspect}}},
    )
    _raise(resp, "Gemini image")
    out.write_bytes(base64.b64decode(extract_gemini_image(resp.json())))
    return out


def extract_gemini_image(data: dict) -> str:
    for cand in data.get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            inline = part.get("inline_data") or part.get("inlineData")
            if inline and inline.get("data"):
                return inline["data"]
    reason = (data.get("promptFeedback") or {}).get("blockReason") or "no image in the reply"
    raise RuntimeError(f"Gemini returned no image ({reason}).")


def openai_image(prompt: str, out: Path, *, model: str, size: str) -> Path:
    resp = requests.post(OPENAI_URL, headers=auth.openai_headers(), timeout=180,
                         json={"model": model, "prompt": prompt, "size": size, "n": 1})
    _raise(resp, "OpenAI image")
    data = resp.json().get("data") or []
    if not data or not data[0].get("b64_json"):
        raise RuntimeError("OpenAI returned no image.")
    out.write_bytes(base64.b64decode(data[0]["b64_json"]))
    return out


def local_card(text: str, out: Path, *, aspect: str = "16:9") -> Path:
    """A free fallback: a gradient card with the beat's words, drawn by ffmpeg."""
    w, h = (960, 540) if aspect == "16:9" else (1080, 1920)
    out = out.with_suffix(".png")
    lines, size = layout(text, w, max_size=h / 7)
    # Bytes, because Windows would write \r\n and ffmpeg draws that as two line breaks.
    (out.parent / "_card.txt").write_bytes("\n".join(lines).encode())
    shutil.copy(font_for_text(text), out.parent / "_font.ttf")
    # Bare names + cwd: a Windows drive colon in a path breaks ffmpeg's filter parser.
    media.run_ffmpeg([
        "-f", "lavfi", "-i",
        f"gradients=s={w}x{h}:c0=0x1f2a44:c1=0x3b2f63:x0=0:y0=0:x1={w}:y1={h}:d=1",
        "-vf", (f"drawbox=x=24:y=24:w={w - 48}:h={h - 48}:color=white@0.18:t=4,"
               f"drawtext=fontfile=_font.ttf:textfile=_card.txt:expansion=none:"
               f"fontsize={size}:fontcolor=white:line_spacing=10:x=(w-text_w)/2:y=(h-text_h)/2"),
        "-frames:v", "1", out.name], cwd=out.parent)
    for name in ("_card.txt", "_font.ttf"):
        (out.parent / name).unlink(missing_ok=True)
    return out


def _raise(resp, what: str) -> None:
    if resp.status_code >= 400:
        raise RuntimeError(f"{what} request failed ({resp.status_code}): {resp.text[:300]}")
