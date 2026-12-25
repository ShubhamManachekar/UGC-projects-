"""Runs one step at a time in its own process, so it can be stopped and can't take the app down.

The worker prints plain log text plus lines that start with `@@`, each a small JSON event
(what it is doing now, what it has spent, the result). Everything is redacted before it is kept.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from .. import config, store
from ..utils import kill_tree
from . import plain, videos

STEP_NAMES = {
    "write_quick": "Writing the script", "write_crew": "Writing the script with the crew",
    "write_signin": "Writing the script on your sign-ins", "direct": "The lead director plans the shots",
    "pictures": "Making the pictures", "render": "Making the video", "stage": "Drawing in 3D",
    "inspect": "Having the crew watch it", "reference": "Studying the reference reel",
}
ACTIVE = ("waiting", "running")


def _file_env() -> dict[str, str | None]:
    path = config.env_file()
    return dict(dotenv_values(path)) if path.is_file() else {}


_AT_START = _file_env()


def child_env() -> dict[str, str]:
    """This process's environment without anything it took from `.env`, so the child reads the
    file as it is now. UTF-8 is forced because Windows would garble Hindi otherwise."""
    env = dict(os.environ)
    for name, value in _AT_START.items():
        if env.get(name) == (value or ""):
            env.pop(name, None)
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    # Without a sign-in, Google's library goes looking for a Google Cloud server around this one.
    # That takes about ten seconds each time and never finds one on a PC. Only the app says so:
    # the commands can run on such a server.
    env.setdefault("NO_GCE_CHECK", "true")
    return env


class Jobs:
    def __init__(self, *, owner: bool = True) -> None:
        """`owner` is the one process that runs jobs. Others, like `ugc videos`, only look."""
        self._lock = threading.RLock()
        self._wake = threading.Condition(self._lock)
        self._jobs: dict[str, dict[str, Any]] = {}
        self._queue: deque[str] = deque()
        self._proc: subprocess.Popen | None = None
        self._current = ""
        self._closing = False
        self._load(owner)
        threading.Thread(target=self._loop, name="ugc-jobs", daemon=True).start()

    # ── reading ───────────────────────────────────────────────────────────────

    def list(self, video_id: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            jobs = [dict(j) for j in self._jobs.values() if video_id in (None, j["video"])]
        return sorted(jobs, key=lambda j: j["created_at"], reverse=True)[:limit]

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if job_id not in self._jobs:
                raise videos.NotFound(job_id)
            return dict(self._jobs[job_id])

    def busy(self, video_id: str) -> bool:
        return any(j["state"] in ACTIVE for j in self.list(video_id))

    def log(self, job_id: str) -> str:
        path = self._path(self.get(job_id)).with_suffix(".log")
        return path.read_text(encoding="utf-8", errors="replace")[-20000:] if path.is_file() else ""

    # ── running ───────────────────────────────────────────────────────────────

    def start(self, video: videos.Video, step: str, options: dict[str, Any],
              estimate: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if self._closing:
                raise RuntimeError("The app is closing.")
            if self.busy(video.id):
                raise RuntimeError("Something is already running for this video. Wait for it, or stop it.")
            job = {"id": store.new_id(), "video": video.id, "video_title": video.title, "step": step,
                   "name": STEP_NAMES[step], "options": options, "estimate": estimate, "state": "waiting",
                   "doing": "Waiting for its turn", "done_steps": [], "created_at": videos.now(),
                   "started_at": "", "ended_at": "", "spent_usd": 0.0, "result": {}, "error": None}
            self._jobs[job["id"]] = job
            self._save(job)
            self._queue.append(job["id"])
            self._wake.notify_all()
            return dict(job)

    def stop(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise videos.NotFound(job_id)
            if job["state"] == "waiting":
                self._queue = deque(j for j in self._queue if j != job_id)
                self._end(job, "stopped", doing="Stopped before it started")
            elif job["state"] == "running":
                job["stopping"] = True
                job["doing"] = "Stopping"
                if self._proc and self._current == job_id:
                    kill_tree(self._proc)
            return dict(job)

    def close(self) -> None:
        with self._lock:
            self._closing = True
            for job_id in list(self._queue):
                self.stop(job_id)
            proc, current = self._proc, self._current
            self._wake.notify_all()
        if proc and current:
            self.stop(current)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass

    def _loop(self) -> None:
        while True:
            with self._lock:
                while not self._queue and not self._closing:
                    self._wake.wait()
                if self._closing:
                    return
                job = self._jobs[self._queue.popleft()]
                job.update(state="running", started_at=videos.now(), doing="Starting")
                self._current = job["id"]
                self._save(job)
                spec = self._path(job).with_suffix(".spec")
                videos.write_json(spec, {k: job[k] for k in ("id", "video", "step", "options")})
                try:
                    self._proc = _spawn(spec)
                except OSError as exc:
                    self._end(job, "failed", error=plain.explain(f"{type(exc).__name__}: {exc}"))
                    continue
            self._follow(job)

    def _follow(self, job: dict[str, Any]) -> None:
        proc, tail, error = self._proc, deque(maxlen=60), ""
        assert proc is not None and proc.stdout is not None
        with self._path(job).with_suffix(".log").open("a", encoding="utf-8") as log:
            for line in proc.stdout:
                line = plain.redact(line.rstrip("\n"))
                if not line.startswith("@@"):
                    log.write(line + "\n")
                    tail.append(line)
                    continue
                try:
                    event = json.loads(line[2:])
                except ValueError:
                    continue
                with self._lock:
                    if "doing" in event and not job.get("stopping"):
                        # `more`: the same thing, further along, so it isn't another step
                        if job["doing"] not in ("Starting", event["doing"]) and not event.get("more"):
                            job["done_steps"] = [*job["done_steps"], job["doing"]][-30:]
                        job["doing"] = event["doing"]
                        if not event.get("more"):
                            log.write(f"> {event['doing']}\n")
                    if "spent_usd" in event:
                        job["spent_usd"] = event["spent_usd"]
                    if "result" in event:
                        job["result"] = event["result"]
                    error = event.get("error", error)
        code = proc.wait()
        if job["spent_usd"]:                               # before "done", so a finished job's cost is always counted
            def add(v: videos.Video) -> None:
                v.spent_usd = round(v.spent_usd + job["spent_usd"], 4)

            try:
                videos.update(job["video"], add)
            except (videos.NotFound, OSError):             # the job must still end; its own file keeps the cost
                pass
        with self._lock:
            self._proc, self._current = None, ""
            if job["doing"] not in ("Starting", "Stopping") and code == 0:
                job["done_steps"] = [*job["done_steps"], job["doing"]]
            if job.pop("stopping", False):
                self._end(job, "stopped", doing="You stopped this")
            elif code == 0 and not error:
                self._end(job, "done", doing="Done")
            else:
                self._end(job, "failed", error=plain.explain(error or "\n".join(tail) or f"exit code {code}"))

    # ── keeping ───────────────────────────────────────────────────────────────

    def _end(self, job: dict[str, Any], state: str, *, doing: str = "", error: dict | None = None) -> None:
        job.update(state=state, ended_at=videos.now(), error=error,
                   doing=doing or (error or {}).get("what", ""))
        self._save(job)

    def _path(self, job: dict[str, Any]) -> Path:
        return videos.root() / job["video"] / "jobs" / f"{job['id']}.json"

    def _save(self, job: dict[str, Any]) -> None:
        path = self._path(job)
        if path.parent.parent.is_dir():                    # the video may have been binned
            videos.write_json(path, job)

    def _load(self, owner: bool) -> None:
        """Jobs from earlier runs. One that was still going was cut off when the app closed."""
        for path in videos.root().glob("*/jobs/*.json"):
            job = videos.read_json(path)
            if not isinstance(job, dict) or "id" not in job:
                continue
            job["video"] = path.parent.parent.name
            if owner and job.get("state") in ACTIVE:
                job.update(state="stopped", doing="The app was closed while this ran", ended_at=videos.now())
                videos.write_json(path, job)
            self._jobs[job["id"]] = job


def python() -> list[str]:
    """Start one of this project's modules. The switches say again what `child_env` says, because
    the Python inside the Windows app ignores those settings on purpose."""
    return [sys.executable, "-X", "utf8", "-u", "-m"]


def _spawn(spec: Path) -> subprocess.Popen:
    extra: dict[str, Any] = {"start_new_session": True}
    if sys.platform == "win32":
        extra = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return subprocess.Popen([*python(), "ugc.app.worker", str(spec)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=child_env(), **extra)

