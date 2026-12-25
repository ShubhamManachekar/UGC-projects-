"""3D sets and the mascot. A stand-in plays Blender, so these run anywhere; one test at the end uses
the real one when it is installed."""
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from ugc import config
from ugc.app import services, videos
from ugc.app import stage as stage_app
from ugc.app.api import App, Refused
from ugc.director import plan_shots, stage_pick
from ugc.director.plan import Layer
from ugc.director.planner import enforce
from ugc.director.tools import TOOLS
from ugc.stage3d import blender, catalog, cutout, render
from ugc.stage3d.models import STAGE_MOVES, StageScene

FFMPEG = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
POSIX = pytest.mark.skipif(os.name == "nt", reason="the stand-in is a script")
STORY = ("[आख़िरी लोकल] रात की आख़िरी लोकल में जुगनू बिल्कुल अकेला था।\n\nउसने चारों तरफ़ देखा।\n\n"
         "वह भागकर होटल के गलियारे में पहुँचा।\n\nकमेंट करके बताओ।")

FAKE = '''\
#!{python}
import json, os, sys
if "--version" in sys.argv:
    print("Blender {version}"); sys.exit()
from PIL import Image
job = json.load(open(sys.argv[-1], encoding="utf-8"))
say = lambda **e: print("@@" + json.dumps(e), flush=True)
open({log!r}, "a").write(json.dumps([job["do"], job.get("frames")]) + "\\n")
say(building=True)
say(device={device!r})
if job["do"] == "frames":
    for n, f in enumerate(job["frames"]):
        path = os.path.join(job["out"], "%05d.png" % f)
        if os.path.exists(path): continue
        if n == {stop_after}: print("out of luck"); sys.exit(3)
        Image.new("RGB", (job["width"], job["height"]), (40, 90 + f % 100, 90)).save(path)
        say(frame=f, seconds=0.5)
if job["do"] == "cutouts":
    for e in job["emotions"]:
        for k in job["kinds"]:
            for folder, size, colour in (("frames", (720, 900), (60, 160, 150, 255)), ("normals", (360, 450), (128, 128, 255))):
                path = os.path.join(job["out"], folder, e, k + ".png")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                Image.new("RGBA" if len(colour) == 4 else "RGB", size, colour).save(path)
            say(frame=e + "/" + k, seconds=0.1)
say(done=True)
'''


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("UGC_WORKSPACE", str(tmp_path / "content"))
    monkeypatch.setattr(render, "tell", lambda _text: None)
    monkeypatch.setitem(config.providers(), "stage3d", {"mascot": "jugnu"})


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """Puts a stand-in for Blender in place. Returns the jobs it was given."""
    log = tmp_path / "jobs.txt"

    def install(version="5.3.1", device="", stop_after=-1):
        exe = tmp_path / "blender"
        exe.write_text(FAKE.format(python=sys.executable, version=version, log=str(log), device=device, stop_after=stop_after))
        exe.chmod(0o755)
        monkeypatch.setenv("UGC_BLENDER", str(exe))
        blender._version.cache_clear()
        return lambda: [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    return install


def ready(*names):
    return {t: None if t in names else "off" for t in TOOLS}


def script(text=STORY):
    return videos.script_from_text(text, title="test")


# ── what there is to pick ─────────────────────────────────────────────────────

def test_every_set_describes_itself():
    sets = catalog.sets()
    assert {"study", "corridor", "hotel_room", "train", "plain_stage"} <= set(sets)
    for name, info in sets.items():
        assert info["name"] and info["about"] and info["words"], name
        assert info["light"] in catalog.LIGHTS and set(info["without"]) <= set(catalog.LIGHTS), name
        assert info["light"] not in info["without"], name
        assert {"near", "far", "side", "swing", "high", "lens"} <= set(info["room"]), name


def test_the_names_match_what_blender_knows():
    """The lists on this side and the tables that Blender reads are in different files."""
    assert len(catalog.emotions()) == 62
    assert {v["group"] for v in catalog.emotions().values()} <= set(catalog.GROUPS)
    assert set(catalog._EMOTION_NAMES) <= set(catalog.emotions())
    lights = (catalog.SCENE / "rig" / "lights.py").read_text(encoding="utf-8")
    assert all(f'"{look}":' in lights.replace(" ", "") for look in catalog.LIGHTS)
    moves = (catalog.SCENE / "camera.py").read_text(encoding="utf-8")
    assert set(catalog.MOVES) == set(STAGE_MOVES)
    assert all(f'"{m}"' in moves for m in STAGE_MOVES)
    mascot = (catalog.SCENE / "rig" / "mascot.py").read_text(encoding="utf-8")
    assert all(f'"{c["style"]}": dict(' in mascot for c in catalog.CHARACTERS.values())
    for table in (catalog._FEELS, [(e, "") for pair in stage_pick._QUIET for e in pair], [(e, "") for e in catalog._THEN.values()]):
        assert {e for e, _ in table} <= set(catalog.emotions())


def test_no_words_or_outside_files_in_a_scene():
    """Hindi text belongs to the edit, and nothing is loaded that would need a licence."""
    for path in (catalog.SCENE / "sets").glob("*.py"):
        code = path.read_text(encoding="utf-8")
        assert "images.load" not in code and '"FONT"' not in code, path.name


@pytest.mark.parametrize(("words", "place"), [
    ("रात की आख़िरी लोकल", "train"), ("खाली प्लेटफ़ॉर्म", "train"), ("होटल के गलियारे में", "corridor"),
    ("कमरे में कोई था", "hotel_room"), ("The old library", "study"), ("three free tools", ""), ("a mushroom", "")])
def test_words_point_to_a_set(words, place):
    assert catalog.set_from_words(words) == place


def test_words_point_to_a_feeling_and_a_light():
    assert catalog.feeling("अचानक सब रुक गया") == "shocked"
    assert catalog.feeling("I heard a ghost") == "scared"
    assert catalog.light_for("curious", "train", "बिजली चमकी") == "lightning"
    assert catalog.light_for("scared", "train") == "flicker"


def test_a_scene_only_takes_names_that_exist():
    with pytest.raises(ValidationError, match="no set called"):
        StageScene(set="moonbase")
    with pytest.raises(ValidationError, match="no emotion called"):
        StageScene(emotion="hangry")
    assert StageScene(character="").character == ""


# ── finding Blender ───────────────────────────────────────────────────────────

def test_the_newest_blender_on_windows_is_used(tmp_path, monkeypatch):
    for v in ("4.5", "5.3", "5.10"):
        exe = tmp_path / "Blender Foundation" / f"Blender {v}" / "blender.exe"
        exe.parent.mkdir(parents=True)
        exe.write_text("")
    monkeypatch.delenv("UGC_BLENDER", raising=False)
    monkeypatch.setattr(blender.sys, "platform", "win32")
    monkeypatch.setattr(blender.shutil, "which", lambda _name: None)
    for k in ("ProgramFiles", "ProgramW6432"):
        monkeypatch.setenv(k, str(tmp_path))
    monkeypatch.setattr(blender, "_version", lambda exe, _t: tuple(int(n) for n in Path(exe).parent.name.split()[1].split(".")))
    how, what = blender.find()
    assert "Blender 5.10" in how[0] and what == "Blender 5.10"


@POSIX
def test_without_blender_it_says_how_to_get_it(fake, monkeypatch):
    fake(version="3.6.2")                                     # too old counts as not there
    assert "winget install -e --id BlenderFoundation.Blender" in blender.INSTALL["win32"]
    assert blender.install_command() in blender.available()
    monkeypatch.setenv("UGC_BLENDER", "/nowhere/blender")
    assert "isn't at /nowhere" in blender.available()


# ── rendering ─────────────────────────────────────────────────────────────────

@FFMPEG
@POSIX
def test_a_stopped_render_carries_on_and_is_never_made_twice(fake, tmp_path):
    jobs = fake(stop_after=4)
    scene = StageScene(set="train")
    shot = render.shot_for(scene, 0.4, "preview", width=270, height=480)
    assert shot.frames == [0, 1, 2, 3]
    shot = render.shot_for(scene, 0.8, "preview", width=270, height=480)
    with pytest.raises(blender.BlenderError, match="out of luck.*kept"):
        render.make(shot)
    assert (shot.done, len(shot.frames), shot.result.exists()) == (4, 8, False)
    fake()
    clip = render.render_clip(scene, 0.8, tmp_path / "out.mp4", quality="preview", width=270, height=480)
    assert clip.stat().st_size > 0 and shot.done == 8 and render.seconds_left(shot) == 0
    before = len(jobs())
    render.make(shot)
    assert len(jobs()) == before
    assert not (shot.folder / "frames").exists()              # only the clip is kept


def _frames(clip):
    return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0",
                               str(clip)], capture_output=True, text=True, check=True).stdout)


