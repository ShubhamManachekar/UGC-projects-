"""The local app: its server, its videos, its prices, its jobs and its plain commands. No network."""
import dataclasses
import http.client
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest
import requests
from typer.testing import CliRunner

from ugc import auth, config
from ugc.app import costs, director, jobs, plain, plan, services, videos, worker
from ugc.app.api import App, Refused
from ugc.app.server import Server
from ugc.cli import app as cli

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
HAS_DIRECTOR = importlib.util.find_spec("ugc.director") is not None
WORDS = ("[3 FREE tools] Three free tools that replace paid apps.\n\nNumber one. OpenFilm edits the video.\n\n"
         "Number two. Manim draws the numbers.\n\nComment TOOLS and I'll send the links.")
HINDI = "[3:33 की लोकल] हर रात तीन बजकर तैंतीस पर एक लोकल आती है।\n\nटाइमटेबल में वह ट्रेन है ही नहीं।\n\nअगले भाग के लिए फॉलो करो।"


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("UGC_WORKSPACE", str(tmp_path / "content"))


def rows(**ready):
    """What `services.fresh` would say, with only the named services ready."""
    names = {"claude", "gemini", "openai", "ffmpeg", "crew:opus", "crew:sonnet", *ready}
    found = [services._row(n, n, "ai", services.READY if ready.get(n) else services.NEEDS, "") for n in names]
    if HAS_DIRECTOR:
        from ugc.director.tools import tool_status

        found += [services._row(f"tool:{n}", n, "director", services.MISSING if why else services.READY, "",
                                fix=why or "") for n, why in tool_status().items()]
    return found


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(auth, "has_google", lambda *_a, **_k: False)      # looking for real Google keys takes seconds
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows(ffmpeg=True))
    made = App()
    yield made
    made.jobs.close()


def video_with(app, text=WORDS, style="split_listicle"):
    return app.paste_script(app.create({"brief": "free tools", "style": style})["id"], text)


def finished(app, job_id, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = app.jobs.get(job_id)
        if job["state"] not in jobs.ACTIVE:
            return job
        time.sleep(0.05)
    raise AssertionError(f"still {job['state']}: {job['doing']}")


# ── the server ────────────────────────────────────────────────────────────────

@pytest.fixture
def server(app):
    srv = Server(0, app)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def ask(srv, method, path, body=None, *, cookie=True, headers=None):
    con = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=10)
    head = {"Origin": f"http://127.0.0.1:{srv.port}"}
    if cookie:
        head["Cookie"] = f"ugc_app={srv.token}"
    head |= headers or {}
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    con.request(method, path, data, {k: v for k, v in head.items() if v is not None})
    res = con.getresponse()
    raw = res.read()
    con.close()
    return res, raw


def test_only_this_computer_can_reach_it(server):
    assert server.server_address[0] == "127.0.0.1"
    assert ask(server, "GET", "/api/videos")[0].status == 200
    assert ask(server, "GET", "/api/videos", headers={"Host": "192.168.1.5:8765"})[0].status == 403
    assert ask(server, "GET", "/api/videos", headers={"Host": f"evil.example:{server.port}"})[0].status == 403


def test_every_page_needs_the_cookie_from_the_link(server):
    for path in ("/", "/app.js", "/api/boot", "/files/x/y.mp4"):
        assert ask(server, "GET", path, cookie=False)[0].status == 403
    assert ask(server, "GET", "/api/boot", cookie=False, headers={"Cookie": "ugc_app=guess"})[0].status == 403
    assert ask(server, "GET", "/open?k=guess", cookie=False)[0].status == 403
    res, _ = ask(server, "GET", f"/open?k={server.token}", cookie=False)
    assert res.status == 303 and "HttpOnly" in res.headers["Set-Cookie"] and "Strict" in res.headers["Set-Cookie"]


def test_another_site_cannot_change_anything(server):
    body = {"brief": "x"}
    assert ask(server, "POST", "/api/videos", body, headers={"Origin": "http://evil.example"})[0].status == 403
    assert ask(server, "POST", "/api/videos", body, headers={"Origin": None})[0].status == 403
    assert ask(server, "POST", "/api/close", {}, headers={"Origin": "null"})[0].status == 403
    assert videos.list_all() == []
    assert ask(server, "POST", "/api/videos", body)[0].status == 201


