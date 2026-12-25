"""What is signed in, what is installed, and how to get the rest. Never reads a key's value out.

Run as `python -m ugc.app.services` it prints JSON. The app runs it that way, so a key you just
added to `.env` counts without a restart.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from typing import Any

from .. import auth, config

READY, NEEDS, MISSING = "ready", "needs_sign_in", "not_installed"

# auth.status() name -> what the screens say about it
_AI = {
    "claude": ("Claude, with a key", "Writes and directs scripts, checks finished videos", "Paid, by use",
               "Run `ant auth login`, or fill in ANTHROPIC_API_KEY in your keys file."),
    "gemini": ("Gemini, with a key", "AI pictures and moving clips", "Paid, about ₹3 a picture",
               "Fill in GEMINI_API_KEY in your keys file, or sign in with Google (see the README)."),
    "openai": ("OpenAI (ChatGPT), with a key", "AI pictures", "Paid, by use",
               "Fill in OPENAI_API_KEY in your keys file."),
}
_KEYS = [
    ("elevenlabs", "ElevenLabs", "Voice for `ugc run`", ["ELEVENLABS_API_KEY"]),
    ("heygen", "HeyGen", "Talking avatar for `ugc run`", ["HEYGEN_API_KEY"]),
    ("replicate", "Replicate", "Persona pictures for `ugc run`", ["REPLICATE_API_TOKEN"]),
    ("fal", "fal", "Dance and motion clips for `ugc run`", ["FAL_KEY"]),
    ("youtube", "YouTube trends", "Finds what's trending", ["YOUTUBE_API_KEY"]),
    ("instagram", "Instagram", "Posting from the command line", ["IG_ACCESS_TOKEN", "IG_BUSINESS_ACCOUNT_ID"]),
]


_REPAIR = "It's part of this app, but it doesn't start. Run the UGC studio installer again to put it back."
_IN_THE_APP = {
    **dict.fromkeys(("ffmpeg", "three", "manim", "tool:card", "tool:three", "tool:manim"), _REPAIR),
    "whisper": "This isn't in the Windows app. Captions on your own clip are timed from your script instead."}


def _row(id_: str, name: str, group: str, state: str, use: str, *, how: str = "", cost: str = "",
         fix: str = "", needed: bool = False) -> dict[str, Any]:
    return {"id": id_, "name": name, "group": group, "state": state, "use": use, "how": how,
            "cost": cost, "fix": "" if state == READY else fix, "needed": needed}


def collect() -> list[dict[str, Any]]:
    rows = []
    for name, how in auth.status().items():
        title, use, cost, fix = _AI.get(name, (name.replace("_", " ").title(), "", "", "See the README."))
        ready = how not in ("", "none")
        rows.append(_row(name, title, "ai", READY if ready else NEEDS, use, cost=cost, fix=fix,
                         how=("Key found" if "key" in how.lower() else "Signed in") if ready else ""))
    ff = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
    rows.append(_row("ffmpeg", "ffmpeg", "tool", READY if ff else MISSING, "Cuts, captions, sound and the final file",
                     cost="Free", needed=True, fix="In a terminal: `winget install Gyan.FFmpeg`" if
                     sys.platform == "win32" else "Install ffmpeg with your system's package manager."))
    rows.append(_row("whisper", "Caption listener (faster-whisper)", "tool",
                     READY if importlib.util.find_spec("faster_whisper") else MISSING,
                     "Listens to your clip so captions match your words", cost="Free",
                     fix="In the project folder: `pip install -e \".[captions]\"`"))
    rows += _motion() + _director()
    if config.PACKAGED:                          # no terminal, and no `ugc run`, in the Windows app
        for row in rows:
            if row["fix"] and (row["group"] == "tool" or row["id"].startswith("tool:")):
                row["fix"] = _IN_THE_APP.get(row["id"], row["fix"])
        return rows
    for id_, name, use, names in _KEYS:
        have = all(config.env(k) for k in names)
        rows.append(_row(id_, name, "other", READY if have else NEEDS, use, cost="Its own account",
                         how="Key found" if have else "", fix=f"Fill in {' and '.join(names)} in your keys file."))
    return rows


def _motion() -> list[dict[str, Any]]:
    from ..motion import availability

    about = {"three": ("3D shapes (Three.js)", "Windows piling up, flying debris, 3D bars"),
             "manim": ("Numbers and charts (Manim)", "Counters, bar charts, step diagrams")}
    rows = []
    for name, reason in availability().items():
        title, use = about.get(name, (name, ""))
        rows.append(_row(name, title, "tool", MISSING if reason else READY, use, cost="Free", fix=reason or ""))
    return rows + _stage()


def _stage() -> list[dict[str, Any]]:
    """Blender for the 3D sets, and the mascot's ready-made pictures."""
    from ..stage3d import blender, catalog, cutout, render

    why = blender.available()
    found = blender.find()
    card = render.device(ask=False)
    how = "" if why or not found else f"with {found[1]}" + (f" on your {card.split(' (')[0]}" if card else "")
    who = catalog.CHARACTERS[catalog.default_character()]["name"].split(",")[0]
    pack = cutout.has_any(catalog.default_character())
    return [
        _row("blender", "3D sets (Blender)", "tool", MISSING if why else READY, "Real rooms with the mascot acting in them, light and camera moves",
             how=how, cost="Free, a separate program", fix=why or ""),
        _row("mascot", f"{who}'s ready-made pictures", "tool", READY if pack else MISSING,
             f"{who} in front of any picture, without a 3D render", cost="Free",
             fix="Add the pack you were given (a zip file)." + ("" if why else " Without it, Blender draws each feeling the first time you use it."))]


def _director() -> list[dict[str, Any]]:
    """The crew on your sign-ins, and whether each of the director's tools runs here."""
    from . import director

    if not director.available():
        return []
    from ..director.tools import tool_status

    return director.signin_rows() + director.crew_rows() + [
        _row(f"tool:{name}", name, "director", MISSING if why else READY, "", fix=why or "")
        for name, why in tool_status().items()]


def tool_status(rows: list[dict[str, Any]]) -> dict[str, str | None]:
    """The director's own shape, read back from the rows above."""
    return {r["id"][5:]: r["fix"] or None for r in rows if r["group"] == "director"}


def fresh(timeout: float = 180) -> list[dict[str, Any]]:
    """Look again in a new process, which reads `.env` from scratch. The first time after an install is
    slow, because Windows checks every file of Manim as it is opened."""
    from .jobs import child_env, python

    out = subprocess.run([*python(), "ugc.app.services"], capture_output=True, text=True,
                         encoding="utf-8", timeout=timeout, check=False, env=child_env())
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return collect()


if __name__ == "__main__":
    print(json.dumps(collect()))