@FFMPEG
@POSIX
@pytest.mark.parametrize(("length", "quality", "frames"), [(1 / 30, "fast", 1), (0.5, "fast", 15), (0.7, "preview", 21)])
def test_a_clip_has_every_frame(fake, length, quality, frames):
    fake()
    assert _frames(render.render_clip(StageScene(), length, quality=quality, width=270, height=480)) == frames


@FFMPEG
@POSIX
def test_frames_without_a_clip_are_not_finished(fake, monkeypatch):
    jobs = fake()
    shot = render.shot_for(StageScene(set="train"), 0.3, "preview", width=270, height=480)
    with monkeypatch.context() as m:
        m.setattr(render, "finish", lambda *_a: (_ for _ in ()).throw(RuntimeError("ffmpeg stopped")))
        with pytest.raises(RuntimeError):
            render.make(shot)
    assert shot.done == len(shot.frames) and render.seconds_left(shot) > 0
    assert render.make(shot).is_file() and render.seconds_left(shot) == 0
    assert len(jobs()) == 1                                    # nothing was drawn again


@POSIX
def test_a_changed_scene_is_another_render():
    a = render.shot_for(StageScene(set="train", light="lamp"), 3, "fast")
    assert a.folder == render.shot_for(StageScene(set="train", light=""), 3, "fast").folder       # its own light
    assert a.folder != render.shot_for(StageScene(set="train", light="ghost"), 3, "fast").folder
    assert a.folder != render.shot_for(StageScene(set="train", light="lamp"), 3, "good").folder
    empty = render.shot_for(StageScene(character="", emotion="sad"), 3, "fast")
    assert empty.folder == render.shot_for(StageScene(character="", emotion="happy"), 3, "fast").folder