def test_accounts_are_connected_and_switched_off_from_the_screens(server, app, monkeypatch):
    from ugc.director import signin

    started = []
    monkeypatch.setattr(signin, "start_login", lambda account: started.append(account)
                        or types.SimpleNamespace(poll=lambda: None, pid=0))
    monkeypatch.setattr("ugc.app.api.kill_tree", lambda _p: None)
    res, raw = ask(server, "POST", "/api/accounts/gemini/connect", {})
    assert res.status == 200 and started == ["gemini"] and json.loads(raw)["waiting"]
    assert json.loads(ask(server, "GET", "/api/accounts/gemini")[1])["ready"] is False
    assert ask(server, "POST", "/api/accounts/gemini/use", {"on": False})[0].status == 200
    assert signin.switched_off() == {"gemini"}
    assert ask(server, "POST", "/api/accounts/nobody/connect", {})[0].status == 400
    assert ask(server, "POST", "/api/accounts/gemini/connect", {}, headers={"Origin": "http://evil.example"})[0].status == 403


def test_files_stay_inside_the_videos_folder(server, app, tmp_path):
    vid = video_with(app)["id"]
    folder = videos.root() / vid
    (folder / "uploads").mkdir()
    (folder / "uploads" / "a.mp4").write_bytes(b"0123456789")
    (tmp_path / "content" / "outside.mp4").write_bytes(b"secret")
    assert ask(server, "GET", f"/files/{vid}/uploads/a.mp4")[1] == b"0123456789"
    for path in (f"/files/{vid}/video.json", f"/files/{vid}/../../outside.mp4", f"/files/{vid}/%2e%2e/%2e%2e/outside.mp4",
                 "/files/../outside.mp4", f"/files/{vid}/uploads", "/../api.py", "/%2e%2e/api.py",
                 "/..%5capi.py"):
        assert ask(server, "GET", path)[0].status == 404, path


def test_a_player_can_ask_for_part_of_a_video(server, app):
    vid = video_with(app)["id"]
    (videos.root() / vid / "uploads").mkdir()
    (videos.root() / vid / "uploads" / "a.mp4").write_bytes(b"0123456789")
    url = f"/files/{vid}/uploads/a.mp4"
    res, raw = ask(server, "GET", url, headers={"Range": "bytes=2-4"})
    assert (res.status, raw, res.headers["Content-Range"]) == (206, b"234", "bytes 2-4/10")
    assert ask(server, "GET", url, headers={"Range": "bytes=7-"})[1] == b"789"
    assert ask(server, "GET", url, headers={"Range": "bytes=-3"})[1] == b"789"
    assert ask(server, "GET", url, headers={"Range": "bytes=50-"})[0].status == 416


def test_page_can_only_load_its_own_files(server):
    res, page = ask(server, "GET", "/")
    policy = res.headers["Content-Security-Policy"]
    assert "default-src 'none'" in policy and "script-src 'self'" in policy and "unsafe" not in policy
    assert b"https://" not in page and b"onclick" not in page
    for name in ("app.js", "app.css", "fonts/anek-devanagari.woff2", "icon.svg"):
        assert ask(server, "GET", f"/{name}")[0].status == 200


def test_upload_checks_the_file(server, app):
    vid = video_with(app)["id"]
    res, raw = ask(server, "PUT", f"/api/videos/{vid}/files/footage?name=notes.txt", b"hello")
    assert res.status == 400 and "mp4" in json.loads(raw)["error"]
    if HAS_FFMPEG:
        res, raw = ask(server, "PUT", f"/api/videos/{vid}/files/footage?name=clip.mp4", b"not a video")
        assert res.status == 400 and "Export it again" in json.loads(raw)["error"]
        assert list((videos.root() / vid / "uploads").iterdir()) == []


# ── keys ──────────────────────────────────────────────────────────────────────

