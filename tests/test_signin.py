"""Your own Gemini, ChatGPT and Claude accounts: found, signed in or not, started, switched off.
Stand-in programs answer the way each tool documents. No real tool is asked anything."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ugc import config
from ugc.app import costs, director, plain, services
from ugc.app.api import App, Refused
from ugc.direction.models import Beat, BeatKind, DirectedScript
from ugc.director import crew, signin
from ugc.director.signin_pictures import antigravity_ready, codex_ready

ON = {"enabled": True, "agy_bin": "agy", "codex_bin": "codex", "claude_bin": "claude"}


@pytest.fixture(autouse=True)
def on(tmp_path, monkeypatch, no_real_signins):
    monkeypatch.setenv("UGC_WORKSPACE", str(tmp_path / "content"))
    monkeypatch.delenv("UGC_SIGNIN_CREW")
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(signin, "_usual_places", lambda _b: [])


def says(code=0, out="", err=""):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        return subprocess.CompletedProcess(cmd, code, out, err)

    run.calls = calls
    return run


def state(account, run, installed=True, cfg=ON):
    return signin.state(account, cfg, which=lambda b: f"/bin/{b}.exe" if installed else None, runner=run)


@pytest.fixture
def tools(tmp_path, monkeypatch):
    """Real programs called agy, codex and claude: `.cmd` files on Windows, as npm makes them.
    They are signed in when `<name>.in` exists; their sign-in makes that file."""
    folder = tmp_path / "bin with space"
    folder.mkdir()

    def make(name):
        body = folder / f"{name}.py"
        body.write_text(f"""import pathlib, sys, time
mark = pathlib.Path(r"{folder / name}.in")
sys.stdout.reconfigure(encoding="utf-8")
if "status" in sys.argv or "--status" in sys.argv:
    print("Signed in" if mark.exists() else "Not signed in")
    sys.exit(0 if mark.exists() else 1)
if "login" in sys.argv:
    mark.write_text("x")
elif "slow" in sys.argv:
    time.sleep(60)
else:
    print("हर रात", sys.stdin.read())
