"""One step, in its own process: `python -m ugc.app.worker <job.spec>`.

Every step calls the function its `ugc` command calls. This file only gathers the inputs from
the video's folder, says what is happening, counts what it costs and puts the results back.
"""
from __future__ import annotations

import functools
import json
import shutil
import sys
import time
import traceback
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .. import config
from ..direction.models import ReelBreakdown
from ..editor.fonts import HINDI_FONT
from ..safety import load_policy
from . import costs, videos
from .plain import explain


def say(**event: Any) -> None:
    print("@@" + json.dumps(event, ensure_ascii=False), flush=True)


def doing(text: str) -> None:
    say(doing=text)


# ── counting what the models cost ─────────────────────────────────────────────

class Meter:
    """Wraps the Claude client and adds up tokens, so every step can say what it spent."""

    def __init__(self, client: Any):
        self._client, self.usd = client, 0.0
        self.messages = _Counted(client.messages, self)
        self.beta = _Beta(client, self)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)

    def add(self, model: str, usage: Any) -> None:
        price = costs.prices().get(model)
        if usage is None or price is None:
            return
        self.usd += (int(getattr(usage, "input_tokens", 0) or 0) * price[0]
                     + int(getattr(usage, "output_tokens", 0) or 0) * price[1]) / 1_000_000
        say(spent_usd=round(self.usd, 4))


class _Counted:
    def __init__(self, messages: Any, meter: Meter):
        self._messages, self._meter = messages, meter

    def create(self, **kw: Any) -> Any:
        resp = self._messages.create(**kw)
        self._meter.add(getattr(resp, "model", "") or kw.get("model", ""), getattr(resp, "usage", None))
        return resp


class _Beta:
    def __init__(self, client: Any, meter: Meter):
        self.messages = _Counted(client.beta.messages, meter)


def meter_claude() -> None:
    from .. import auth

    connect = auth.anthropic_client
    auth.anthropic_client = lambda: Meter(connect())


ROLES = {
    "hook_flow_planner": "Finding three opening lines", "director_brief": "The director picks one and plans the video",
    "script_writer": "Writing the script", "blind_reviewer": "Fresh eyes read the script",
    "director_decision": "The director decides if it's ready", "visuals_inspector": "Checking the pictures and text",
    "frame_inspector": "Checking each shot", "director_verdict": "The director gives the verdict",
}


def crew():
    from ..studio import LLM, Crew

    class Told(LLM):
        def ask(self, *, role: str, **kw: Any) -> str:
            doing(ROLES.get(role, role.replace("_", " ").capitalize()))
            return super().ask(role=role, **kw)

    return Crew(Told())


# ── steps ─────────────────────────────────────────────────────────────────────

def _channel(video: videos.Video) -> tuple[dict, dict, dict]:
    ch = config.channel(video.channel)
    return ch, config.persona(ch["persona"]), load_policy(ch["policy_profile"])


def _style_ref(video: videos.Video) -> ReelBreakdown | None:
    path = video.dir / "reference" / "breakdown.json"
    return ReelBreakdown.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else None


def write_quick(video: videos.Video, _options: dict) -> dict:
    from ..direction.writer import direct_script

    ch, persona, policy = _channel(video)
    doing("Writing the script")
    script, review = direct_script(channel_cfg=ch, persona_cfg=persona, policy=policy, brief=video.brief,
                                   template=video.template, style_ref=_style_ref(video))
    videos.put_script(video.id, script, order=[None] * len(script.beats))
    return {"score": review.score}


def write_crew(video: videos.Video, _options: dict) -> dict:
    from ..direction.writer import load_outline
    from ..studio import produce

    out = video.dir / "crew"
    report = produce(channel=video.channel, brief=video.brief, footage=None, out_dir=out,
                     style_ref=_style_ref(video), template=video.template.value, crew=crew())
    script = load_outline(out / "directed_script.json")
    videos.put_script(video.id, script, order=[None] * len(script.beats))
    return {"approved": report["script_approved"], "rounds": len(report["rounds"]), "hook": report["hook"],
            "director": report["rounds"][-1]["director"]["reason"] if report["rounds"] else ""}