def test_key_values_never_reach_a_page_a_log_or_an_error(server, app, monkeypatch):
    secrets = {"OPENAI_API_KEY": "plainlooking12345", "GEMINI_API_KEY": "AIzaSyNotARealKey000", "FAL_KEY": "falvalue999"}
    for name, value in secrets.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: services.collect())
    pages = b"".join(ask(server, "GET", p)[1] for p in ("/api/boot", "/api/services?fresh=1", "/api/videos"))
    told = json.dumps(plain.explain("401 bad key " + " ".join(secrets.values())))
    for value in secrets.values():
        assert value.encode() not in pages and value not in told


def test_a_key_added_while_the_app_is_open_is_hidden_too(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("NEW_API_KEY=addedlater123\nNAME=ordinary\n")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    assert plain.redact("addedlater123 ordinary") == "[hidden] ordinary"


def test_steps_read_the_keys_file_afresh(monkeypatch):
    monkeypatch.setattr(jobs, "_AT_START", {"OPENAI_API_KEY": "old", "OTHER": "file"})
    monkeypatch.setenv("OPENAI_API_KEY", "old")
    monkeypatch.setenv("OTHER", "set by hand")
    env = jobs.child_env()
    assert "OPENAI_API_KEY" not in env and env["OTHER"] == "set by hand" and env["PYTHONUTF8"] == "1"
    assert env["NO_GCE_CHECK"] == "true" and "NO_GCE_CHECK" not in jobs.os.environ      # the app, not the commands


def test_the_windows_app_keeps_your_things_in_their_own_folder(tmp_path, monkeypatch):
    home = tmp_path / "मेरे वीडियो"
    monkeypatch.setenv("UGC_HOME", str(home))
    monkeypatch.setenv("UGC_WORKSPACE", "content")
    assert config.env_file() == home / ".env" and videos.root() == home / "content" / "videos"
    monkeypatch.delenv("UGC_HOME")
    assert config.env_file() == config.ROOT / ".env"


def test_the_windows_app_gives_no_advice_for_a_terminal(monkeypatch):
    monkeypatch.setattr(config, "PACKAGED", True)
    monkeypatch.setattr(services.importlib.util, "find_spec", lambda _name: None)
    monkeypatch.setattr(services, "_motion", lambda: [services._row("three", "3D", "tool", services.MISSING, "", fix="run `npm install`")])
    found = {r["id"]: r for r in services.collect()}
    assert "installer again" in found["three"]["fix"] and "isn't in the Windows app" in found["whisper"]["fix"]
    assert "elevenlabs" not in found                          # only `ugc run` uses it


# ── the launcher of the Windows app ───────────────────────────────────────────

def launched(tmp_path, **env):
    """`python -m ugc.app.desktop`, as the launcher starts it."""
    return subprocess.Popen([*jobs.python(), "ugc.app.desktop"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", cwd=tmp_path,
                            env={**jobs.child_env(), "UGC_HOME": str(tmp_path / "home"), "UGC_WORKSPACE": "content",
                                 "UGC_NO_BROWSER": "1", **env})


@pytest.mark.parametrize("goodbye", ["close\n", ""])           # told to close, or the launcher is gone
def test_the_launcher_opens_and_closes_the_app(tmp_path, goodbye):
    proc = launched(tmp_path)
    said = proc.stdout.readline()
    note = tmp_path / "home" / "content" / ".app.json"
    assert said.startswith("open http://127.0.0.1:") and json.loads(note.read_text())["link"] == said.split()[1]
    with requests.Session() as page:                            # what it starts must not wait for the launcher
        page.trust_env = False
        assert page.get(said.split()[1], timeout=10).status_code == 200
        assert page.get(said.split()[1].split("/open")[0] + "/api/services", timeout=100).status_code == 200
    second = launched(tmp_path)
    assert second.communicate(timeout=30)[0].strip() == said.strip() and second.returncode == 3
    _, trouble = proc.communicate(goodbye, timeout=30)
    assert proc.returncode == 0 and not note.exists(), trouble


def test_the_launcher_hears_why_the_app_cannot_start(tmp_path):
    (tmp_path / "home").write_text("a file, not a folder")
    out, _ = launched(tmp_path).communicate(timeout=30)
    assert out.startswith("error The folder for your videos can't be used:") and out.count("\n") == 1


# ── videos and scripts ────────────────────────────────────────────────────────

def test_pasted_words_become_shots(app):
    view = video_with(app)
    beats = view["script"]["beats"]
    assert [b["kind"] for b in beats] == ["hook", "item", "item", "cta"]
    assert beats[0]["on_screen"] == "3 FREE tools" and beats[0]["vo"].startswith("Three free")
    assert view["steps"]["script"] == "done" and view["next"] == "shots"


def test_pasted_json_is_read_as_it_is():
    script = videos.script_from_text(WORDS)
    again = videos.script_from_text("Here it is:\n```json\n" + script.model_dump_json() + "\n```")
    assert again == script
    with pytest.raises(ValueError, match="at least two lines"):
        videos.script_from_text("  ")


def test_pictures_follow_their_shots(app):
    view = video_with(app)
    video = videos.get(view["id"])
    for shot in (1, 2):
        path = video.dir / "broll" / f"{shot}.png"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"x")
        videos.set_picture(video, shot, path)
    beats = view["script"]["beats"]
    moved = {**view["script"], "beats": [beats[0], beats[2], beats[3]]}         # shot 2 deleted
    app.put_script(view["id"], {"script": moved, "order": [0, 2, 3]})
    assert {i: p.name for i, p in videos.pictures(video).items()} == {1: "2.png"}


def test_a_name_you_typed_stays(app):
    view = video_with(app)
    app.patch(view["id"], {"title": "My name for it"})
    view["script"]["beats"][0]["vo"] = "Three free tools, tried for a week."
    assert app.put_script(view["id"], {"script": view["script"], "order": [0, 1, 2, 3]})["title"] == "My name for it"
    assert app.set_shot(view["id"], 1, {"tool": "slide"})["title"] == "My name for it"
    other = app.create({"brief": "free tools"})
    written = videos.script_from_text(WORDS, title="A better title")
    assert videos.put_script(other["id"], written, order=[None] * 4).title == "A better title"


def test_pictures_named_in_a_pasted_script_are_copied_in(app, tmp_path):
    picture = tmp_path / "made earlier.png"
    picture.write_bytes(b"picture")
    script = videos.script_from_text(WORDS)
    script.beats[1].broll = script.beats[2].broll = str(picture)
    view = video_with(app, "```json\n" + script.model_dump_json() + "\n```")
    assert set(view["pictures"]) == {"1", "2"} and not any(s["waiting"] for s in view["shots"])
    picture.unlink()
    assert len(videos.pictures(videos.get(view["id"]))) == 2


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_a_clip_in_use_is_not_deleted_by_a_new_upload(app, monkeypatch):
    vid = video_with(app)["id"]
    clips = [app.upload_target(vid, "footage", "a.mp4") for _ in range(2)]
    for clip in clips:
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.2", str(clip)], check=True)
    app.uploaded(vid, "footage", clips[0])
    monkeypatch.setattr(app.jobs, "busy", lambda _vid: True)            # the render began while this one was on its way
    app.uploaded(vid, "footage", clips[1])
    assert clips[0].is_file() and videos.get(vid).upload("footage") == clips[1]


def test_the_music_credit_goes_into_the_caption(app):
    vid = video_with(app)["id"]
    (videos.get(vid).dir / "uploads").mkdir()
    (videos.get(vid).dir / "uploads" / "m.mp3").write_bytes(b"x")
    credit = "Song by Artist, CC BY 4.0"
    video = videos.update(vid, lambda v: (v.uploads.update(music="m.mp3"), setattr(v, "music_credit", credit)))
    script, out = videos.load_script(video), video.take_dir(1)
    worker._post_files(video, script, out)
    assert credit in (out / "caption.txt").read_text(encoding="utf-8")
    app.remove_upload(vid, "music")
    worker._post_files(videos.get(vid), script.model_copy(update={"caption": "Hi"}), out)
    assert credit not in (out / "caption.txt").read_text(encoding="utf-8")


def test_a_video_id_cannot_leave_the_folder():
    for bad in ("..", "../x", "", "a/b", "_bin", "A" * 5):
        with pytest.raises(videos.NotFound):
            videos.get(bad)


def test_deleting_keeps_the_files(app):
    vid = video_with(app)["id"]
    kept = app.delete(vid)["moved_to"]
    assert videos.list_all() == [] and (videos.root() / "_bin").is_dir() and "_bin" in kept


def test_script_notes_are_in_plain_words(app):
    view = app.blank_script(app.create({"brief": "x"})["id"])
    assert not view["report"]["ready"] and view["report"]["score"] == 0
    text = " ".join(n["text"] for n in view["report"]["notes"])
    assert "beat" not in text.lower() and "Write what is said in this shot." in text


# ── shots ─────────────────────────────────────────────────────────────────────

def test_your_choice_of_tool_and_move_is_kept(app):
    vid = video_with(app)["id"]
    view = app.set_shot(vid, 1, {"tool": "slide", "move": "push_in"})
    shot = view["shots"][1]
    assert shot["tool"] == "slide" and shot["camera"]["move"] == "push_in"
    with pytest.raises(Refused):
        app.set_shot(vid, 1, {"tool": "nonsense"})
    with pytest.raises(Refused):
        app.set_shot(vid, 1, {"move": "nonsense"})
    with pytest.raises(Refused):
        app.set_shot(vid, 99, {"tool": "slide"})


def test_every_choice_on_offer_can_be_picked(app):
    vid = video_with(app)["id"]
    options = app.view(vid)["options"]
    for tool in options["tools"]:
        assert app.set_shot(vid, 1, {"tool": tool["id"]})["shots"][1]["tool"] == (tool["id"] or "auto")
    for move in options["camera"]:
        assert app.set_shot(vid, 1, {"move": move["id"]})["shots"][1]["camera"]["move"] == move["id"]


# ── prices ────────────────────────────────────────────────────────────────────

def test_a_paid_step_waits_for_a_yes_to_its_price(app, monkeypatch):
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows(claude=True, ffmpeg=True, gemini=True))
    started = []
    monkeypatch.setattr(app.jobs, "start", lambda *a: started.append(a) or {"id": "x"})
    vid = video_with(app)["id"]
    quote = app.quote(vid, "write_crew", {})
    assert quote["paid"] and "₹" in quote["text"]
    for wrong in (None, 0, quote["high_usd"] / 2):
        with pytest.raises(Refused) as no:
            app.run(vid, "write_crew", {}, accept_usd=wrong)
        assert no.value.code == 402
    assert started == []
    app.run(vid, "write_crew", {}, accept_usd=quote["high_usd"])
    assert len(started) == 1


