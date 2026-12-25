"""Shared helpers: HTTP download, polling, file naming, JSON from model replies."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import requests


def download(url: str, dest: Path, timeout: int = 120) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in r.iter_content(chunk_size=1 << 16):
                fh.write(chunk)
    return dest


def poll_until(
    fn: Callable[[], dict],
    *,
    is_done: Callable[[dict], bool],
    interval: float = 4.0,
    timeout: float = 600.0,
) -> dict:
    """Poll a status function until done or timeout. Returns the final payload."""
    deadline = time.time() + timeout
    while True:
        payload = fn()
        if is_done(payload):
            return payload
        if time.time() > deadline:
            raise TimeoutError("Polling timed out waiting for provider job to finish.")
        time.sleep(interval)


def existing_path(text: str) -> Path | None:
    """The file or folder `text` names, or None when it's something else, such as a description.
    A script's `broll` and `sfx` can be either. Asking the system about a long sentence raises
    "File name too long" on Linux and macOS, and similar errors on Windows."""
    try:
        path = Path(text)
        return path if text and path.exists() else None
    except (OSError, ValueError):
        return None


def item_dir(workspace: Path, item_id: str) -> Path:
    d = workspace / item_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def kill_tree(proc: subprocess.Popen) -> None:
    """Stop a program and everything it started. On Linux and macOS it has to have been started
    with `start_new_session=True`."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def parse_json(text: str) -> dict:
    """The JSON object in a model reply, ignoring code fences and any prose around it."""
    text = text.strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model reply held no JSON object.")
    return json.loads(text[start : end + 1])