def _signed_in_crew():
    from ..director import crew as director_crew

    class Told(director_crew.Crew):
        def ask(self, w: Any, prompt: str) -> Any:
            who = {"chatgpt": "ChatGPT"}.get(w.name, w.name.capitalize())
            doing(f"{who} is checking the work" if prompt.startswith("You lead a video crew") else f"{who} is working")
            return super().ask(w, prompt)

    return Told()


def write_signin(video: videos.Video, _options: dict) -> dict:
    """The script job of the signed-in crew, with the same instructions the paid writer gets."""
    from ..direction import prompts
    from ..direction.models import DirectedScript
    from ..director.crew import json_check
    from ..safety import check_generation_prompt
    from ..utils import parse_json

    ch, persona, policy = _channel(video)
    ref = _style_ref(video)
    ask = prompts.build_user_prompt(
        channel_name=ch.get("display_name", "channel"), niche=ch.get("niche", ""), tone=ch.get("tone", ""),
        persona_desc="nobody; this video is drawn, not filmed" if video.mode == "pictures" else
        persona.get("description", ""), max_duration_sec=int(ch.get("max_duration_sec", 60)),
        max_hashtags=int(policy.get("max_hashtags", 30)), template=video.template.value, brief=video.brief,
        style_notes=ref.style_notes() if ref else "", needs_youtube_metadata=bool(ch.get("needs_youtube_metadata")))
    check_generation_prompt(f"{video.brief} {ask}", policy)
    res = _signed_in_crew().dispatch("script", f"{prompts.SYSTEM}\n\n{ask}", check=json_check(DirectedScript))
    print("\n".join(res.log))
    if not res.ok:
        raise RuntimeError("Crew: nobody could write it. " + "; ".join(res.log[-4:]))
    script = DirectedScript.model_validate({"template": video.template.value, **parse_json(res.text)})
    check_generation_prompt(script.all_text(), policy)
    videos.put_script(video.id, script, order=[None] * len(script.beats))
    return {"writer": res.worker}


def direct(video: videos.Video, _options: dict) -> dict:
    """The lead rewrites the shot plan. Your earlier choices are cleared, because it starts over."""
    from ..director.lead import direct as lead_direct

    script = _script(video)
    use_font_for(script.all_text())
    shot_plan, log = lead_direct(script, _signed_in_crew())
    print("\n".join(log))
    if [s.beat for s in shot_plan.shots] != list(range(len(script.beats))):
        raise RuntimeError("Crew: the lead's plan doesn't match the script shot for shot, so it wasn't used.")
    videos.write_json(video.dir / "lead_plan.json", {"script": videos.script_hash(script),
                                                     "plan": shot_plan.model_dump(mode="json")})
    videos.write_json(video.dir / "choices.json", {})
    return {"notes": shot_plan.notes}


def _script(video: videos.Video) -> Any:
    script = videos.load_script(video)
    if script is None:
        raise RuntimeError("There's no script yet.")
    return script


@contextmanager
def nothing_else_billed(*agreed: str):
    """The director may swap a service that fails for another one, and that could be one with a
    bill. Only what you said yes to may run here, so every other service looks unavailable."""
    from ..director import tools
    from . import director

    check = tools.tool_status

    def status() -> dict[str, str | None]:
        return {t: why or (None if t in agreed or not director.is_made_first(t) else "not agreed to")
                for t, why in check().items()}

    tools.tool_status = status
    try:
        yield status()
    finally:
        tools.tool_status = check