def test_the_price_follows_what_would_be_made(app, monkeypatch):
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows(ffmpeg=True, gemini=True))
    vid = video_with(app)["id"]
    for shot in (1, 2):
        app.set_shot(vid, shot, {"tool": "photo"})
    free, paid = (app.quote(vid, "pictures", {"provider": p}) for p in ("local", "gemini"))
    assert free["text"] == "Free" and not free["paid"]
    assert paid["paid"] and paid["high_usd"] == pytest.approx(2 * costs.GEMINI_IMAGE_USD)
    one = app.quote(vid, "pictures", {"provider": "gemini", "only": [1]})
    assert one["high_usd"] == pytest.approx(costs.GEMINI_IMAGE_USD)


def test_an_animation_without_a_scene_is_not_called_free(app, monkeypatch):
    """`fill_broll` sends such a shot to the picture service, so it has to be priced like one."""
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows(ffmpeg=True, gemini=True))
    view = video_with(app)
    view["script"]["beats"][1].update(visual="motion", motion=None)
    view["script"]["beats"][2].update(visual="slide")
    app.put_script(view["id"], {"script": view["script"]})
    assert app.quote(view["id"], "pictures", {"provider": "gemini"})["high_usd"] == pytest.approx(costs.GEMINI_IMAGE_USD)
    app.set_shot(view["id"], 1, {"tool": "motion"})          # picked here, it gets a scene and is drawn on the PC
    assert not app.quote(view["id"], "pictures", {"provider": "gemini"})["paid"]