@POSIX
def test_the_size_follows_the_graphics_card(fake, monkeypatch):
    fake(device="NVIDIA GeForce RTX 3050 (OPTIX)")
    assert render.final_quality(ask=False) == "fast"          # nobody has asked Blender yet
    assert render.final_quality() == "good"
    assert render.final_quality(ask=False) == "good"
    monkeypatch.setitem(config.providers(), "stage3d", {"quality": "best"})
    assert render.final_quality() == "best"


@FFMPEG
@POSIX
def test_a_card_that_gives_up_does_not_change_the_size(fake, monkeypatch):
    """Else the clip that was just made wouldn't be the one the page looks for."""
    fake(device="NVIDIA GeForce RTX 3050 (OPTIX)")
    assert render.final_quality() == "good"
    run = blender.run

    def gives_up(job, on_event=None):
        return run(job, lambda e: (on_event(e), "device" in e and on_event({"device": "", "why": "out of memory"})))

    monkeypatch.setattr(blender, "run", gives_up)
    render.render_clip(StageScene(set="train"), 0.2, quality="auto", width=270, height=480)
    shot = render.shot_for(StageScene(set="train"), 0.2, "auto", width=270, height=480)
    assert shot.quality.name == "good" and render.seconds_left(shot) == 0
    assert render.seconds_left(render.shot_for(StageScene(set="train"), 3.0)) is not None      # timed on the processor
    monkeypatch.setitem(config.providers(), "stage3d", {"device": "cpu"})
    assert render.final_quality() == "fast"


