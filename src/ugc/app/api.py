"""What the screens and the command line can ask for. No HTTP here: `server.py` adds that."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .. import config
from ..direction.models import DirectedScript, Template
from ..director import signin
from ..editor.render import GRADES
from ..stage3d import render as stage_render
from ..stage3d.render import FINAL
from ..utils import kill_tree
from ..visuals.images import ON_YOUR_PLAN
from ..visuals.look import LOOKS
from . import costs, director, jobs, plain, plan, services, stage, videos
from .videos import IMAGE_EXT, VIDEO_EXT

AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
UPLOADS = {"footage": VIDEO_EXT - {".gif"}, "music": AUDIO_EXT, "reference": VIDEO_EXT - {".gif"},
           "picture": IMAGE_EXT | VIDEO_EXT}
LICENSES = {"own": "I made it or own it", "cc0": "Free for anyone (CC0)", "public-domain": "Public domain",
            "cc-by": "Free with credit (CC BY)", "cc-by-sa": "Free with credit (CC BY-SA)"}
GRADE_NAMES = {"none": "As filmed", "warm": "Warm", "golden_hour": "Golden hour", "cool": "Cool",
               "punchy": "Punchy", "cinematic": "Film"}


class Refused(Exception):
    """The request can't go ahead. The message is for the user."""

    def __init__(self, message: str, *, code: int = 400, **more: Any):
        super().__init__(message)
        self.code, self.more = code, more


