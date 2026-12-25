"""Configuration loading: .env + YAML config files.

The settings come from the project root (the dir containing `config/`). Your own things, the
`.env` keys file and the `content/` folder, sit there too, unless `UGC_HOME` names another folder:
the Windows app does that, because the folder it is installed in isn't a place for your files.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


def project_root() -> Path:
    """Walk up from this file until we find the `config/` directory."""
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "config").is_dir():
            return parent
    # Fallback: two levels up from src/ugc/
    return here.parents[2]


ROOT = project_root()
# The Windows app (packaging/windows) has this file; a copy of the project doesn't.
PACKAGED = (ROOT / "packaged.json").is_file()


def home() -> Path:
    """The folder with your keys file and your videos."""
    return Path(os.environ.get("UGC_HOME") or ROOT)


def env_file() -> Path:
    return home() / ".env"


load_dotenv(env_file())


def bundled(rel: str) -> str | None:
    """A program that came with the Windows app, or None."""
    path = ROOT.parent / "tools" / rel
    return str(path) if PACKAGED and path.is_file() else None


def _own_programs_on_path() -> None:
    """ffmpeg can sit next to this Python (`.venv\\Scripts`), which is only on the PATH of an
    activated terminal and not when the app is opened with a double-click. The Windows app brings
    the ffmpeg it was tested with, so that one goes first."""
    here, path = str(Path(sys.executable).parent), os.environ.get("PATH", "")
    if PACKAGED:
        own = str(ROOT.parent / "tools" / "ffmpeg")
        if own not in path.split(os.pathsep):
            os.environ["PATH"] = f"{own}{os.pathsep}{path}"
        return
    if here not in path.split(os.pathsep):
        os.environ["PATH"] = f"{path}{os.pathsep}{here}" if path else here


_own_programs_on_path()


def _load_yaml(rel: str) -> dict[str, Any]:
    path = ROOT / rel
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def channels() -> dict[str, Any]:
    return _load_yaml("config/channels.yaml")


@lru_cache(maxsize=1)
def providers() -> dict[str, Any]:
    return _load_yaml("config/providers.yaml")


@lru_cache(maxsize=1)
def personas() -> dict[str, Any]:
    return _load_yaml("config/persona.yaml")


def channel(name: str) -> dict[str, Any]:
    chans = channels()
    if name not in chans:
        raise KeyError(f"Unknown channel '{name}'. Available: {', '.join(chans)}")
    return chans[name]


def persona(name: str) -> dict[str, Any]:
    p = personas()
    if name not in p:
        raise KeyError(f"Unknown persona '{name}'. Available: {', '.join(p)}")
    return p[name]


def env(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key, default)


def require_env(key: str) -> str:
    val = os.environ.get(key)
    if not val:
        raise RuntimeError(
            f"Missing required environment variable {key}. "
            f"Add it to {env_file()} (see .env.example). No mock fallback exists."
        )
    return val


def workspace() -> Path:
    ws = home() / os.environ.get("UGC_WORKSPACE", "content")
    ws.mkdir(parents=True, exist_ok=True)
    return ws