def test_the_time_is_measured_not_guessed():
    shot = render.shot_for(StageScene(set="train"), 4, "fast")
    assert render.seconds_left(shot) is None and render.in_words(None) == "not measured yet"
    small, big = render.shot_for(shot.scene, 4, "preview"), render.shot_for(shot.scene, 4, "good")
    render._remember(small, "", [1.0])
    render._remember(shot, "", [4.0])
    assert render.seconds_per_frame(shot) == pytest.approx(4.0, rel=.05)
    assert render.seconds_per_frame(small) == pytest.approx(1.0, rel=.05)
    assert 8 < render.seconds_per_frame(big) < 20
    assert render.in_words(render.seconds_left(shot)) == "about 8 minutes"


@FFMPEG
@POSIX
def test_the_command_line(fake, tmp_path):
    from typer.testing import CliRunner

    from ugc.cli import app as ugc_app

    jobs = fake()

    def ugc(*args):
        out = CliRunner().invoke(ugc_app, ["stage", *map(str, args)])
        return out.exit_code, " ".join(out.output.split())

    assert "Blender 5.3 is ready" in ugc()[1]
    assert "hotel_room" in ugc("list")[1] and "terrified" in ugc("list")[1]
    assert ugc("look", "--set", "train", "--out", tmp_path / "a.jpg")[0] == 0 and (tmp_path / "a.jpg").is_file()
    assert ugc("render", "--set", "train", "--who", "none", "--length", "0.3", "--quality", "preview", "--out", tmp_path / "a.mp4")[0] == 0
    assert ugc("render", "--set", "moonbase")[0] == 2 and ugc("render", "--quality", "huge")[0] == 2
    assert ugc("check", "train") == (0, "train: the mascot is in view through all 13 camera moves.") and jobs()[-1][0] == "check"
    assert ugc("pack", _pack(tmp_path / "p.zip", "happy")) == (0, "36 pictures added.")
    assert ugc("make-pack", tmp_path / "p.zip", "--out", tmp_path / "small.zip")[0] == 0
    assert ugc("pack", tmp_path / "a.jpg")[0] == 1


# ── the director ──────────────────────────────────────────────────────────────

def test_the_director_picks_sets_from_the_words():
    plan = plan_shots(script(), status=ready("blender", "card"), genre="story")
    assert [s.base.tool for s in plan.shots] == ["blender"] * 4
    assert [s.base.stage.set for s in plan.shots] == ["train", "train", "corridor", "corridor"]
    moves = [s.camera.move for s in plan.shots]
    assert all(a != b for a, b in itertools.pairwise(moves))
    assert all(s.base.stage.character == "jugnu" for s in plan.shots)


def test_without_blender_nothing_changes():
    plan = plan_shots(script(), status=ready("card"), genre="story")
    assert {s.base.tool for s in plan.shots} == {"card"} and all(s.base.stage is None for s in plan.shots)


def test_a_plan_made_with_blender_still_renders_without_it():
    plan = plan_shots(script(), status=ready("blender", "card"), genre="story")
    swapped = enforce(plan, ready("card"))
    assert {s.base.tool for s in swapped.shots} == {"card"}
    assert swapped.shots[0].fallback_from == "blender" and swapped.shots[0].base.stage is None
    three = enforce(plan, ready("three", "card")).shots[0].base
    assert three.tool == "three" and three.motion.kind in three.motion.kinds()


def test_the_set_follows_a_camera_changed_in_the_plan():
    plan = plan_shots(script(), status=ready("blender", "card"), genre="story")
    plan.shots[0].camera.move = "orbit"
    plan.shots[1].base.stage = None                           # the lead forgot to say which set
    out = enforce(plan, ready("blender", "card"))
    assert out.shots[0].base.stage.camera == "orbit"
    assert out.shots[1].base.stage is not None
    snap = stage_pick.with_move(StageScene(camera="snap_zoom"), stage_pick.camera_of(StageScene(camera="snap_zoom")))
    assert snap.camera == "snap_zoom"