def _drawn_pictures(video: videos.Video, options: dict) -> dict:
    """The pictures a service makes for a video without filming, one per shot that asks for one."""
    from ..director.render import make_source
    from ..director.tools import tool_status
    from ..safety import check_generation_prompt
    from . import director

    script, status = _script(video), tool_status()
    policy = _channel(video)[2]
    config.providers().setdefault("visuals", {})["look"] = video.settings.look      # this process only
    use_font_for(script.all_text())
    make = director.to_make(director.wanted(video, script, status), set(videos.pictures(video)), options.get("only"))
    drawn = director.build(video, script, status, files=False)
    dest = video.dir / "broll" / time.strftime("%Y%m%d-%H%M%S")
    dest.mkdir(parents=True, exist_ok=True)
    made, problems, usd = [], [], 0.0
    for shot in drawn.shots:
        if shot.index not in make:
            continue
        doing(f"Making the picture for shot {shot.index + 1}")
        layer = shot.base
        if layer.tool != make[shot.index]:
            problems.append(f"Shot {shot.index + 1}: {director.named(make[shot.index], director.TOOLS)} isn't ready "
                            "on this PC.")
            continue
        check_generation_prompt(f"{layer.prompt} {layer.text}", policy)
        try:
            noted = len(drawn.notes)
            with nothing_else_billed(layer.tool):
                path, _still = make_source(layer, shot, drawn, dest, f"shot_{shot.index + 1:02d}", shot.length + 1)
            if len(drawn.notes) > noted:                 # it failed there and came back as a word card
                raise RuntimeError(" ".join(drawn.notes[noted:]))
        except Exception as exc:  # noqa: BLE001  the other shots can still be made
            traceback.print_exc()
            said = explain(f"{type(exc).__name__}: {exc}")
            problems.append(f"Shot {shot.index + 1}: {said['what'] if said['known'] else 'the picture could not be made.'}")
            continue
        videos.set_picture(video, shot.index, path)
        made.append([shot.index + 1, layer.tool])
        usd += director.estimate({shot.index: layer.tool}).high_usd
        if usd:
            say(spent_usd=round(usd, 4))
    if problems and not made:
        raise RuntimeError("Pictures: " + " ".join(problems))
    return {"made": made, "problems": problems}