""", encoding="utf-8")
        if sys.platform == "win32":
            (folder / f"{name}.cmd").write_text(f'@"{sys.executable}" "{body}" %*\n', encoding="utf-8")
            (folder / name).write_text("#!/bin/sh\n")               # npm's Unix copy, which Windows can't run
        else:
            exe = folder / name
            exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{body}" "$@"\n', encoding="utf-8")
            exe.chmod(0o755)

    monkeypatch.setenv("PATH", str(folder))
    make.folder = folder
    return make


# ── finding the program ───────────────────────────────────────────────────────

def test_windows_starts_the_cmd_file_and_not_npms_unix_copy(tmp_path):
    for name in ("codex", "codex.cmd"):
        (tmp_path / name).write_text("")
    full = str(tmp_path / "codex.cmd")
    assert signin.find("codex", lambda _b: str(tmp_path / "codex"), windows=True) == full
    assert signin.find("codex", lambda _b: full, windows=True) == full
    (tmp_path / "codex.cmd").unlink()
    assert signin.find("codex", lambda _b: str(tmp_path / "codex"), windows=True) is None


def test_a_tool_installed_while_the_app_is_open_is_found(tmp_path, monkeypatch):
    exe = tmp_path / "agy.exe"
    exe.write_text("")
    monkeypatch.setattr(signin, "_usual_places", lambda _b: [str(tmp_path / "nothing.exe"), str(exe)])
    assert signin.find("agy", lambda _b: None, windows=True) == str(exe)


def test_the_crew_and_the_pictures_start_the_full_path(monkeypatch, tmp_path):
    run = says(out=json.dumps({"response": "teal light"}))
    c = crew.Crew({**crew.DEFAULTS}, which=lambda b: f"C:\\npm\\{b}.cmd", run=run)
    assert c.ask(crew.WORKERS["gemini"], "x").text == "teal light"
    c.ask(crew.WORKERS["chatgpt"], "a \"quoted\" & long prompt")
    assert {cmd[0] for cmd, _ in run.calls} == {"C:\\npm\\agy.cmd", "C:\\npm\\codex.cmd"}
    cmd, kw = run.calls[-1]
    assert kw["input"].startswith('a "quoted"') and not any("quoted" in part for part in cmd)   # not through cmd.exe


# ── signed in or not ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("account,asked", [("gemini", ["login", "--status"]), ("chatgpt", ["login", "status"]),
                                           ("claude", ["auth", "status"])])
def test_the_tool_itself_says_if_it_is_signed_in(account, asked, monkeypatch):
    for key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(key, "secret-key-value")
    yes = says(0, "Signed in")
    assert state(account, yes).ready
    cmd, kw = yes.calls[0]
    assert cmd[1:] == asked
    assert not set(signin.ACCOUNTS[account].drop) & set(kw["env"])       # a key can't answer for the sign-in
    signin.forget()
    assert state(account, says(1, "", "Not logged in")).state == "signed_out"
    signin.forget()
    assert state(account, says(), installed=False).state == "missing"


def test_a_tool_signed_in_with_a_key_is_not_used(monkeypatch):
    assert state("chatgpt", says(0, "", "Logged in using ChatGPT")).ready
    signin.forget()
    now = state("chatgpt", says(0, "", "Logged in using an API key - sk-proj-***abc"))
    assert now.state == "with_key" and "billed" in now.why and "sk-" not in now.why
    signin.forget()
    assert state("claude", says(0, '{"loggedIn": true, "authMethod": "claude.ai", "apiKeySource": null}')).ready
    signin.forget()
    assert state("claude", says(0, '{"loggedIn": true, "authMethod": "api_key"}')).state == "with_key"


def test_a_tool_that_hangs_or_breaks_is_not_called_signed_in():
    def hangs(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])

    def breaks(cmd, **_kw):
        raise OSError("bad image")

    assert state("gemini", hangs).state == "unclear"
    signin.forget()
    assert "didn't start" in state("gemini", breaks).why


def test_one_answer_serves_for_a_minute(monkeypatch):
    run = says()
    for _ in range(5):
        assert state("gemini", run).ready
    assert len(run.calls) == 1
    signin.forget("chatgpt")
    state("gemini", run)
    assert len(run.calls) == 1
    signin.forget("gemini")
    state("gemini", run)
    assert len(run.calls) == 2


# ── on by default, and the off switch ─────────────────────────────────────────

def test_on_by_default_and_off_wins_over_the_setting(monkeypatch):
    assert config.providers()["crew_signin"]["enabled"] is True and crew.settings()["enabled"] is True
    monkeypatch.setenv("UGC_SIGNIN_CREW", "1")
    signin.switch("gemini", False)
    assert state("gemini", says()).state == "off" and state("chatgpt", says()).ready
    c = crew.Crew(which=lambda b: f"/bin/{b}.exe", run=says())
    assert "switched Gemini off" in c.status()["gemini"]["why_not"] and c.status()["chatgpt"]["backend"] == "codex"
    signin.switch("gemini", True)
    assert state("gemini", says()).ready
    monkeypatch.setenv("UGC_SIGNIN_CREW", "0")
    assert signin.state("gemini", which=lambda b: f"/bin/{b}.exe", runner=says()).state == "off"


def test_a_broken_switch_file_switches_nothing_off(tmp_path):
    signin.switch("gemini", False)
    signin._switch_file().write_text("{broken")
    assert signin.switched_off() == set()


# ── with real processes ───────────────────────────────────────────────────────

def test_connect_starts_the_tools_own_sign_in(tools, monkeypatch):
    tools("codex")
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: director.signin_rows())
    app = App()
    row = next(s for s in app.services(fresh=True) if s["id"] == "signin:chatgpt")
    assert row["state"] == "needs_sign_in" and codex_ready() is not None
    assert app.connect("chatgpt")["waiting"]
    end = time.monotonic() + 15
    while not (now := app.connecting("chatgpt"))["ready"] and time.monotonic() < end:
        time.sleep(0.1)
    assert now == {"ready": True, "waiting": False, "why": ""}
    assert app.ready("signin:chatgpt") and codex_ready() is None
    assert next(s for s in app.use_account("chatgpt", False) if s["id"] == "signin:chatgpt")["state"] == "off"
    assert codex_ready() == "you switched ChatGPT off in the app"
    app.close()


def test_a_missing_tool_shows_its_one_install_command(tools, monkeypatch):
    found = {r["account"]: r for r in director.signin_rows()}
    assert {r["state"] for r in found.values()} == {"not_installed"}
    assert found["chatgpt"]["install"] == "npm install -g @openai/codex"
    monkeypatch.setattr(sys, "platform", "win32")
    assert signin.install_command("gemini") == "winget install -e --id Google.AntigravityCLI"
    monkeypatch.undo()
    with pytest.raises(Refused, match="didn't start"):
        App(owner=False).connect("gemini")
    with pytest.raises(Refused, match="Unknown"):
        App(owner=False).connect("../x")


def test_hindi_survives_and_a_stuck_tool_is_stopped_with_what_it_started(tools):
    tools("agy")
    path = signin.find("agy")
    assert signin.run([path, "-p"], input="लोकल").stdout.strip() == "हर रात लोकल"
    began = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        signin.run([path, "slow"], timeout=1)
    assert time.monotonic() - began < 15
    assert antigravity_ready() == "Google Antigravity isn't signed in"


def test_stopping_a_job_stops_the_tool_it_is_waiting_for(tools, tmp_path):
    from ugc.utils import kill_tree

    tools("codex")
    (tools.folder / "codex.py").write_text(
        f"import os, pathlib, time\npathlib.Path(r'{tmp_path / 'pid'}').write_text(str(os.getpid()))\n"
        f"time.sleep(4)\npathlib.Path(r'{tmp_path / 'still_here'}').write_text('x')\n")
    job = subprocess.Popen([sys.executable, "-c", "import sys; from ugc.director import signin; signin.run([sys.argv[1]])",
                            signin.find("codex")], start_new_session=sys.platform != "win32")
    end = time.monotonic() + 15
    while not (tmp_path / "pid").exists() and time.monotonic() < end:
        time.sleep(0.05)
    kill_tree(job)
    job.wait(10)
    time.sleep(4.5)
    assert (tmp_path / "pid").exists() and not (tmp_path / "still_here").exists()


def test_programs_next_to_python_are_on_the_path(monkeypatch):
    monkeypatch.setenv("PATH", "somewhere")
    config._own_programs_on_path()
    config._own_programs_on_path()
    assert os.environ["PATH"].split(os.pathsep) == ["somewhere", str(Path(sys.executable).parent)]


# ── pictures and prices ───────────────────────────────────────────────────────

def script():
    return DirectedScript(title="t", hook="h", cta="c", hashtags=["#a"], beats=[
        Beat(kind=BeatKind.ITEM, vo="one", visual="photo", broll="a cup"),
        Beat(kind=BeatKind.ITEM, vo="two", visual="clip", broll="a moving cup")])


def test_your_plan_never_adds_a_bill(tmp_path, monkeypatch):
    from ugc.visuals import broll

    quote = costs.pictures(script(), provider="gemini_signin", clips=True, have=set())
    assert not quote.paid and quote.plan and quote.high_usd == 0 and quote.text == "On your plan"
    assert costs.pictures(script(), provider="gemini", clips=False, have=set()).paid

    made = []

    def picture(prompt, out, *, provider, **_kw):
        made.append(provider)
        return out, provider

    monkeypatch.setattr(broll, "generate_image", picture)
    monkeypatch.setattr(broll, "omni_clip", lambda *_a, **_k: pytest.fail("a moving clip is billed"))
    broll.fill_broll(script(), tmp_path, provider="chatgpt_signin", clips=True)
    assert made == ["chatgpt_signin"] * 2


def test_the_off_switch_holds_for_plain_commands_too(tools, tmp_path, monkeypatch):
    from ugc.director import signin_pictures
    from ugc.visuals.images import generate_image

    tools("agy")
    (tools.folder / "agy.in").write_text("x")
    monkeypatch.setattr(signin_pictures, "antigravity_picture", lambda _p, out, **_k: out)
    assert generate_image("a cup", tmp_path / "a.png", provider="gemini_signin")[1] == "gemini_signin"
    signin.switch("gemini", False)
    with pytest.raises(RuntimeError, match="switched Gemini off"):
        generate_image("a cup", tmp_path / "a.png", provider="gemini_signin")


def test_a_used_up_plan_is_said_once_and_the_job_moves_on():
    def run(cmd, **_kw):
        if "status" in cmd or "--status" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if "claude" in cmd[0]:
            run.claude += 1
            return subprocess.CompletedProcess(cmd, 1, json.dumps(
                {"is_error": True, "result": "You've hit your session limit"}), "")
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"response": "done"}), "")

    run.claude = 0
    c = crew.Crew({**crew.DEFAULTS}, which=lambda b: f"/bin/{b}.exe" if b != "codex" else None, run=run)
    c.dispatch("script", "x", review=False)
    for _ in range(3):
        c.dispatch("card_text", "x", review=False)
    assert run.claude == 1
    assert "used up" in c.status()["opus"]["why_not"]


@pytest.mark.parametrize("error,what", [
    ("SigninPictureError: codex failed: You've hit your usage limit. Try again in 3 hours", "limit is used up"),
    ("SigninPictureError: agy failed: Error: not signed in. Run agy login", "isn't connected"),
    ("SigninPictureError: agy failed: RESOURCE_EXHAUSTED", "limit is used up")])
def test_sign_in_problems_are_said_in_plain_words(error, what):
    assert what in plain.explain(error)["what"]