def test_the_mascot_joins_a_picture_that_names_it(tmp_path):
    pic = tmp_path / "street.png"
    Image.new("RGB", (108, 192), (90, 90, 90)).save(pic)
    s = script("जुगनू आज बाज़ार गया।\n\nफिर वह घर लौटा।")
    for b in s.beats:
        b.broll = str(pic)
    plan = plan_shots(s, status=ready("picture", "mascot", "card"))
    assert [[x.tool for x in shot.layers] for shot in plan.shots] == [["picture", "mascot"], ["picture"]]


@FFMPEG
@POSIX
def test_blenders_camera_is_not_moved_twice(fake, monkeypatch, tmp_path):
    from ugc.director import render as director_render

    fake()
    seen = []
    real = director_render.camera_filter
    monkeypatch.setattr(director_render, "camera_filter", lambda cam, *a: (seen.append(cam.move), real(cam, *a))[1])
    monkeypatch.setitem(config.providers(), "stage3d", {"quality": "preview"})
    plan = plan_shots(script("लोकल ट्रेन आई।\n\nसब चुप थे।"), status=ready("blender", "card"), genre="story", width=270, height=480)
    out = director_render.render_plan(plan, tmp_path / "v.mp4", status=ready("blender", "card"))
    assert out.is_file() and set(seen) == {"static"}
    assert plan.shots[0].camera.move != "static"


# ── the mascot over a picture ─────────────────────────────────────────────────

def _pack(path, *emotions, extra=()):
    def png(mode, size, colour):
        buf = io.BytesIO()
        Image.new(mode, size, colour).save(buf, "PNG")
        return buf.getvalue()

    colour, facing = png("RGBA", (720, 900), (60, 160, 150, 255)), png("RGB", (360, 450), (128, 128, 255))
    with zipfile.ZipFile(path, "w") as z:
        for e in emotions:
            for k in cutout.IN + cutout.HOLD:
                z.writestr(f"frames/{e}/{k}.png", colour)
                z.writestr(f"normals/{e}/{k}.png", facing)
        for name in extra:
            z.writestr(name, colour)
    return path


def test_a_pack_can_only_write_where_it_belongs(tmp_path):
    pack = _pack(tmp_path / "p.zip", "happy", extra=("../../evil.png", "frames/../../x/hold_01.png", "frames/happy/run.exe",
                                                     "frames/unknown/hold_01.png", "/etc/frames/happy/hold_99.png"))
    assert cutout.add_pack(pack) == 36
    assert cutout.missing("jugnu", ["happy", "sad"]) == ["sad"]
    files = {p.suffix for p in (tmp_path).rglob("*") if p.is_file() and "content" in p.parts}
    assert files == {".webp"} and not list(tmp_path.rglob("evil*"))
    with pytest.raises(ValueError, match="no mascot pictures"):
        cutout.add_pack(_pack(tmp_path / "empty.zip"))
    (tmp_path / "not.zip").write_text("hello")
    with pytest.raises(ValueError, match="isn't a zip"):
        cutout.add_pack(tmp_path / "not.zip")


def test_feelings_change_through_the_resting_face():
    shown = cutout.play(StageScene(emotion="happy", emotion_to="shocked", change_at=.5), 2.0, 30)
    assert len(shown) == 60 and shown[0] == ("happy", "hold_01") and shown[-1][0] == "shocked"
    assert shown[30:33] == [("happy", "in_08"), ("happy", "in_05"), ("happy", "in_03")]
    assert shown[33] == ("shocked", "in_03")


@FFMPEG
def test_the_mascot_clip_is_see_through(tmp_path):
    cutout.add_pack(_pack(tmp_path / "p.zip", "happy"))
    out = cutout.overlay_clip(StageScene(emotion="happy", light="flicker", light_to="studio"), 0.4, tmp_path / "m.mov")
    said = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=pix_fmt,nb_frames,width", "-of", "csv=p=0", str(out)],
                          capture_output=True, text=True, check=True).stdout
    assert said.strip() == "720,argb,12"