def _looped(path: Path, seconds: float, out: Path) -> Path:
    """Your own clip can be shorter than its shot; repeat it so the video doesn't end early."""
    from ..editor import media

    if path.suffix.lower() in videos.IMAGE_EXT or media.probe(path).duration >= seconds:
        return path
    media.run_ffmpeg(["-stream_loop", "-1", "-i", str(path), "-t", f"{seconds:.2f}", "-an", "-c:v", "libx264",
                      "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)])
    return out


def _render_drawn(video: videos.Video) -> dict:
    """A video without filming: the director's renderer, then the words on top and the checks."""
    from ..direction.writer import save_script
    from ..director.checks import check_plan
    from ..director.render import render_plan
    from ..director.tools import tool_status
    from ..editor import find_font, font_family, media
    from ..editor.captions import estimate_words, write_ass
    from ..editor.timeline import BeatSpan
    from ..quality import (
        check_delivery,
        check_opening,
        check_render,
        check_script,
        check_timeline,
        report,
    )
    from ..stage3d import render as stage_render
    from ..studio.inspect import check_audio, check_frames
    from . import director
    from . import stage as stage_app

    script, status, s = _script(video), tool_status(), video.settings
    left = director.waiting(director.wanted(video, script, status), set(videos.pictures(video)))
    if left:
        raise RuntimeError(f"Pictures: shot {left[0] + 1} still needs its picture.")
    n = max([t.n for t in video.takes], default=0) + 1
    out = video.take_dir(n)
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    use_font_for(script.all_text())
    music = video.upload("music")
    doing("Finding the beat of the music" if music else "Planning the shots")
    with nothing_else_billed() as status:                # making the video is free, whatever the plan asks
        drawn = director.build(video, script, status, music=str(music) if music else None)
    _stage_quality(video)
    stage_render.tell = _further
    stage_app.keep_lengths(video, videos.script_hash(script), drawn)
    for shot in drawn.shots:
        if shot.base.source:
            shot.base.source = str(_looped(Path(shot.base.source), shot.length + 1.5, work / f"own_{shot.index}.mp4"))
    bare = work / "bare.mp4"
    for shot in drawn.shots:
        shot.layers = [x for i, x in enumerate(shot.layers) if i == 0 or not director.is_made_first(x.tool)]
        if not s.technique_cards:                # the renderer's own switch would drop the titles too
            shot.technique = ""
    with nothing_else_billed(), watching("ugc.director.render", render_shot="Drawing a shot", join="Joining the shots"):
        render_plan(drawn, bare, work=work / "shots", status=status)
        stage_app.show_made(video, videos.script_hash(script), drawn)
    final = out / "final.mp4"
    if s.captions:
        doing("Putting the words on screen")
        words = [w for shot in drawn.shots for w in
                 estimate_words(script.beats[shot.beat if shot.beat is not None else shot.index].vo, shot.start, shot.end)]
        font = find_font(font_for(script.all_text()))
        shutil.copy(font, work / "font.ttf")
        write_ass(words, work / "words.ass", y=1450, font=font_family(font),
                  size=108 if font_for(script.all_text()) else 74)
        media.run_ffmpeg(["-i", bare.name, "-vf", "ass=words.ass:fontsdir=.", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
                          str(final.resolve())], cwd=work)
    else:
        shutil.move(bare, final)
    silent = not media.probe(final).has_audio
    if not silent:
        media.match_loudness(final, -14.0)
    doing("Checking the quality rules")
    quality = report(check_script(script), check_timeline([x.start for x in drawn.shots], drawn.duration,
                                                          caption_words=3 if s.captions else None, fps=drawn.fps),
                     check_plan(drawn), check_render(check_frames(final), check_audio(final)), check_opening(final),
                     check_delivery(final))
    _post_files(video, script, out)
    spans = [asdict(BeatSpan(index=x.beat if x.beat is not None else x.index, start=x.start, end=x.end)) for x in
             drawn.shots]
    videos.write_json(out / "result.json", {
        "duration": drawn.duration, "captions": "estimated" if s.captions else "none", "stand_in": False,
        "silent": silent, "notes": director.plain_notes(drawn), "spans": spans, "score": quality.score,
        "quality": [r.model_dump() for r in quality.results]})
    drawn.save(out / "shot_plan.json")
    save_script(videos.media_script(video, script), out / "script.json")
    shutil.rmtree(work, ignore_errors=True)
    _add_take(video, script, n, stand_in=False, duration=drawn.duration, score=quality.score, music=music)
    return {"take": n, "score": quality.score}


def stage(video: videos.Video, options: dict) -> dict:
    """A quick look, a small preview or the real render of the 3D shots."""
    from ..director.tools import tool_status
    from . import director
    from . import stage as stage_app

    script = _script(video)
    use_font_for(script.all_text())
    _stage_quality(video)
    drawn = director.build(video, script, tool_status(), music=str(m) if (m := video.upload("music")) else None)
    now = videos.script_hash(script)
    stage_app.keep_lengths(video, now, drawn)
    return stage_app.run(video, drawn, now, options, _further)


def _stage_quality(video: videos.Video) -> None:
    if video.settings.stage_quality != "auto":            # else what config/providers.yaml says, as on the page
        config.providers().setdefault("stage3d", {})["quality"] = video.settings.stage_quality      # this process only


def _further(text: str) -> None:
    say(doing=text, more=True)


def _post_files(video: videos.Video, script: Any, out: Path) -> None:
    """The caption files, with the credit line the music asks for."""
    from ..editor.package import write_post_package

    credit = video.music_credit if video.upload("music") else ""
    if script.caption or script.hashtags or credit:
        write_post_package(script, out, credit=credit)


def _add_take(video: videos.Video, script: Any, n: int, *, stand_in: bool, duration: float, score: int | None,
              music: Path | None) -> None:
    videos.update(video.id, lambda v: v.takes.append(videos.Take(
        n=n, stand_in=stand_in, duration=duration, score=score, script_hash=videos.script_hash(script),
        settings={**video.settings.model_dump(), "music": music.name if music else ""})))


def pictures(video: videos.Video, options: dict) -> dict:
    from . import director

    if video.mode == "pictures" and director.available():
        return _drawn_pictures(video, options)
    from ..visuals.broll import fill_broll

    videos.adopt_pictures(video.id)
    script, have = _script(video), videos.pictures(video)
    only = options.get("only")
    config.providers().setdefault("visuals", {})["look"] = video.settings.look      # this process only
    policy = _channel(video)[2]
    use_font_for(script.all_text())
    dest = video.dir / "broll" / time.strftime("%Y%m%d-%H%M%S")
    doing("Making the pictures")
    made, problems, usd = [], [], 0.0
    with watching("ugc.visuals.broll", generate_image="Making a picture"), \
            watching("ugc.motion", render_motion="Drawing an animation"), \
            watching("ugc.visuals.clips", omni_clip="Making a moving clip"):
        for i in range(len(script.beats)):
            if i in have if only is None else i not in only:
                continue
            asked = script.model_copy(deep=True)
            for j, beat in enumerate(asked.beats):
                if j != i:
                    beat.visual = "face"                 # fill_broll leaves these shots alone
            # One shot at a time: what is made and paid for is kept even if a later shot fails.
            try:
                res = fill_broll(asked, dest, policy=policy, provider=options["provider"],
                                 clips=bool(options.get("clips")))
                new, notes = res.made, [n for n in res.skipped if "failed" in n]
            except Exception as exc:  # noqa: BLE001  the other shots can still be made
                traceback.print_exc()
                said = explain(f"{type(exc).__name__}: {exc}")
                notes = [f"Shot {i + 1}: {said['what']} {said['todo']}"]
                still = dest / f"broll_{i + 1:02d}.png"      # its picture came, and turning it into a clip failed
                new = [(i + 1, str(still), options["provider"])] if still.is_file() else []
            problems += notes
            for shot, path, used in new:
                videos.set_picture(video, shot - 1, Path(path))
                made.append([shot, used])
            usd += _picture_spend(new)
            if usd:
                say(spent_usd=round(usd, 4))
    if problems and not made:
        raise RuntimeError("Pictures: " + " ".join(problems))
    return {"made": made, "problems": problems}


def _picture_spend(made: list[tuple[int, str, str]]) -> float:
    usd = 0.0
    for _shot, _path, used in made:
        if used == "gemini":
            usd += costs.GEMINI_IMAGE_USD
        elif used == "gemini_omni":
            usd += costs.GEMINI_IMAGE_USD + costs.CLIP_SECONDS * costs.CLIP_USD_PER_SEC
    return round(usd, 4)


def render(video: videos.Video, options: dict) -> dict:
    from . import director

    if video.mode == "pictures" and director.available():
        return _render_drawn(video)
    from ..direction.writer import save_script
    from ..editor import Style, edit
    from ..editor.sfx import DEFAULT_FOR

    script = _script(video)
    own = video.upload("footage")
    stand_in = bool(options.get("stand_in")) or own is None
    n = max([t.n for t in video.takes], default=0) + 1
    out = video.take_dir(n)
    out.mkdir(parents=True, exist_ok=True)
    doing("Looking at your clip" if not stand_in else "Setting up a stand-in for you")
    footage = make_stand_in(out / "stand_in.mp4", script.est_duration()) if stand_in else own
    ready = videos.media_script(video, script)
    if video.settings.sound_design:
        for beat in ready.beats:                   # the editor leaves setup shots silent; the choice
            if not beat.sfx and beat.kind not in DEFAULT_FOR:          # here says every new shot
                beat.sfx = "whoosh"
    save_script(ready, video.media_path)
    s = video.settings
    music = video.upload("music")
    style = Style(template=script.template, grade=s.grade, music=str(music) if music else None,
                  music_volume=s.music_volume, font=font_for(script.all_text()),
                  sound_design=s.sound_design, progress_bar=s.progress_bar)
    hindi = font_for(script.all_text()) is not None
    with watching("ugc.editor", cut_silences="Cutting out the pauses", transcribe_words="Listening to the words",
                  plan_beats="Placing the shots", write_ass="Timing the captions",
                  render_edit="Putting the video together", export_openfilm="Saving an editable copy",
                  _quality="Checking the quality rules"), bigger_captions(hindi):
        res = edit(footage, ready, out, style=style, cut_silence=s.cut_silence and not stand_in,
                   transcribe=None if not stand_in else False)
    _post_files(video, ready, out)
    if stand_in:
        Path(footage).unlink(missing_ok=True)
    quality = res.quality
    result = {"duration": res.duration, "captions": res.captions_source, "stand_in": stand_in,
              "notes": res.notes, "spans": [asdict(x) for x in res.spans],
              "score": quality.score if quality else None,
              "quality": [r.model_dump() for r in quality.results] if quality else []}
    videos.write_json(out / "result.json", result)
    save_script(ready, out / "script.json")

    _add_take(video, script, n, stand_in=stand_in, duration=res.duration, score=result["score"], music=music)
    return {"take": n, "score": result["score"]}


def inspect(video: videos.Video, options: dict) -> dict:
    from ..direction.writer import load_outline
    from ..editor.timeline import BeatSpan

    n = int(options["take"])
    out = video.take_dir(n)
    result = videos.read_json(out / "result.json")
    spans = [BeatSpan(**{k: v for k, v in s.items() if k != "words"}) for s in result["spans"]]
    ins = crew().inspect(video=out / "final.mp4", script=load_outline(out / "script.json"), spans=spans,
                         work=out / "inspect")
    verdict = {"ship": ins.verdict.ship, "summary": ins.verdict.summary, "fixes": ins.verdict.fixes,
               "issues": [i.model_dump() for i in ins.visuals.issues],
               "shots": [f.model_dump() for f in ins.frame_reports]}
    videos.write_json(out / "verdict.json", verdict)
    return {"take": n, "ship": ins.verdict.ship}


def reference(video: videos.Video, _options: dict) -> dict:
    from ..direction.breakdown import analyze_reel

    reel = video.upload("reference")
    if reel is None:
        raise RuntimeError("Add a reference reel first.")
    doing("Measuring its shots and pace")
    bd = analyze_reel(reel, out_dir=video.dir / "reference")
    path = video.dir / "reference" / "breakdown.json"
    if not path.is_file():
        path.write_text(bd.model_dump_json(indent=2), encoding="utf-8")
    return {"notes": bd.style_notes()}


STEPS = {"write_quick": write_quick, "write_crew": write_crew, "write_signin": write_signin, "direct": direct, "pictures": pictures, "stage": stage, "render": render,
         "inspect": inspect, "reference": reference}


# ── helpers ───────────────────────────────────────────────────────────────────

class watching:
    """Say what is happening each time one of a module's functions is called. A name the module
    no longer has is skipped, so a refactor there can only cost us a progress line."""

    def __init__(self, module: str, **names: str):
        import importlib

        self.module, self.names, self.saved = importlib.import_module(module), names, {}

    def __enter__(self) -> None:
        for name, text in self.names.items():
            fn = getattr(self.module, name, None)
            if callable(fn):
                self.saved[name] = fn
                setattr(self.module, name, self._told(fn, text))

    def __exit__(self, *_exc: object) -> None:
        for name, fn in self.saved.items():
            setattr(self.module, name, fn)

    @staticmethod
    def _told(fn: Any, text: str) -> Any:
        @functools.wraps(fn)
        def inner(*a: Any, **kw: Any) -> Any:
            doing(text)
            return fn(*a, **kw)

        return inner


@contextmanager
def bigger_captions(on: bool):
    """Hindi fonts leave room above and below for vowel signs, so the same size draws smaller."""
    from .. import editor

    write = editor.write_ass
    if on:
        editor.write_ass = functools.partial(write, size=108)
    try:
        yield
    finally:
        editor.write_ass = write


def font_for(text: str) -> str | None:
    """Hindi and Marathi need a font that has the letters; Windows' default bold ones don't."""
    return str(HINDI_FONT) if any("\u0900" <= ch <= "\u097f" for ch in text) else None


def use_font_for(text: str) -> None:
    """Word cards ask the renderer for "the" bold font. When the script is in Hindi, that answer
    has to be a font with Hindi letters, or every card shows empty boxes. This process only."""
    font = font_for(text)
    if font:
        from ..editor import render  # noqa: F401  these ask for a font
        from ..visuals import images  # noqa: F401

        for name, module in list(sys.modules.items()):
            find = getattr(module, "find_font", None) if name.startswith("ugc.") else None
            if find:
                module.find_font = functools.partial(_find_font, find, font)


def _find_font(find: Any, font: str, preferred: str | None = None) -> Path:
    return find(preferred or font)


def make_stand_in(out: Path, seconds: float) -> Path:
    """A plain moving backdrop in place of your clip, so a draft can be watched before filming."""
    from ..editor import media

    art = Path(__file__).with_name("static") / "stand-in.png"
    frames = int(max(3.0, seconds) * 30)
    media.run_ffmpeg(["-loop", "1", "-framerate", "30", "-i", str(art), "-vf",
                      "scale=1188:2112,crop=1080:1920:x='54+40*sin(t*0.9)':y='96+60*sin(t*0.6)',format=yuv420p",
                      "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(out)])
    return out


def main(spec_path: str) -> int:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    try:
        meter_claude()
        result = STEPS[spec["step"]](videos.get(spec["video"]), spec["options"])
        say(result=result)
        return 0
    except Exception as exc:  # noqa: BLE001  every failure is explained to the user
        traceback.print_exc()
        say(error=f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