def test_blocked_steps_say_why(app):
    vid = app.create({"brief": "x"})["id"]
    with pytest.raises(Refused, match="Claude isn't signed in"):
        app.run(vid, "write_crew", {})
    with pytest.raises(Refused, match="Write a script first"):
        app.run(vid, "render", {})
    with pytest.raises(Refused, match="Unknown step"):
        app.run(vid, "rm -rf", {})


def test_tokens_are_counted_as_money(app, monkeypatch, capsys):
    script = videos.script_from_text(WORDS).model_dump_json()

    def create(**kw):
        return types.SimpleNamespace(model=kw["model"], stop_reason="end_turn",
                                     usage=types.SimpleNamespace(input_tokens=1_000_000, output_tokens=0),
                                     content=[types.SimpleNamespace(type="text", text=script)])

    fake = types.SimpleNamespace(messages=types.SimpleNamespace(create=create),
                                 beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    monkeypatch.setattr(auth, "anthropic_client", lambda: fake)
    vid = app.create({"brief": "free tools"})["id"]
    spec = videos.root() / vid / "s.spec"
    videos.write_json(spec, {"video": vid, "step": "write_quick", "options": {}})
    assert worker.main(str(spec)) == 0
    events = [json.loads(x[2:]) for x in capsys.readouterr().out.splitlines() if x.startswith("@@")]
    spent = [e["spent_usd"] for e in events if "spent_usd" in e]
    model = config.providers().get("script", {}).get("model", "claude-sonnet-4-6")
    assert spent and spent[0] == pytest.approx(costs.prices()[model][0])
    assert len(app.view(vid)["shots"]) == 4


def test_pictures_already_paid_for_are_kept_when_a_later_shot_fails(app, monkeypatch, capsys):
    from ugc.visuals import broll

    vid = video_with(app)["id"]
    app.set_shot(vid, 1, {"tool": "photo"})
    app.set_shot(vid, 2, {"tool": "clip"})

    def picture(_prompt, out, **_kw):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"x")
        return out, "gemini"

    def clip(*_a, **_kw):
        raise RuntimeError("429 rate limit")

    monkeypatch.setattr(broll, "generate_image", picture)
    monkeypatch.setattr(broll, "pick_provider", lambda name: name)
    monkeypatch.setattr("ugc.visuals.clips.omni_clip", clip)
    done = worker.pictures(videos.get(vid), {"provider": "gemini"})
    assert set(videos.pictures(videos.get(vid))) == {1, 2} and "Shot 3" in done["problems"][0]
    spent = [json.loads(x[2:])["spent_usd"] for x in capsys.readouterr().out.splitlines() if "spent_usd" in x]
    assert spent[-1] == pytest.approx(2 * costs.GEMINI_IMAGE_USD)