@FFMPEG
@POSIX
def test_blender_draws_the_pictures_that_are_missing(fake, tmp_path):
    jobs = fake()
    cutout.overlay_clip(StageScene(emotion="proud"), 0.1, tmp_path / "m.mov")
    assert jobs() == [["cutouts", None]] and cutout.missing("jugnu", ["proud"]) == []


def test_without_pictures_or_blender_it_says_so(monkeypatch, tmp_path):
    monkeypatch.setattr(blender, "available", lambda: "Blender is not installed.")
    assert "Add the pack in Tools" in cutout.available()
    with pytest.raises(blender.BlenderError, match="^Blender: Jugnu"):
        cutout.overlay_clip(StageScene(emotion="happy"), 0.1, tmp_path / "m.mov")


# ── the app ───────────────────────────────────────────────────────────────────

@pytest.fixture
def app(monkeypatch):
    rows = [services._row("ffmpeg", "ffmpeg", "ai", services.READY, "")] + [
        services._row(f"tool:{t}", t, "director", services.READY if why is None else services.MISSING, "", fix=why or "")
        for t, why in ready("blender", "card", "picture", "mascot").items()]
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows)
    made = App()
    yield made
    made.jobs.close()


def story(app):
    return app.paste_script(app.create({"brief": "जुगनू", "style": "pictures"})["id"], STORY)


def test_every_3d_choice_can_be_picked(app):
    v = story(app)
    offered = v["options"]["stage"]
    assert not offered["off"] and "mascot" not in [t["id"] for t in v["options"]["tools"]]
    for key, values in stage_app.allowed().items():
        for value in (values[0], values[-1]):
            app.set_shot(v["id"], 0, {key: value})
    for move in STAGE_MOVES:
        assert app.set_shot(v["id"], 0, {"move": move})["shots"][0]["camera"]["move"] == move
    with pytest.raises(Refused):
        app.set_shot(v["id"], 0, {"set": "moonbase"})


def test_your_picks_reach_the_scene(app):
    v = story(app)
    v = app.set_shot(v["id"], 0, {"set": "study", "emotion": "angry", "emotion_to": "none", "light": "alert", "character": "siyar"})
    scene = v["shots"][0]["stage"]["scene"]
    assert (scene["set"], scene["emotion"], scene["emotion_to"], scene["light"], scene["character"]) == ("study", "angry", "", "alert", "siyar")
    v = app.set_shot(v["id"], 0, {"character": "none"})
    assert v["shots"][0]["stage"]["scene"]["character"] == ""
    assert "Press Quick look" in v["stage_note"]
    assert app.patch(v["id"], {"settings": {"stage_quality": "good"}})["settings"]["stage_quality"] == "good"
    with pytest.raises(Refused):
        app.patch(v["id"], {"settings": {"stage_quality": "enormous"}})


@FFMPEG
@POSIX
def test_quick_look_then_the_real_one_from_the_app(app, fake):
    import time

    fake()
    v = story(app)

    def run(what, shot=0):
        job = app.run(v["id"], "stage", {"what": what, "shot": shot})
        for _ in range(600):
            if app.jobs.get(job["id"])["state"] not in ("waiting", "running"):
                break
            time.sleep(.1)
        done = app.jobs.get(job["id"])
        assert done["state"] == "done", app.jobs.log(job["id"])
        return done, app.view(v["id"])["shots"][shot]["stage"]

    done, now = run("look")
    assert now["look"].startswith(f"/files/{v['id']}/stage/") and not now["finished"]
    assert len(done["done_steps"]) == 1                       # its progress isn't a list of steps
    _done, now = run("full")
    assert now["finished"] and now["full"]
    video, code = videos.get(v["id"]), videos.script_hash(videos.load_script(videos.get(v["id"])))
    from ugc.app import director

    plan = director.build(video, videos.load_script(video), ready("blender", "card", "picture", "mascot"))
    clip = stage_app.shown(video, stage_app.shot_of(video, code, plan, 0, "full"))
    clip.unlink()                                              # as when it was rendered by making the video
    stage_app.show_made(video, code, plan)
    assert clip.is_file()
    clip.unlink()                                              # as when another video has the same scene
    assert app.view(v["id"])["shots"][0]["stage"]["full"] and clip.is_file()
    changed = app.set_shot(v["id"], 0, {"light": "ghost"})["shots"][0]["stage"]
    assert "look" not in changed and not changed["finished"]


