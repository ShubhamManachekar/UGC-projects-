"""Every visual tool the director can pick, what it is good for, and whether it runs here.

Availability is checked on the machine, so a plan never asks for a tool that can't run: each
tool has a fallback chain that ends at the free local card. Paid tools stay off until a key or
sign-in is set up (README), and nothing paid runs without being configured on purpose.
"""
from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tool:
    name: str
    label: str
    makes: str                     # video | picture | footage
    cost: str                      # free | paid | plan (uses a subscription's limits)
    signin: str                    # none | api key | api key or sign-in | sign-in
    good_for: tuple[str, ...]
    fallbacks: tuple[str, ...] = ()
    native_moves: tuple[str, ...] = ()     # camera moves the tool draws itself
    needs_source: bool = False             # only usable when the plan gives a file
    overlay: bool = False                  # only ever laid over another picture
    check: Callable[[], str | None] = field(default=lambda: None, compare=False, repr=False)


def _ffmpeg() -> str | None:
    return None if shutil.which("ffmpeg") else "ffmpeg is not installed"


def _three() -> str | None:
    from ..motion import three

    return three.available()


def _manim() -> str | None:
    from ..motion import manim_scenes

    return manim_scenes.available()


def _blender() -> str | None:
    from ..stage3d import blender

    return blender.available()


def _mascot() -> str | None:
    from ..stage3d import catalog, cutout

    # any mascot will do here; whether it is the one a shot asks for is checked with the shot
    return None if any(cutout.available(c) is None for c in catalog.CHARACTERS) else cutout.available()


def _gemini() -> str | None:
    from ..auth import has_google

    return None if has_google() else "no GEMINI_API_KEY or Google sign-in"


def _openai() -> str | None:
    from ..auth import has_openai

    return None if has_openai() else "no OPENAI_API_KEY"


def _omni() -> str | None:
    from ..auth import has_google

    return None if has_google() else "no GEMINI_API_KEY or Google sign-in (Omni Flash)"


def _antigravity() -> str | None:
    from .signin_pictures import antigravity_ready

    return antigravity_ready()


def _codex() -> str | None:
    from .signin_pictures import codex_ready

    return codex_ready()



TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("speaker", "Speaker on camera", "footage", "free", "none",
         ("hook", "opinion", "cta", "trust"), ("card",), needs_source=True, check=_ffmpeg),
    Tool("screen", "Screen recording", "footage", "free", "none",
         ("proof", "demo", "steps"), ("card",), needs_source=True, check=_ffmpeg),
    Tool("picture", "Your own picture or still", "picture", "free", "none",
         ("place", "product", "before/after"), ("card",), needs_source=True, check=_ffmpeg),
    Tool("card", "Designed title card (ffmpeg)", "picture", "free", "none",
         ("headline", "list item", "cta", "fallback"), (), check=_ffmpeg),
    Tool("three", "3D scene in code (Three.js)", "video", "free", "none",
         ("hook", "pile-up", "debris", "3D chart"), ("manim", "card"),
         native_moves=("orbit", "push_in"), check=_three),
    Tool("blender", "Real 3D set with the mascot (Blender)", "video", "free", "none",
         ("story", "place", "character", "mood"), ("three", "card"),
         native_moves=("static", "push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down",
                       "orbit", "parallax", "handheld"), check=_blender),
    Tool("mascot", "The mascot over a picture", "video", "free", "none",
         ("reaction", "guide"), overlay=True, check=_mascot),
    Tool("manim", "Numbers, charts and diagrams (Manim)", "video", "free", "none",
         ("number", "chart", "steps"), ("card",), check=_manim),
    Tool("gemini_image", "Gemini picture", "picture", "paid", "api key or sign-in",
         ("scene", "product", "illustration"),
         ("antigravity_image", "codex_image", "openai_image", "card"), check=_gemini),
    Tool("openai_image", "OpenAI picture", "picture", "paid", "api key",
         ("scene", "product", "illustration"),
         ("codex_image", "antigravity_image", "gemini_image", "card"), check=_openai),
    Tool("omni_clip", "Generated video clip (Gemini Omni Flash)", "video", "paid", "api key or sign-in",
         ("action", "atmosphere"), ("gemini_image", "openai_image", "card"), check=_omni),
    # Signed-in picture tools on your PC, no key: Antigravity on your Google sign-in and Codex on
    # your ChatGPT sign-in (both tested on the PC). They draw on your plans' limits.
    Tool("antigravity_image", "Gemini picture via your Google sign-in (Antigravity)", "picture",
         "plan", "sign-in", ("scene", "product", "illustration"),
         ("codex_image", "gemini_image", "openai_image", "card"), check=_antigravity),
    Tool("codex_image", "ChatGPT picture via your ChatGPT sign-in (Codex)", "picture", "plan",
         "sign-in", ("scene", "product", "illustration"),
         ("antigravity_image", "openai_image", "gemini_image", "card"),
         check=_codex),
]}


def tool_status() -> dict[str, str | None]:
    """Each tool mapped to None (ready) or the reason it can't run here."""
    out: dict[str, str | None] = {}
    for name, tool in TOOLS.items():
        try:
            out[name] = tool.check()
        except Exception as exc:  # noqa: BLE001  a broken check means "not available"
            out[name] = f"check failed: {exc}"
    return out


def resolve(name: str, status: dict[str, str | None], *, has_source: bool = False) -> tuple[str, str]:
    """(tool to use, reason it was swapped or ""). Walks the fallback chain to the card."""
    seen: list[str] = []
    queue = [name]
    while queue:
        cur = queue.pop(0)
        if cur in seen or cur not in TOOLS:
            continue
        seen.append(cur)
        tool = TOOLS[cur]
        ready = status.get(cur) is None and (has_source or not tool.needs_source)
        if ready:
            if cur == name:
                return cur, ""
            why = status.get(name) or ("no file given" if TOOLS.get(name) and
                                       TOOLS[name].needs_source else "not available")
            return cur, f"{name} unavailable ({why})"
        queue.extend(tool.fallbacks)
    return "card", f"{name} unavailable and no fallback ran"