# ── jobs ──────────────────────────────────────────────────────────────────────

def pretend(monkeypatch, code):
    """Run `code` where the worker would run."""
    def spawn(_spec):
        extra = {} if sys.platform == "win32" else {"start_new_session": True}
        return subprocess.Popen([sys.executable, "-u", "-c", code], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", **extra)

    monkeypatch.setattr(jobs, "_spawn", spawn)


def start(app):
    vid = video_with(app)["id"]
    return vid, app.jobs.start(videos.get(vid), "render", {}, {})["id"]


def test_a_finished_job_keeps_its_steps_and_its_cost(app, monkeypatch):
    pretend(monkeypatch, 'print(\'@@{"doing": "One"}\'); print(\'@@{"doing": "Two", "spent_usd": 0.5}\'); '
                         'print("hello"); print(\'@@{"result": {"take": 1}}\')')
    vid, jid = start(app)
    job = finished(app, jid)
    assert (job["state"], job["done_steps"], job["result"]) == ("done", ["One", "Two"], {"take": 1})
    assert videos.get(vid).spent_usd == 0.5 and "hello" in app.jobs.log(jid)


def test_the_cost_is_saved_before_the_job_is_done(app, monkeypatch):
    pretend(monkeypatch, 'print(\'@@{"doing": "One", "spent_usd": 0.5}\')')
    spent, end = [], jobs.Jobs._end
    monkeypatch.setattr(jobs.Jobs, "_end", lambda self, job, *a, **kw: (
        spent.append(videos.get(job["video"]).spent_usd), end(self, job, *a, **kw))[1])
    finished(app, start(app)[1])
    assert spent == [0.5]


def test_a_failed_job_says_what_to_do(app, monkeypatch):
    pretend(monkeypatch, 'print(\'@@{"error": "RuntimeError: 429 rate limit"}\'); raise SystemExit(1)')
    job = finished(app, start(app)[1])
    assert job["state"] == "failed" and "limiting" in job["error"]["what"] and "Wait" in job["error"]["todo"]


def test_a_crash_without_a_message_is_still_explained(app, monkeypatch):
    pretend(monkeypatch, "import os; os._exit(3)")
    job = finished(app, start(app)[1])
    assert job["state"] == "failed" and job["error"]["todo"]


def test_stopping_stops_everything_the_step_started(app, monkeypatch, tmp_path):
    beat = tmp_path / "beat"
    child = f"import time\nwhile True:\n    open({str(beat)!r}, 'a').write('x'); time.sleep(0.05)"
    pretend(monkeypatch, f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\n"
                         "print('@@{\"doing\": \"Working\"}'); time.sleep(60)")
    vid, jid = start(app)
    while not beat.exists():
        time.sleep(0.05)
    with pytest.raises(Refused, match="running for this video"):
        app.blank_script(vid)
    app.jobs.stop(jid)
    assert finished(app, jid)["state"] == "stopped"
    time.sleep(0.3)
    size = beat.stat().st_size
    time.sleep(0.3)
    assert beat.stat().st_size == size


def test_one_at_a_time_and_a_waiting_one_can_be_dropped(app, monkeypatch):
    pretend(monkeypatch, "import time; time.sleep(60)")
    first, second = start(app)[1], start(app)[1]
    while app.jobs.get(first)["state"] != "running":
        time.sleep(0.02)
    assert app.jobs.get(second)["state"] == "waiting"
    assert app.jobs.stop(second)["state"] == "stopped"
    assert app.jobs.get(first)["state"] == "running"


def test_a_job_cut_off_by_closing_is_not_left_running(app):
    vid = video_with(app)["id"]
    path = videos.root() / vid / "jobs" / "j1.json"
    videos.write_json(path, {"id": "j1", "video": vid, "state": "running", "created_at": videos.now()})
    assert jobs.Jobs(owner=False).get("j1")["state"] == "running"        # only looking
    assert jobs.Jobs().get("j1")["state"] == "stopped"


# ── really making one ─────────────────────────────────────────────────────────

@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_free_draft_from_words_to_video(app):
    vid = app.paste_script(app.create({"brief": "x", "style": "split_listicle"})["id"],
                           "[Two tools] Two free tools.\n\nNumber one. This.\n\nNumber two. That.")["id"]
    for shot in range(3):
        app.set_shot(vid, shot, {"tool": "slide"})
    app.patch(vid, {"shots_ok": True, "settings": {"sound_design": False}})
    job = finished(app, app.run(vid, "pictures", {"provider": "local"})["id"], 120)
    assert job["state"] == "done", job["error"]
    job = finished(app, app.run(vid, "render", {"stand_in": True})["id"], 180)
    assert job["state"] == "done", job["error"]
    view = app.view(vid)
    take = view["takes"][0]
    assert take["stand_in"] and take["duration"] > 2 and view["next"] == "preview"      # a draft isn't the video
    assert (videos.get(vid).take_dir(1) / "final.mp4").is_file()


@pytest.mark.skipif(not (HAS_FFMPEG and HAS_DIRECTOR), reason="needs ffmpeg and ugc.director")
def test_animated_story_in_hindi_needs_no_filming(app):
    assert app.boot()["styles"][0]["id"] == "pictures"
    vid = video_with(app, HINDI, "pictures")["id"]
    for shot in range(3):
        app.set_shot(vid, shot, {"tool": "card"})
    app.patch(vid, {"shots_ok": True})
    job = finished(app, app.run(vid, "render", {})["id"], 240)
    assert job["state"] == "done", job["error"]
    view = app.view(vid)
    assert view["steps"]["preview"] == "done" and not view["takes"][0]["stand_in"]


@pytest.mark.skipif(not HAS_DIRECTOR, reason="needs ugc.director")
def test_a_failed_picture_never_moves_on_to_a_service_with_a_bill(app, monkeypatch):
    from ugc.director import render as drawer
    from ugc.director import tools

    plan_tool = next(n for n, t in tools.TOOLS.items() if t.cost == "plan")
    for name, tool in tools.TOOLS.items():
        if tool.cost != "free":                          # every service is ready
            monkeypatch.setitem(tools.TOOLS, name, dataclasses.replace(tool, check=lambda: None))
    tried = []

    def make(layer, *_a):
        tried.append(layer.tool)
        if layer.tool == "card":
            return worker.HINDI_FONT, True
        raise RuntimeError("out of quota")

    if not hasattr(drawer, "_make"):
        pytest.skip("this ugc.director doesn't swap services")
    monkeypatch.setattr(drawer, "_make", make)
    monkeypatch.setattr(worker, "use_font_for", lambda _text: None)
    monkeypatch.setattr(app, "tool_status", tools.tool_status)
    vid = video_with(app, HINDI, "pictures")["id"]
    app.set_shot(vid, 1, {"tool": plan_tool})
    assert app.quote(vid, "pictures", {})["text"] == "On your plan"
    with pytest.raises(RuntimeError, match="Shot 2"):
        worker.pictures(videos.get(vid), {})
    assert set(tried) == {plan_tool, "card"} and videos.pictures(videos.get(vid)) == {}


def test_animated_story_is_only_offered_when_it_can_be_made(app, monkeypatch):
    monkeypatch.setattr(director, "available", lambda: False)
    assert "pictures" not in [s["id"] for s in app.boot()["styles"]]
    view = video_with(app, style="pictures")                 # made earlier, with the director there
    assert view["style"] == "talking_head" and view["shots"]


def test_hindi_gets_a_font_with_hindi_letters(monkeypatch):
    from ugc.editor import render
    from ugc.visuals import images

    for module in [m for n, m in sys.modules.items() if n.startswith("ugc.") and hasattr(m, "find_font")]:
        monkeypatch.setattr(module, "find_font", module.find_font)
    worker.use_font_for("plain words")
    before = render.find_font()
    worker.use_font_for(HINDI)
    assert render.find_font() == worker.HINDI_FONT != before
    assert getattr(images, "find_font", render.find_font)() == worker.HINDI_FONT


def test_the_interface_is_in_english():
    static = Path(worker.__file__).with_name("static")
    for page in [*static.glob("*.js"), *static.glob("*.html")]:
        found = [c for c in page.read_text(encoding="utf-8") if "\u0590" <= c <= "\u0fff"]
        assert not found, page.name


# ── the command line ──────────────────────────────────────────────────────────

def test_help_groups_every_command_under_a_heading():
    out = CliRunner().invoke(cli, ["--help"], env={"COLUMNS": "160"}).output
    order = [out.index(h) for h in ("Start here", "One step at a time", "Look things up", "Automatic pipeline")]
    assert order == sorted(order)
    for name in ("app", "new", "next", "videos", "status", "edit", "visuals", "run"):
        assert name in out


def test_new_and_videos_share_the_apps_videos(tmp_path):
    words = tmp_path / "words.txt"
    words.write_text(HINDI, encoding="utf-8")
    run = CliRunner()
    made = run.invoke(cli, ["new", "रात की ट्रेन", "--script", str(words)])
    assert made.exit_code == 0, made.output
    assert videos.list_all()[0].brief == "रात की ट्रेन"
    listed = run.invoke(cli, ["videos"], env={"COLUMNS": "160"})
    assert "look over the shots" in listed.output
    assert run.invoke(cli, ["next", "nope"]).exit_code == 1


def test_next_asks_before_spending(monkeypatch):
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: rows(claude=True, ffmpeg=True))
    monkeypatch.setattr(jobs.Jobs, "start", lambda *_a: pytest.fail("it started without a yes"))
    run = CliRunner()
    run.invoke(cli, ["new", "free tools"])
    res = run.invoke(cli, ["next"], input="n\n")
    assert "This costs about ₹" in res.output and res.exit_code == 0


# ── words ─────────────────────────────────────────────────────────────────────

def test_plain_words_for_rules_and_choices():
    from ugc.quality import BY_ID

    assert set(plain.FIXES) <= set(BY_ID)
    assert plain.words("Beats [1, 3]: no b-roll notes") == "Shots 1, 3: no picture notes"
    assert {k for k, _n in plan.KIND_NAMES.items()} == {k.value for k in videos.BeatKind}