@POSIX
def test_the_mascot_can_stand_in_front_of_your_own_picture(app, fake, tmp_path):
    fake()
    v = story(app)
    pic = tmp_path / "content" / "videos" / v["id"] / "broll" / "a.png"
    pic.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (108, 192), (90, 90, 90)).save(pic)
    videos.set_picture(videos.get(v["id"]), 0, pic)
    assert app.view(v["id"])["shots"][0]["stage"]["on"] is False
    stage = app.set_shot(v["id"], 0, {"guide": "left", "emotion": "happy"})["shots"][0]["stage"]
    assert stage["on"] and stage["scene"]["place"] == "left" and stage["scene"]["emotion"] == "happy"
    assert app.view(v["id"])["shots"][0]["why"] == "You added this picture."


@POSIX
def test_a_mascot_the_director_added_follows_your_picks(app, fake):
    fake()
    from ugc.app import director

    v = story(app)
    video = videos.get(v["id"])
    pic = video.dir / "broll" / "a.png"
    pic.parent.mkdir(exist_ok=True)
    Image.new("RGB", (108, 192), (90, 90, 90)).save(pic)
    script = videos.load_script(video)
    script.beats[0].broll = str(pic)                          # names Jugnu, so the director adds it
    status = ready("picture", "mascot", "card")

    def mascot():
        return [x.stage for x in director.build(video, script, status).shots[0].layers if x.tool == "mascot"]

    assert mascot()
    videos.set_picture(video, 0, pic)                          # as the Pictures step does with a made one
    assert mascot()
    app.set_shot(v["id"], 0, {"emotion": "angry", "light": "alert"})
    assert (mascot()[0].emotion, mascot()[0].light) == ("angry", "alert")
    app.set_shot(v["id"], 0, {"guide": "none"})
    assert not mascot()
    videos.set_picture(video, 0, None)
    assert app.view(v["id"])["shots"][0]["stage"]["kind"] == "set"           # and a 3D set doesn't mind that pick


def test_a_mascot_without_pictures_is_left_out_not_a_failure(app, monkeypatch, tmp_path):
    monkeypatch.setattr(blender, "available", lambda: "Blender is not installed.")
    cutout.add_pack(_pack(tmp_path / "p.zip", "happy"))        # Jugnu's, and only this feeling
    assert stage_app.catalogue(ready("mascot"))["guides"] == ["jugnu"]
    assert TOOLS["mascot"].check() is None
    monkeypatch.setitem(config.providers(), "stage3d", {"mascot": "mitti"})
    assert TOOLS["mascot"].check() is None                     # Jugnu can still be picked for a shot
    status = ready("picture", "mascot", "card")

    def shown(**scene):
        plan = plan_shots(script(), status=ready("card"))
        plan.shots[0].layers = [Layer(tool="picture", source=str(tmp_path / "a.png")), stage_pick.mascot_layer(StageScene(**scene))]
        out = enforce(plan, status)
        return [x.tool for x in out.shots[0].layers], out.notes

    assert shown(emotion="happy")[0] == ["picture", "mascot"]
    for scene in ({"emotion": "happy", "character": "mitti"}, {"emotion": "sad"}, {"emotion": "happy", "character": ""}):
        layers, notes = shown(**scene)
        assert layers == ["picture"] and "left the mascot out" in notes[-1]


