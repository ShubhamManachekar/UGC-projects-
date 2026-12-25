"""Finds Blender on this computer and runs one job in it.

Blender is a separate program (free, GPL) that you install yourself; the project only starts it.
Looked for in this order: `UGC_BLENDER` or `stage3d.blender` in config/providers.yaml, the PATH,
the usual install folders, then the `bpy` Python package if it is there.
"""
from __future__ import annotations

import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .catalog import SCENE

WORKER = SCENE / "worker.py"
OLDEST = (4, 0)
INSTALL = {"win32": "winget install -e --id BlenderFoundation.Blender", "darwin": "brew install --cask blender"}
_VERSION = re.compile(r"Blender (\d+)\.(\d+)")


class BlenderError(RuntimeError):
    """Blender stopped. The message starts with "Blender:" and says why in plain words."""


def install_command() -> str:
    return INSTALL.get(sys.platform, "sudo snap install blender --classic")


def _configured() -> str:
    from .. import config

    return os.environ.get("UGC_BLENDER") or str((config.providers().get("stage3d") or {}).get("blender") or "")


def _usual_places() -> list[Path]:
    if sys.platform == "win32":
        roots = {os.environ.get(k, "") for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")}
        found = [p for r in roots if r for p in Path(r, "Blender Foundation").glob("Blender*/blender.exe")]
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            found += Path(local, "Programs", "Blender Foundation").glob("Blender*/blender.exe")
        return sorted(found, key=_folder_version, reverse=True)
    if sys.platform == "darwin":
        return [Path("/Applications/Blender.app/Contents/MacOS/Blender")]
    return [Path("/snap/bin/blender"), Path("/usr/local/bin/blender")]


def _folder_version(path: Path) -> tuple[int, ...]:
    """`Blender 5.10` is newer than `Blender 5.9`."""
    return tuple(int(n) for n in re.findall(r"\d+", path.parent.name)) or (0,)


@functools.lru_cache(maxsize=8)
def _version(exe: str, _changed: float) -> tuple[int, int] | None:
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60, check=False,
                             encoding="utf-8", errors="replace").stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = _VERSION.search(out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def find() -> tuple[list[str], str] | None:
    """(how to start it, what it is), or None. An old Blender is only used if there is no newer one."""
    named = _configured()
    places = [Path(named)] if named else [
        *([Path(p)] if (p := shutil.which("blender")) else []), *_usual_places()]
    for exe in places:
        if exe.is_file() and (v := _version(str(exe), exe.stat().st_mtime)) and v >= OLDEST:
            return [str(exe), "-b", "--factory-startup", "-noaudio", "-P", str(WORKER), "--"], f"Blender {v[0]}.{v[1]}"
    if not named and importlib.util.find_spec("bpy"):
        return [sys.executable, str(WORKER)], "Blender as a Python package"
    return None


def available() -> str | None:
    """None when 3D sets can render here, else the reason they can't."""
    named = _configured()
    if named and not Path(named).is_file():
        return f"Blender isn't at {named}. Fix UGC_BLENDER or `stage3d.blender`."
    if find() is None:
        return f"Blender is not installed. It's free: get it from blender.org, or in a terminal: `{install_command()}`"
    if not shutil.which("ffmpeg"):
        return "ffmpeg is not installed."
    return None


def run(job: dict[str, Any], on_event: Callable[[dict[str, Any]], None] | None = None) -> list[dict[str, Any]]:
    """Run one job and return its events. Blender is stopped if this program is interrupted."""
    how = find()
    if how is None:
        raise BlenderError(f"Blender: {available()}")
    events: list[dict[str, Any]] = []
    tail: deque[str] = deque(maxlen=25)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "job.json")
        path.write_text(json.dumps(job), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        proc = subprocess.Popen([*how[0], str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env, **flags)
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if not line.startswith("@@"):
                    tail.append(line.rstrip())
                    continue
                try:
                    event = json.loads(line[2:])
                except ValueError:
                    continue
                events.append(event)
                if on_event:
                    on_event(event)
            code = proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    error = next((e["error"] for e in events if "error" in e), "")
    if error or not any(e.get("done") for e in events):
        said = error or " ".join(x for x in tail if x and "(unknown)" not in x)[-300:] or f"exit code {code}"
        print("\n".join(tail))
        raise BlenderError(f"Blender: the 3D scene didn't finish ({said}). The frames that are done are kept, "
                           "so trying again carries on from there.")
    return events