class App:
    def __init__(self, *, owner: bool = True) -> None:
        self.jobs = jobs.Jobs(owner=owner)
        self._services: list[dict[str, Any]] = []
        self._services_at = 0.0
        self._services_lock = threading.Lock()
        self._logins: dict[str, subprocess.Popen] = {}

    # ── fixed choices ─────────────────────────────────────────────────────────

    def boot(self) -> dict[str, Any]:
        channels = [{"id": k, "name": c.get("display_name", k), "max_seconds": int(c.get("max_duration_sec", 60))}
                    for k, c in config.channels().items()]
        styles = [
            {"id": "split_listicle", "name": "Split screen list",
             "about": "Pictures on top, you below, with a 1/5 counter. Good for \"5 things\" videos."},
            {"id": "talking_head", "name": "You, full frame",
             "about": "You fill the screen, with titles over you. No pictures."}]
        if director.available():
            styles.insert(0, {"id": "pictures", "name": "Animated story",
                              "about": "No filming. Pictures, drawn scenes and words, with real camera moves."})
        return {"channels": channels, "kinds": [{"id": k, "name": n} for k, n in plan.KIND_NAMES.items()],
                "styles": styles,
                "grades": [{"id": g, "name": GRADE_NAMES.get(g, g.replace("_", " ").capitalize())} for g in GRADES],
                "looks": [{"id": "", "name": "No set look", "about": "Each picture finds its own light."}]
                + [{"id": k, "name": k.replace("_", " ").capitalize(), "about": "; ".join(v[:3])}
                   for k, v in LOOKS.items()],
                "licenses": [{"id": k, "name": n} for k, n in LICENSES.items()],
                "keys_file": str(config.ROOT / ".env"), "folder": str(videos.root()),
                "inr_per_usd": costs.INR_PER_USD}

    def services(self, *, fresh: bool = False) -> list[dict[str, Any]]:
        with self._services_lock:
            if fresh or not self._services or time.monotonic() - self._services_at > 600:
                self._services, self._services_at = services.fresh(), time.monotonic()
            return self._services

    # ── your own accounts ─────────────────────────────────────────────────────

    def _account(self, account: str) -> str:
        if not director.available() or account not in signin.ACCOUNTS:
            raise Refused("Unknown account.")
        return account

    def connect(self, account: str) -> dict[str, Any]:
        """Start the tool's own sign-in. It opens the browser, and the tool keeps the credentials."""
        account = self._account(account)
        self._stop_login(account)                 # its page was closed, or the first try went wrong
        try:
            self._logins[account] = signin.start_login(account)
        except OSError as exc:
            raise Refused(f"The sign-in didn't start: {exc}.") from exc
        return {"waiting": True, "ready": False}

    def connecting(self, account: str) -> dict[str, Any]:
        """Has the sign-in that `connect` started worked yet?"""
        login = self._logins.get(self._account(account))
        running = login is not None and login.poll() is None
        signin.forget(account)
        now = signin.state(account, switches=False)
        if now.ready:
            with self._services_lock:
                self._services_at = -1e9
        return {"ready": now.ready, "waiting": running and not now.ready, "why": now.why}

    def use_account(self, account: str, on: bool) -> list[dict[str, Any]]:
        signin.switch(self._account(account), on)
        return self.services(fresh=True)

    def _stop_login(self, account: str) -> None:
        login = self._logins.pop(account, None)
        if login is not None:
            kill_tree(login)

    # ── the mascot's ready-made pictures ──────────────────────────────────────

    @staticmethod
    def pack_target(name: str) -> Path:
        if Path(name).suffix.lower() != ".zip":
            raise Refused("Pick the mascot pack, a zip file.")
        folder = stage_render.home() / "incoming"
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{videos.store.new_id()[:8]}.zip"

    def pack_added(self, path: Path) -> list[dict[str, Any]]:
        from ..stage3d import cutout

        try:
            cutout.add_pack(path)
        except (ValueError, OSError) as exc:
            raise Refused(str(exc) if isinstance(exc, ValueError) else "That zip couldn't be read.") from exc
        finally:
            path.unlink(missing_ok=True)
        return self.services(fresh=True)

    def close(self) -> None:
        for account in list(self._logins):
            self._stop_login(account)
        self.jobs.close()

    def ready(self, name: str) -> bool:
        return any(s["id"] == name and s["state"] == services.READY for s in self.services())

    def tool_status(self) -> dict[str, str | None]:
        return services.tool_status(self.services())

    # ── videos ────────────────────────────────────────────────────────────────

    def list_videos(self) -> list[dict[str, Any]]:
        running = {j["video"]: j for j in self.jobs.list(limit=200) if j["state"] in jobs.ACTIVE}
        return [self._card(v, running.get(v.id)) for v in videos.list_all()]

    def _card(self, video: videos.Video, job: dict | None) -> dict[str, Any]:
        script = self._script(video)
        pics = videos.pictures(video)
        first = next((p for _i, p in sorted(pics.items()) if p.suffix.lower() in IMAGE_EXT), None)
        steps = self._steps(video, script, pics)
        return {"id": video.id, "title": video.title, "updated_at": video.updated_at,
                "seconds": script.est_duration() if script else 0, "shots": len(script.beats) if script else 0,
                "steps": steps, "next": self._next(steps), "picture": self._url(video, first) if first else "",
                "job": {k: job[k] for k in ("id", "name", "doing", "state")} if job else None,
                "score": video.takes[-1].score if video.takes else None}

    def view(self, video_id: str) -> dict[str, Any]:
        video = videos.get(video_id)
        script = self._script(video)
        pics = videos.pictures(video)
        max_sec = int(config.channel(video.channel).get("max_duration_sec", 60))
        steps = self._steps(video, script, pics)
        out: dict[str, Any] = {
            **video.model_dump(mode="json"), "steps": steps,
            "style": "pictures" if self._drawn(video) else video.template.value,
            "options": director.catalogue(self.tool_status()) if self._drawn(video) else plan.catalogue(self.ready), "next": self._next(steps), "folder": str(video.dir),
            "script": script.model_dump(mode="json") if script else None,
            "shots": self._shots(video, script, pics) if script else [],
            "report": plain.script_report(script, max_sec=max_sec, brief=video.brief) if script else None,
            "pictures": {str(i): {"url": self._url(video, p), "clip": p.suffix.lower() in VIDEO_EXT}
                         for i, p in pics.items()},
            "upload_urls": {k: self._url(video, p) for k in ("footage", "music", "reference")
                            if (p := video.upload(k))},
            "reference_notes": self._reference(video), "jobs": self.jobs.list(video.id, limit=12)}
        out["stage_note"] = stage.note(out["shots"])
        current = videos.script_hash(script) if script else ""
        out["takes"] = [self._take(video, t, current) for t in reversed(video.takes)]
        return out

    @staticmethod
    def _drawn(video: videos.Video) -> bool:
        """Made without filming. A video of that kind falls back to the clip layout if the
        director's part of the project was taken away."""
        return video.mode == "pictures" and director.available()

    def _shots(self, video: videos.Video, script: DirectedScript, pics: dict[int, Path]) -> list[dict[str, Any]]:
        if self._drawn(video):
            return director.describe(video, script, self.tool_status(), lambda path: self._url(video, path))
        shots, split = plan.describe(script), script.template == Template.SPLIT_LISTICLE
        for s in shots:
            if not split:                    # the editor shows no pictures in this layout
                s.update(tool="face", tool_name="You on camera", cost="free")
            s["waiting"] = s["tool"] not in ("face", "screen") and s["index"] not in pics
            s["empty_top"] = split and s["tool"] == "face" and s["index"] not in pics
        return shots

    def _script(self, video: videos.Video) -> DirectedScript | None:
        try:
            return videos.load_script(video)
        except (ValueError, TypeError, OSError):
            return None

    def _reference(self, video: videos.Video) -> str:
        data = videos.read_json(video.dir / "reference" / "breakdown.json")
        if not data:
            return ""
        from ..direction.models import ReelBreakdown

        return ReelBreakdown.model_validate(data).style_notes()

    def _take(self, video: videos.Video, take: videos.Take, current: str) -> dict[str, Any]:
        folder = video.take_dir(take.n)
        result = videos.read_json(folder / "result.json", {}) or {}
        texts = {name: _read(folder / f"{name}.txt") for name in ("caption", "hashtags", "first_comment")}
        film = folder / "openfilm"
        return {**take.model_dump(), "url": self._url(video, folder / "final.mp4"), "folder": str(folder),
                "old": take.script_hash != current, "notes": [plain.words(n) for n in result.get("notes", [])
                                                              if not n.startswith("Quality ")],
                "spans": [{k: s[k] for k in ("index", "start", "end")} for s in result.get("spans", [])],
                "captions": result.get("captions", ""), "silent": result.get("silent", False), "quality": plain.quality_rows(result.get("quality", []),
                                                                                      stand_in=take.stand_in,
                                                                                      silent=result.get("silent", False)),
                "verdict": videos.read_json(folder / "verdict.json"), "texts": texts,
                "openfilm": str(film) if film.is_dir() else ""}

    @staticmethod
    def _url(video: videos.Video, path: Path) -> str:
        rel = path.resolve().relative_to(video.dir.resolve()).as_posix()
        stamp = int(path.stat().st_mtime) if path.exists() else 0
        return f"/files/{video.id}/{rel}?v={stamp}"

    def _steps(self, video: videos.Video, script: DirectedScript | None, pics: dict[int, Path]) -> dict[str, str]:
        """done | now | later for each step, from what is really in the folder."""
        ready = bool(script) and all(b.vo.strip() for b in script.beats)
        current = videos.script_hash(script) if script else ""
        need = self._waiting(video, script, pics) if ready else []
        finals = [t for t in video.takes if t.script_hash == current and not t.stand_in]
        done = {"idea": bool(video.brief or script), "script": ready, "shots": ready and video.shots_ok,
                "pictures": ready and video.shots_ok and not need,
                "preview": bool(finals), "finish": False}
        out, found = {}, False
        for name, ok in done.items():
            state = "done" if ok and not found else ("later" if found else "now")
            found = found or not ok
            out[name] = state
        return out

    @staticmethod
    def _next(steps: dict[str, str]) -> str:
        return next((k for k, v in steps.items() if v == "now"), "finish")

    def _waiting(self, video: videos.Video, script: DirectedScript, pics: dict[int, Path]) -> list[int]:
        """Shots that can't go into the video until they have a picture."""
        if self._drawn(video):
            return director.waiting(director.wanted(video, script, self.tool_status()), set(pics))
        return [s["index"] for s in self._shots(video, script, pics) if s["waiting"]]

    def create(self, data: dict[str, Any]) -> dict[str, Any]:
        brief = str(data.get("brief", "")).strip()
        if not brief and not str(data.get("title", "")).strip():
            raise Refused("Say in a line what the video is about.")
        video = videos.create(title=str(data.get("title", "")), brief=brief,
                              channel=str(data.get("channel") or next(iter(config.channels()))),
                              style=str(data.get("style") or "split_listicle"))
        return self.view(video.id)

    def create_example(self) -> dict[str, Any]:
        path = config.ROOT / "examples" / "free_tools_listicle.yaml"
        if not path.is_file():
            raise Refused("The example script isn't in this copy of the project.")
        from ..direction.writer import load_outline

        script = load_outline(path)
        video = videos.create(title=script.title, brief=script.title, style=self.boot()["styles"][0]["id"])
        script.template = video.template
        videos.put_script(video.id, script)
        return self.view(video.id)

    def patch(self, video_id: str, data: dict[str, Any]) -> dict[str, Any]:
        self._not_busy(video_id)

        def change(v: videos.Video) -> None:
            for name in ("title", "brief", "music_credit"):
                if name in data:
                    setattr(v, name, str(data[name]).strip()[:4000])
            if "channel" in data:
                config.channel(str(data["channel"]))
                v.channel = str(data["channel"])
            if "style" in data:
                for name, value in videos.style_fields(str(data["style"])).items():
                    setattr(v, name, value)
                v.shots_ok = False
            if "shots_ok" in data:
                v.shots_ok = bool(data["shots_ok"])
            if "settings" in data:
                merged = {**v.settings.model_dump(), **data["settings"]}
                if merged["grade"] not in GRADES or merged["look"] not in ("", *LOOKS) or merged["stage_quality"] not in FINAL:
                    raise Refused("That look or colour isn't available.")
                v.settings = videos.Settings.model_validate(merged)

        video = videos.update(video_id, change)
        if "style" in data and (script := self._script(video)) and script.template != video.template:
            script.template = video.template
            videos.put_script(video_id, script)
        return self.view(video_id)

    def delete(self, video_id: str) -> dict[str, Any]:
        self._not_busy(video_id)
        return {"moved_to": str(videos.bin_video(video_id))}

    # ── script ────────────────────────────────────────────────────────────────

    def put_script(self, video_id: str, data: dict[str, Any]) -> dict[str, Any]:
        self._not_busy(video_id)
        script = _valid(data.get("script"))
        order = data.get("order")
        if order is not None:
            order = [int(o) if isinstance(o, int) else None for o in order]
        videos.put_script(video_id, script, order=order)
        return self.view(video_id)

    def set_shot(self, video_id: str, shot: int, data: dict[str, Any]) -> dict[str, Any]:
        """Your choice of tool, camera move or join for one shot."""
        self._not_busy(video_id)
        video, change = videos.get(video_id), {k: str(v) for k, v in data.items()
                                                 if k in ("tool", "move", "transition", *stage.FIELDS)}
        script = self._script(video)
        if script is None or not 0 <= shot < len(script.beats):
            raise Refused("That shot isn't there any more.")
        beat = script.beats[shot]
        try:
            if self._drawn(video):
                from ..director.planner import motion_for

                director.choose(video, script, shot, change)
                tool = change.get("tool", "")
                if tool in ("three", "manim"):
                    beat.motion = motion_for(tool, beat, 1080, 1920, beat.est_duration())
            else:
                if "tool" in change:
                    plan.set_tool(beat, change["tool"])
                if "move" in change:
                    plan.set_move(beat, change["move"])
        except (ValueError, KeyError) as exc:
            raise Refused(str(exc)) from exc
        videos.put_script(video_id, script)
        return self.view(video_id)

    def paste_script(self, video_id: str, text: str) -> dict[str, Any]:
        self._not_busy(video_id)
        video = videos.get(video_id)
        try:
            script = videos.script_from_text(text, title=video.title)
        except ValidationError as exc:
            raise Refused(_which_part(exc)) from exc
        except ValueError as exc:
            raise Refused(str(exc)) from exc
        if video.mode == "pictures":
            script.template = video.template
        videos.put_script(video_id, script, order=[None] * len(script.beats))
        videos.adopt_pictures(video_id)
        return self.view(video_id)

    def blank_script(self, video_id: str) -> dict[str, Any]:
        self._not_busy(video_id)
        video = videos.get(video_id)
        videos.put_script(video_id, videos.starter_script(video.title, video.template.value), order=[None] * 5)
        return self.view(video_id)

    # ── files ─────────────────────────────────────────────────────────────────

    def upload_target(self, video_id: str, kind: str, name: str) -> Path:
        self._not_busy(video_id)
        video = videos.get(video_id)
        ext = Path(name).suffix.lower()
        if kind not in UPLOADS:
            raise Refused("Unknown kind of file.")
        if ext not in UPLOADS[kind]:
            raise Refused(f"That file type can't be used here. Use one of: "
                          f"{', '.join(sorted(e.lstrip('.') for e in UPLOADS[kind]))}.")
        folder = video.dir / ("broll/yours" if kind == "picture" else "uploads")
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{kind}-{videos.store.new_id()[:8]}{ext}"

    def uploaded(self, video_id: str, kind: str, path: Path, *, shot: int | None = None,
                 license: str = "", credit: str = "") -> dict[str, Any]:
        from ..editor import media
        from ..quality import check_music

        try:
            if path.suffix.lower() not in IMAGE_EXT:
                info = media.probe(path)
                if info.duration <= 0 or (kind != "music" and not info.width):
                    raise ValueError("no duration")
            if kind == "music":
                verdict = check_music(license or "", credit)[0]
                if verdict.status == "fail":
                    raise Refused("Say where the music is from. Only music you own, or free music with its "
                                  "credit line, can be used.")
        except Refused:
            path.unlink(missing_ok=True)
            raise
        except RuntimeError as exc:
            path.unlink(missing_ok=True)
            raise Refused(plain.explain(str(exc))["what"]) from exc
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            path.unlink(missing_ok=True)
            raise Refused("That file couldn't be read. Export it again as an MP4 (or MP3 for music) and "
                          "try once more.") from exc
        if kind == "picture":
            video = videos.get(video_id)
            script = self._script(video)
            if shot is None or script is None or not 0 <= shot < len(script.beats):
                path.unlink(missing_ok=True)
                raise Refused("Pick the shot this picture belongs to.")
            videos.set_picture(video, shot, path)
            return self.view(video_id)

        def change(v: videos.Video) -> None:
            old = v.upload(kind)
            v.uploads[kind] = path.name
            if kind == "music":
                v.music_license, v.music_credit = license, credit.strip()
            if old and old != path and not self.jobs.busy(video_id):     # a video being made may still read it
                try:
                    old.unlink()
                except OSError:
                    pass                          # still open in a player; it is just left behind

        videos.update(video_id, change)
        return self.view(video_id)

    def remove_upload(self, video_id: str, kind: str, shot: int | None = None) -> dict[str, Any]:
        self._not_busy(video_id)
        if kind == "picture" and shot is not None:
            videos.set_picture(videos.get(video_id), shot, None)
        else:
            videos.update(video_id, lambda v: v.uploads.pop(kind, None))
        return self.view(video_id)

    # ── running steps ─────────────────────────────────────────────────────────

    def estimate(self, video_id: str, step: str, options: dict[str, Any]) -> costs.Estimate:
        video = videos.get(video_id)
        script = self._script(video)
        if step == "write_quick":
            return costs.quick_script()
        if step == "write_crew":
            return costs.crew_script()
        if step in ("write_signin", "direct"):
            return costs.Estimate(plan=True, lines=["No bill. It counts toward your own plan's limits."])
        if step == "inspect":
            return costs.inspection(len(script.beats) if script else 5)
        if step == "pictures" and script and self._drawn(video):
            want = director.wanted(video, script, self.tool_status())
            return director.estimate(director.to_make(want, set(videos.pictures(video)), options.get("only")))
        if step == "pictures" and script:
            return costs.pictures(script, provider=options.get("provider", "local"),
                                  clips=bool(options.get("clips")), have=set(videos.pictures(video)),
                                  only=options.get("only"))
        return costs.Estimate(lines=["Runs on this PC."])

    def blocked(self, video_id: str, step: str, options: dict[str, Any]) -> dict[str, str] | None:
        """Why a step can't start yet, or None."""
        video = videos.get(video_id)
        script = self._script(video)

        def because(text: str, screen: str = "") -> dict[str, str]:
            return {"text": text, "screen": screen}

        if step in ("write_quick", "write_crew", "write_signin") and not video.brief:
            return because("Say what the video is about first.", "idea")
        if step == "write_signin" and not any(self.ready(f"crew:{n}") for n in ("sonnet", "chatgpt", "gemini")):
            return because("None of your accounts is connected yet.", "services")
        if step == "direct" and (script is None or not self._drawn(video) or not self.ready("crew:opus")):
            return because("Claude, the lead director, isn't connected yet.", "services")
        if step in ("write_quick", "write_crew") and not self.ready("claude"):
            return because("Claude isn't signed in, so it can't write this for you.", "services")
        if step in ("pictures", "render"):
            if script is None or not script.beats:
                return because("Write a script first.", "script")
            if any(not b.vo.strip() for b in script.beats):
                return because("Some shots have no words yet.", "script")
            if not self.ready("ffmpeg"):
                return because("ffmpeg isn't installed, and it does all the video work.", "services")
        if step == "render" and self._drawn(video):
            left = self._waiting(video, script, videos.pictures(video))
            if left:
                return because(f"Shot {left[0] + 1} still needs its picture.", "pictures")
        if step == "pictures" and not self._drawn(video):
            provider = options.get("provider", "local")
            if provider not in ("local", "gemini", "openai", *ON_YOUR_PLAN):
                return because("Pick who makes the pictures.")
            service = f"signin:{provider.removesuffix('_signin')}" if provider in ON_YOUR_PLAN else provider
            if provider != "local" and not self.ready(service):
                return because("That service isn't signed in.", "services")
        if step == "stage":
            if script is None or not self._drawn(video):
                return because("Write a script first.", "script")
            if self.tool_status().get("blender", "off") is not None:
                return because("Blender isn't installed, and it draws the 3D sets.", "services")
        if step == "inspect":
            if not self.ready("claude"):
                return because("Claude isn't signed in, so the crew can't watch it.", "services")
            if not any(t.n == options.get("take") for t in video.takes):
                return because("Make the video first.", "preview")
        if step == "reference" and not video.upload("reference"):
            return because("Add the reel first.")
        return None

    def quote(self, video_id: str, step: str, options: dict[str, Any]) -> dict[str, Any]:
        if step not in jobs.STEP_NAMES:
            raise Refused("Unknown step.")
        return {**self.estimate(video_id, step, options).public(), "blocked": self.blocked(video_id, step, options)}

    def run(self, video_id: str, step: str, options: dict[str, Any], *, accept_usd: float | None = None) -> dict:
        quote = self.quote(video_id, step, options)
        if quote["blocked"]:
            raise Refused(quote["blocked"]["text"], code=409, blocked=quote["blocked"])
        if quote["paid"] and (accept_usd is None or abs(accept_usd - quote["high_usd"]) > 1e-9):
            raise Refused(f"This costs money ({quote['text']}). Say yes to that price first.",
                          code=402, quote=quote)
        try:
            return self.jobs.start(videos.get(video_id), step, options, quote)
        except RuntimeError as exc:
            raise Refused(str(exc), code=409) from exc

    def _not_busy(self, video_id: str) -> None:
        videos.get(video_id)
        if self.jobs.busy(video_id):
            raise Refused("Something is running for this video. Wait for it to finish, or stop it.", code=409)

    # ── this computer ─────────────────────────────────────────────────────────

    def open_on_pc(self, what: str, video_id: str = "", take: int | None = None) -> dict[str, Any]:
        """Open the keys file or a video's folder in the computer's own program."""
        if what == "keys":
            path = config.ROOT / ".env"
            if not path.exists():
                example = config.ROOT / ".env.example"
                path.write_text(example.read_text(encoding="utf-8") if example.is_file() else "", encoding="utf-8")
        elif what == "folder":
            video = videos.get(video_id)
            path = video.take_dir(take) if take else video.dir
        else:
            raise Refused("Nothing to open.")
        try:
            if sys.platform == "win32":
                if what == "keys":
                    subprocess.Popen(["notepad.exe", str(path)])
                else:
                    os.startfile(path)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            raise Refused(f"Couldn't open it from here. It's at {path}", path=str(path)) from exc
        return {"opened": str(path)}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _valid(data: Any) -> DirectedScript:
    try:
        return DirectedScript.model_validate(data)
    except ValidationError as exc:
        raise Refused(_which_part(exc)) from exc


def _which_part(exc: ValidationError) -> str:
    err = exc.errors()[0]
    where = [f"shot {p + 1}" if isinstance(p, int) else str(p).replace("_", " ") for p in err["loc"] if p != "beats"]
    return f"The script can't be used yet: {', '.join(where) or 'its shape'} ({err['msg'].lower()})."