def test_only_the_headline_goes_over_a_set(app):
    v = app.paste_script(app.create({"brief": "जुगनू", "style": "pictures"})["id"], "रात की आख़िरी लोकल में जुगनू अकेला था।\n\nवह डर गया।")
    from ugc.app import director

    video = videos.get(v["id"])
    s = videos.load_script(video)
    s.beats[0].on_screen = ""
    base = director.build(video, s, ready("blender", "card")).shots[0].base
    assert base.tool == "blender" and base.text == ""


def test_a_changed_join_changes_how_long_the_shot_is(app):
    v = story(app)
    video, script = videos.get(v["id"]), videos.load_script(videos.get(v["id"]))
    from ugc.app import director

    def length(i=0):
        plan = director.build(video, script, ready("blender", "card"))
        return stage_app.shot_of(video, videos.script_hash(script), plan, i, "preview").length

    app.set_shot(v["id"], 0, {"transition": "cut"})
    stage_app.keep_lengths(video, videos.script_hash(script), director.build(video, script, ready("blender", "card")))
    cut = length()
    app.set_shot(v["id"], 0, {"transition": "fade"})
    assert length() > cut


def test_the_page_and_the_render_agree_on_the_size(app, monkeypatch):
    from ugc.app import worker

    video = videos.get(story(app)["id"])
    for config_says, you_say, size in (("best", "auto", "best"), ("best", "fast", "fast"), ("auto", "auto", "fast")):
        monkeypatch.setitem(config.providers(), "stage3d", {"quality": config_says})
        video.settings.stage_quality = you_say
        page = render.final_quality(you_say, ask=False)
        worker._stage_quality(video)
        assert page == render.final_quality(ask=False) == render.final_quality(you_say, ask=False) == size


def test_a_pack_goes_in_through_the_app(app, tmp_path):
    with pytest.raises(Refused, match="zip"):
        app.pack_target("jugnu.exe")
    target = app.pack_target("jugnu.zip")
    _pack(target, "happy")
    app.pack_added(target)
    assert cutout.has_any("jugnu") and not target.exists()


def test_tools_say_how_to_install_blender(monkeypatch):
    monkeypatch.setattr(blender, "find", lambda: None)
    monkeypatch.setattr(blender, "_configured", lambda: "")
    row = next(r for r in services._stage() if r["id"] == "blender")
    assert row["state"] == services.MISSING and blender.install_command() in row["fix"]


def test_the_leads_move_inside_a_set_is_kept():
    draft = plan_shots(script(), status=ready("blender", "card"), genre="story")
    plan = draft.model_copy(deep=True)
    plan.shots[0].base.stage.camera = "vertigo"
    plan.shots[1].camera.move = "pan_left"                    # said on the shot instead: that counts too
    for s, d in zip(plan.shots, draft.shots, strict=True):
        stage_pick.follow_set(s, d.base.stage)
    out = enforce(plan, ready("blender", "card"))
    assert [s.base.stage.camera for s in out.shots[:2]] == ["vertigo", "pan_left"]
    assert out.shots[0].camera.move == "pull_out"


def test_the_lead_is_told_about_the_sets_only_when_they_work():
    assert stage_pick.brief(ready("card")) == ""
    told = stage_pick.brief(ready("blender"))
    assert "train" in told and "ghost_story" in told and "vertigo" in told
    assert Layer(tool="blender", stage={"set": "train"}).stage.set == "train"


# ── the real thing ────────────────────────────────────────────────────────────

@FFMPEG
@pytest.mark.skipif(blender.available() is not None, reason="Blender isn't installed")
def test_real_blender_draws_a_set(tmp_path):
    out = render.render_still(StageScene(set="plain_stage", emotion="happy"), 2.0, tmp_path / "look.jpg", width=144, height=256)
    im = Image.open(out).convert("RGB")
    assert im.size == (144, 256) and im.convert("L").getextrema()[1] > 120
    assert render.seconds_per_frame(render.shot_for(StageScene(set="plain_stage"), 2.0, "fast")) > 0
