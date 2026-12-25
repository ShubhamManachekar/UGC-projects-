"""The director's shot plan: tool choice with fallbacks, camera moves that really render,
transitions, beat snapping, rules Q36/Q37, and the crew (with stand-in command-line tools)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ugc.direction.models import DirectedScript
from ugc.director import ShotPlan, plan_shots
from ugc.director.beatsync import on_beat_share, snap
from ugc.director.camera import camera_filter
from ugc.director.checks import check_plan
from ugc.director.crew import Crew, json_check
from ugc.director.plan import CAMERA_MOVES, Camera
from ugc.director.planner import enforce
from ugc.director.tools import TOOLS, resolve

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which("ffmpeg") is not None
READY = {n: None for n in TOOLS} | {"gemini_image": "no key", "openai_image": "no key",
                                    "omni_clip": "no key", "codex_image": "later",
                                    "antigravity_image": "later"}
NO_MOTION = READY | {"three": "no node", "manim": "no manim"}


def demo(picture: Path | None = None) -> DirectedScript:
    from ugc.direction.writer import load_outline

    s = load_outline(ROOT / "examples" / "director_demo.yaml")
    if picture:
        s.beats[2].broll = str(picture)
    return s


def by_tool(plan: ShotPlan) -> list[list[str]]:
    return [[layer.tool for layer in s.layers] for s in plan.shots]


def test_plan_mixes_tools_layers_and_moves(tmp_path):
    pic = tmp_path / "scene.png"
    pic.write_bytes(b"x")
    plan = plan_shots(demo(pic), status=READY)
    tools = by_tool(plan)
    assert tools[0] == ["three"]                      # hook: a 3D scene
    assert tools[2] == ["picture", "manim"]           # your picture with a counter layered on it
    assert plan.shots[2].camera.move == "parallax"
    assert {s.transition for s in plan.shots} >= {"wipe", "light_sweep", "cut"}
    assert [s.step for s in plan.shots if s.step] == ["01/03", "02/03", "03/03"]
    assert len({s.camera.move for s in plan.shots}) >= 4
    assert all(s.technique and s.technique_note for s in plan.shots)
    assert all(r.status != "fail" for r in check_plan(plan))
    assert plan.shots[0].start == 0 and plan.shots[-1].end == pytest.approx(demo().est_duration())


def test_plan_falls_back_when_tools_are_missing():
    plan = plan_shots(demo(), status=NO_MOTION)
    assert all(t == ["card"] for t in by_tool(plan))
    assert plan.shots[0].fallback_from == "three"
    assert any("three unavailable" in n for n in plan.notes)


def test_enforce_swaps_unavailable_tools_and_keeps_order():
    plan = plan_shots(demo(), status=READY)
    plan.shots[1].layers[0].tool = "gemini_image"
    plan.shots[3].layers[0].tool = "codex_image"
    fixed = enforce(plan, READY)
    assert fixed.shots[1].base.tool == "card" and fixed.shots[1].fallback_from == "gemini_image"
    assert fixed.shots[3].base.tool == "card"
    assert any("codex_image unavailable" in n for n in fixed.notes)


def test_resolve_walks_the_chain():
    st = READY | {"gemini_image": None}
    assert resolve("omni_clip", st) == ("gemini_image", "omni_clip unavailable (no key)")
    assert resolve("speaker", READY)[0] == "card"            # no footage given
    assert resolve("speaker", READY, has_source=True) == ("speaker", "")


def test_snap_moves_cuts_onto_beats():
    beats = [i * 0.5 for i in range(40)]
    cuts = snap([2.4, 4.9, 5.2, 9.71], beats)
    assert cuts[:2] == [2.5, 5.0]
    assert cuts[2] == 6.0                                    # next beat far enough from 5.0
    assert on_beat_share(cuts, beats) == 1.0


def test_plan_snaps_to_given_beats():
    plan = plan_shots(demo(), status=READY, beats=[i * 0.5 for i in range(60)])
    assert on_beat_share(plan.cuts(), plan.beats) == 1.0


def test_plan_json_round_trip_and_schema(tmp_path):
    plan = plan_shots(demo(), status=READY)
    back = ShotPlan.load(plan.save(tmp_path / "p.json"))
    assert back == plan
    schema = ShotPlan.json_schema_text()
    for word in ("camera", "transition", "technique", "worker", "fallback_from"):
        assert word in schema


def test_schema_doc_matches_code():
    doc = (ROOT / "docs" / "shot-plan.schema.json").read_text(encoding="utf-8")
    assert doc.strip() == ShotPlan.json_schema_text().strip(), "regenerate docs/shot-plan.schema.json"


def test_rules_q36_q37_fail_when_they_should():
    plan = plan_shots(demo(), status=READY)
    for s in plan.shots[:3]:
        s.camera = Camera(move="pan_left")
    plan.shots[4].technique = "Cinematic shot"
    res = {r.id: r for r in check_plan(plan)}
    assert res["Q37"].status == "fail" and "three times" in res["Q37"].detail
    assert res["Q36"].status == "fail"


def test_card_words_survive_the_strongest_move():
    from ugc.director.cards import layout, safe_fit

    for s in (0.0, 0.12, 0.3):
        f = safe_fit(s)
        z = 1 + s
        assert z * (1 + f) / 2 <= 1.0                      # still inside after zoom and full pan
        lines, size = layout("Now it moves for everyone", 1080, fit=f)
        assert max(len(x) for x in lines) * 0.56 * size <= 1080 * f + 1


def test_camera_rejects_backwards_timing():
    with pytest.raises(ValueError):
        Camera(move="push_in", start=0.8, end=0.2)


def _frames(tmp: Path, move: str) -> tuple[bytes, bytes]:
    cam = Camera(move=move, strength=0.2)
    vf = camera_filter(cam, 1.0, 90, 160)
    out = tmp / f"{move}.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=180x320:r=10:d=1", "-vf", f"{vf},format=rgb24", "-f", "rawvideo",
                    str(out)], check=True)
    data = out.read_bytes()
    size = 90 * 160 * 3
    assert len(data) == size * 10
    return data[:size], data[-size:]


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
@pytest.mark.parametrize("move", CAMERA_MOVES)
def test_every_camera_move_renders(tmp_path, move):
    _frames(tmp_path, move)
    if move != "static":
        # testsrc2 animates too, so compare against a still: render the move on a single frame.
        vf = camera_filter(Camera(move=move, strength=0.2), 1.0, 90, 160)
        out = tmp_path / "still.rgb"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc=s=180x320:r=10:d=1", "-vf",
                        f"trim=end_frame=1,loop=9:1:0,setpts=N/10/TB,{vf},format=rgb24",
                        "-f", "rawvideo", str(out)], check=True)
        data, size = out.read_bytes(), 90 * 160 * 3
        assert data[:size] != data[-size:], f"{move} did not move the frame"


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
@pytest.mark.parametrize("kind", ["wipe", "light_sweep", "whip", "fade"])
def test_transitions_render(tmp_path, kind):
    from ugc.director.render import transition_filter

    out = tmp_path / "t.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=64x64:r=10:d=1",
                    "-f", "lavfi", "-i", "color=blue:s=64x64:r=10:d=1", "-filter_complex",
                    (f"[0]format=yuv420p[a];[1]format=yuv420p[b];[a][b]"
                     f"{transition_filter(kind, 0.6)}:offset=0.2,format=rgb24"), "-f", "rawvideo", str(out)], check=True)
    data, size = out.read_bytes(), 64 * 64 * 3
    first, mid, last = data[:size], data[(len(data) // size // 2) * size:][:size], data[-size:]
    assert first[0] > 200 and last[2] > 200                 # starts red, ends blue
    assert mid not in (first, last)


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_render_plan_cards_only(tmp_path):
    from ugc.director import render_plan

    plan = plan_shots(demo(), status=NO_MOTION, width=180, height=320, fps=10)
    out = render_plan(plan, tmp_path / "p.mp4", status=NO_MOTION)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert float(probe.stdout) == pytest.approx(plan.duration, abs=0.25)
    assert out.with_suffix(".plan.json").is_file()


# ── the crew ───────────────────────────────────────────────────────────────────

class FakeRun:
    """Stands in for subprocess.run: answers as claude / codex / agy would."""

    def __init__(self, lead_says=("ok",), worker_text="A glass dome lit from below, teal rim light"):
        self.lead_says = list(lead_says)
        self.worker_text = worker_text
        self.seen: list[tuple[str, dict]] = []

    def __call__(self, cmd, **kw):
        if "status" in cmd or "--status" in cmd:             # "are you signed in?" yes
            return subprocess.CompletedProcess(cmd, 0, "", "")
        tool, prompt = Path(cmd[0]).stem, kw.get("input") or (cmd[2] if len(cmd) > 2 else "")
        self.seen.append((tool, {"model": cmd[cmd.index("--model") + 1] if "--model" in cmd else "",
                                 "env_key": "ANTHROPIC_API_KEY" in (kw.get("env") or {})}))
        if tool == "claude":
            if "lead a video crew" in prompt:
                verdict = self.lead_says.pop(0) if self.lead_says else "ok"
                text = json.dumps({"ok": verdict == "ok", "note": "" if verdict == "ok" else verdict})
            else:
                text = self.worker_text
            return subprocess.CompletedProcess(cmd, 0, json.dumps(
                {"type": "result", "is_error": False, "result": text, "total_cost_usd": 0.01}), "")
        if tool == "codex":
            Path(kw["cwd"], cmd[cmd.index("-o") + 1]).write_text(self.worker_text, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if tool == "agy":
            return subprocess.CompletedProcess(cmd, 0, json.dumps(
                {"status": "success", "response": self.worker_text}), "")
        raise AssertionError(cmd)


def crew(installed=("claude", "codex", "agy"), enabled=True, **fake) -> tuple[Crew, FakeRun]:
    run = FakeRun(**fake)
    cfg = {"enabled": enabled, "prefer": "signin", "timeout_sec": 5, "max_redos": 1,
           "claude_bin": "claude", "codex_bin": "codex", "agy_bin": "agy"}
    return Crew(cfg, which=lambda b: f"/bin/{b}.exe" if b in installed else None, run=run), run


def test_crew_routes_picture_prompt_to_gemini_and_lead_checks():
    c, run = crew()
    res = c.dispatch("picture_prompt", "Write a prompt for a temple on a cliff.")
    assert res.ok and res.worker == "gemini"
    assert [t for t, _ in run.seen] == ["agy", "claude"]     # gemini works, opus checks
    assert run.seen[1][1]["model"] == "opus"
    assert c.usage()["gemini"]["uses"].startswith("your Google AI plan")


def test_lead_sends_work_back_once():
    c, run = crew(lead_says=("name the light source",))
    res = c.dispatch("card_text", "Shorten: push the camera in on the point.")
    assert res.ok and res.worker == "haiku" and res.attempts == 2
    assert any("sent back" in line for line in res.log)
    assert [m["model"] for t, m in run.seen if t == "claude"] == ["haiku", "opus", "haiku", "opus"]


def test_crew_skips_missing_members_and_goes_on():
    c, _ = crew(installed=("claude",))
    res = c.dispatch("picture_prompt", "x")
    assert res.worker == "sonnet"
    assert any("gemini skipped: Google Antigravity is not installed" in line for line in res.log)
    assert any("chatgpt skipped: OpenAI Codex is not installed" in line for line in res.log)


def test_crew_that_is_switched_off_says_so():
    c, _ = crew(enabled=False)
    res = c.dispatch("script", "x")
    assert not res.ok and "no member could do it" in res.log[-1]
    assert "switched off" in c.status()["opus"]["why_not"]


def test_signin_drops_api_keys_from_claude_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    c, run = crew()
    c.dispatch("hashtags", "x", review=False)
    assert run.seen[0][1]["env_key"] is False


def test_json_check_and_lead_direct_fall_back(tmp_path):
    from ugc.director.lead import direct

    draft = plan_shots(demo(), status=READY)
    changed = draft.model_copy(deep=True)
    changed.shots[1].layers[0].tool = "gemini_image"         # not available: must fall back
    changed.shots[1].camera = Camera(move="orbit")
    c, _ = crew(worker_text=changed.model_dump_json())
    plan, _log = direct(demo(), c, status=READY)
    assert plan.shots[1].camera.move == "orbit"
    assert plan.shots[1].base.tool == "card" and plan.shots[1].fallback_from == "gemini_image"
    assert json_check(ShotPlan)("not json") is not None


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stand-ins")
def test_crew_runs_real_processes(tmp_path, monkeypatch):
    """End to end through subprocess with stand-in `claude` and `agy` executables."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text(
        "#!/usr/bin/env python3\nimport json,sys\nsys.stdin.read()\n"
        "print(json.dumps({'is_error':False,'result':json.dumps({'ok':True,'note':''})}))\n")
    (bin_dir / "agy").write_text(
        "#!/usr/bin/env python3\nimport json\nprint(json.dumps({'status':'success',"
        "'response':'Teal rim light on wet stone, 35mm'}))\n")
    for f in bin_dir.iterdir():
        f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    cfg = {"enabled": True, "prefer": "signin", "timeout_sec": 20, "max_redos": 0,
           "claude_bin": "claude", "codex_bin": "codex-missing", "agy_bin": "agy"}
    res = Crew(cfg).dispatch("picture_prompt", "temple")
    assert res.worker == "gemini" and "Teal rim light" in res.text


# ── pictures through a signed-in tool ─────────────────────────────────────────

@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_antigravity_picture_is_waited_for_and_fitted(tmp_path):
    """A stand-in `agy` saves a 756x1344 picture (what the PC test got); it comes back 1080x1920."""
    from ugc.director.signin_pictures import antigravity_picture

    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"], seen["cwd"], seen["timeout"] = cmd, kw["cwd"], kw["timeout"]
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=teal:s=756x1344:d=1", "-frames:v", "1",
                        str(Path(kw["cwd"]) / "picture.png")], check=True)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"status": "success"}), "")

    cfg = {"agy_bin": "agy", "picture_timeout_sec": 200, "agy_picture_args": []}
    out = antigravity_picture("a temple on a cliff at dawn", tmp_path / "pic", run=fake_run, cfg=cfg)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "1080,1920"
    assert seen["cmd"][:2] == ["agy", "-p"] and "--print-timeout" in seen["cmd"]
    assert seen["timeout"] >= 200                      # waits as long as agy is allowed to run
    assert Path(seen["cwd"]) != tmp_path               # runs in its own empty folder


def test_antigravity_picture_reports_no_file(tmp_path):
    from ugc.director.signin_pictures import SigninPictureError, antigravity_picture

    def fake_run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, "{}", "")

    with pytest.raises(SigninPictureError, match="without saving"):
        antigravity_picture("x", tmp_path / "p", run=fake_run, cfg={"agy_bin": "agy"})


def test_pictures_prefer_the_google_signin(monkeypatch):
    from ugc.director import planner

    beat = demo().beats[1].model_copy(update={"visual": "photo", "broll": "", "claim": "x",
                                               "visual_proof": "y"})
    assert planner.wanted_tool(beat, {})[0] == "antigravity_image"
    st = READY | {"antigravity_image": None}
    assert resolve("antigravity_image", st) == ("antigravity_image", "")
    assert resolve("gemini_image", st)[0] == "antigravity_image"     # no key: use the sign-in
    off = READY | {"antigravity_image": "off"}
    assert resolve("antigravity_image", off)[0] == "card"


# ── words on cards always fit ─────────────────────────────────────────────────

LONG_EN = ("the front layer slides faster than the one behind it, so a flat picture suddenly "
           "gets real depth and the eye stays with it")
HINDI = "आगे की परत पीछे वाली से तेज़ चलती है, इसलिए सपाट तस्वीर में गहराई आ जाती है"


@pytest.mark.parametrize("note", [LONG_EN, HINDI, ""])
@pytest.mark.parametrize("width,height", [(1080, 1920), (720, 1280)])
def test_technique_card_words_fit_the_box(note, width, height):
    from ugc.director.cards import SAFE_BOTTOM, technique_layout
    from ugc.director.fonts import text_width

    cl = technique_layout("Two-layer parallax with a very long technique name", note, "02/05",
                          width, height)
    assert cl.x >= 0 and cl.x + cl.w <= width
    for line in cl.lines:
        assert text_width(line.text, line.size) <= cl.inner_width() + 1
        assert cl.y <= line.y and line.y + line.size <= cl.y + cl.h
    assert cl.y + cl.h <= height * (1 - SAFE_BOTTOM) + 1


def test_card_avoids_a_diagram():
    from ugc.director.cards import technique_layout

    cl = technique_layout("Step diagram build", "each step appears in order", "", 1080, 1920,
                          avoid=(240, 690, 600, 730))
    assert cl.y + cl.h <= 690 or cl.y >= 690 + 730


def test_width_estimate_is_not_smaller_than_the_real_font():
    """Checks the estimate against the real fonts when Pillow is installed (it is optional)."""
    pil = pytest.importorskip("PIL.ImageFont")
    from ugc.director.fonts import font_for, text_width

    for text in (LONG_EN, "Gerstner waves turn a blue sheet into an ocean", HINDI):
        font = pil.truetype(str(font_for(text)), 40)
        assert text_width(text, 40) >= font.getlength(text) * 0.98, text


def test_headline_on_pictures_has_a_readable_plate():
    """Text over a picture sits on a dark plate. Worst case is a white picture behind the plate:
    the blended plate must still give the ink and the accent number enough contrast."""
    from ugc.director.render import PLATE, PLATE_ALPHA
    from ugc.quality.checks import contrast_ratio

    plate = int(PLATE, 0)
    rgb = [(plate >> s) & 255 for s in (16, 8, 0)]
    blended = "".join(f"{round(c * PLATE_ALPHA + 255 * (1 - PLATE_ALPHA)):02x}" for c in rgb)
    assert contrast_ratio("#f4f1ea", f"#{blended}") >= 4.5           # headline ink
    assert contrast_ratio("#ff5a36", f"#{blended}") >= 3.0           # large accent numbers


def test_move_follows_the_words_and_labels_follow_the_move():
    plan = plan_shots(demo(), status=READY)
    assert plan.shots[1].camera.move == "push_in"                    # "Push in on what matters"
    assert plan.shots[1].technique == "Slow push-in"
    plan.shots[1].camera = Camera(move="tilt_up")
    fixed = enforce(plan, READY)
    assert fixed.shots[1].technique == "Tilt reveal"


def test_parse_bbox():
    from ugc.director.render import parse_bbox

    line = "[Parsed_bbox_0] x1:453 x2:626 w:174 h:246 crop=174:246:453:837 drawbox=453:837:174:246"
    assert parse_bbox(line) == (453, 837, 174, 246)
    assert parse_bbox("nothing here") is None


# ── review fixes ──────────────────────────────────────────────────────────────

@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_card_prints_percent_signs_verbatim(tmp_path):
    from ugc.director.cards import title_card

    out = title_card("40% faster, 100% free", tmp_path / "c", 180, 320)
    assert out.is_file()


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_short_video_holds_its_last_frame(tmp_path):
    from ugc.director.plan import Layer, PlannedShot
    from ugc.director.render import render_shot

    clip = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=180x320:r=10:d=1",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    shot = PlannedShot(index=0, start=0, end=3, layers=[Layer(tool="picture", source=str(clip))],
                       camera=Camera(move="push_in"))
    plan = ShotPlan(width=180, height=320, fps=10, shots=[shot])
    out = render_shot(shot, plan, tmp_path, cards=False)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                            "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert float(probe.stdout) == pytest.approx(3.0, abs=0.15)


def test_picture_service_failure_falls_back_at_render(tmp_path, monkeypatch):
    from ugc.director import render, tools
    from ugc.director.plan import Layer, PlannedShot

    monkeypatch.setattr(tools, "tool_status", lambda: READY | {"antigravity_image": None})
    calls = []

    def fake_make(layer, shot, plan, work, tag, length):
        calls.append(layer.tool)
        if layer.tool != "card":
            raise RuntimeError("quota used up")
        return tmp_path / "card.png", True

    monkeypatch.setattr(render, "_make", fake_make)
    shot = PlannedShot(index=0, start=0, end=2, layers=[Layer(tool="antigravity_image", text="x")])
    plan = ShotPlan(shots=[shot])
    _, still = render.make_source(shot.layers[0], shot, plan, tmp_path, "s", 2.0)
    assert still and calls == ["antigravity_image", "card"]
    assert shot.fallback_from == "antigravity_image"
    assert any("failed at render" in n for n in plan.notes)


def test_crew_timeout_passes_the_job_on():
    c, run = crew()
    inner = run

    def slow_agy(cmd, **kw):
        if Path(cmd[0]).stem == "agy" and "--status" not in cmd:
            raise subprocess.TimeoutExpired(cmd, 5)
        return inner(cmd, **kw)

    c.run = slow_agy
    res = c.dispatch("picture_prompt", "temple")
    assert res.worker == "chatgpt"
    assert any("no answer within" in line for line in res.log)


@pytest.mark.parametrize("text,value", [("-40% churn", -40.0), ("\u22121,240 this month", -1240.0),
                                        ("Top-5 tips", 5.0), ("2 layers", 2.0), ("no number", None)])
def test_first_number_keeps_the_sign(text, value):
    from ugc.director.planner import first_number

    assert first_number(text) == value


def test_counter_keeps_the_claim_and_folders_cap_depth(tmp_path):
    from ugc.direction.models import Beat, BeatKind
    from ugc.director.planner import motion_for

    spec = motion_for("manim", Beat(kind=BeatKind.ITEM, vo="x", on_screen="40% faster"),
                      1080, 1920, 3.0)
    assert spec.kind == "counter" and spec.values == [40.0] and spec.labels == ["40% faster"]
    folder = tmp_path / "layers"
    folder.mkdir()
    for i in range(7):
        (folder / f"{i}_l.png").write_bytes(b"x")
    s = demo()
    s.beats[1].broll = str(folder)
    plan = plan_shots(s, status=READY)
    fg = [layer.depth for layer in plan.shots[1].layers if layer.role == "foreground"]
    assert len(fg) == 6 and max(fg) == 4.0


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_speaker_voice_survives_the_join(tmp_path):
    """Speaker shots keep their own sound, with music mixed under it."""
    from ugc.director import render_plan
    from ugc.director.plan import Layer, PlannedShot

    talk = tmp_path / "talk.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=180x320:r=10:d=4",
                    "-f", "lavfi", "-i", "sine=f=440:d=4", "-shortest", "-pix_fmt", "yuv420p",
                    str(talk)], check=True)
    shots = [PlannedShot(index=0, start=0, end=2, layers=[Layer(tool="speaker", source=str(talk))],
                         camera=Camera(move="handheld")),
             PlannedShot(index=1, start=2, end=4, layers=[Layer(tool="card", text="Two")])]
    plan = ShotPlan(width=180, height=320, fps=10, shots=shots)
    out = render_plan(plan, tmp_path / "v.mp4", status=NO_MOTION, cards=False)
    vol = subprocess.run(["ffmpeg", "-v", "info", "-t", "1.5", "-i", str(out), "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    assert "mean_volume" in vol and "-inf" not in vol.split("mean_volume")[1][:20]


def test_overlay_is_keyed_on_its_own_background():
    from ugc.director.plan import Layer
    from ugc.director.render import key_color
    from ugc.motion.models import MotionPalette, MotionScene

    green = MotionScene(renderer="manim", kind="counter", palette=MotionPalette(bg="#00ff00"))
    assert key_color(Layer(tool="manim", role="overlay", motion=green)) == "0x00ff00"
    assert key_color(Layer(tool="manim", role="overlay")) == "0x11131a"


def test_snap_stays_inside_the_video():
    starts = [0.5, 1.0, 1.5, 2.0]                      # five 0.5 s beats, 2.5 s in all
    cuts = snap(starts, [i * 0.5 for i in range(20)], end=2.5)
    assert cuts == sorted(cuts) and cuts[-1] < 2.5
    assert all(b - a > 0 for a, b in zip([0.0, *cuts], [*cuts, 2.5], strict=True))
    from ugc.direction.models import Beat
    s = DirectedScript(title="t", beats=[Beat(vo="x", duration_sec=0.5) for _ in range(5)])
    plan = plan_shots(s, status=NO_MOTION, beats=[i * 0.5 for i in range(20)])
    assert plan.duration == pytest.approx(2.5)


def test_fallback_scenes_invent_no_numbers():
    from ugc.director.planner import convert_scene
    from ugc.motion.models import MotionScene

    stage = MotionScene(renderer="three", kind="stage", title="Light sells the shot")
    m = convert_scene(stage, "manim")
    assert m.kind == "steps" and m.values == [] and m.labels == ["Light sells the shot"]
    bars = MotionScene(renderer="three", kind="bars", values=[2, 3, 5])
    assert convert_scene(bars, "manim").kind == "bars"
    one = MotionScene(renderer="three", kind="debris", values=[40])
    assert convert_scene(one, "manim").kind == "counter"
    plan = plan_shots(demo(), status=READY | {"three": "no node"})
    hook = plan.shots[0].base
    assert hook.tool == "manim" and hook.motion.kind == "steps" and not hook.motion.values


def test_stories_show_no_technique_labels(tmp_path):
    from ugc.director.render import _card_filters

    plan = plan_shots(demo(), status=READY, genre="story")
    assert plan.genre == "story" and not plan.shows_labels
    assert all(s.step == "" for s in plan.shots)
    res = {r.id: r for r in check_plan(plan)}
    assert res["Q36"].status == "skip"
    plan.shots[0].technique = ""                       # even with no names it does not fail
    assert {r.id: r for r in check_plan(plan)}["Q36"].status == "skip"
    assert _card_filters(plan.shots[1], plan, tmp_path, "s01") == []
    explainer = plan_shots(demo(), status=READY)
    explainer.shots[0].technique = ""
    assert {r.id: r for r in check_plan(explainer)}["Q36"].status == "fail"


@pytest.mark.skipif(not FFMPEG, reason="ffmpeg not installed")
def test_codex_picture_uses_the_signin_and_is_fitted(tmp_path, monkeypatch):
    """A stand-in `codex exec` saves a 941x1672 picture (what the PC test got)."""
    from ugc.director.signin_pictures import codex_picture

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(cmd=cmd, env=kw["env"], stdin=kw["input"])
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=navy:s=941x1672:d=1", "-frames:v", "1",
                        str(Path(kw["cwd"]) / "picture.png")], check=True)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    out = codex_picture("a lamp post at dusk", tmp_path / "pic", run=fake_run,
                        cfg={"codex_bin": "codex", "picture_timeout_sec": 200})
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True)
    assert probe.stdout.strip() == "1080,1920"
    assert seen["cmd"][:2] == ["codex", "exec"] and seen["cmd"][-1] == "-"
    assert "OPENAI_API_KEY" not in seen["env"]          # uses the ChatGPT sign-in, not the key
    assert "lamp post" in seen["stdin"]


def test_signin_picture_tools_fall_back_to_each_other():
    st = READY | {"antigravity_image": "off", "codex_image": None}
    assert resolve("antigravity_image", st)[0] == "codex_image"
    assert resolve("gemini_image", st)[0] == "codex_image"


# ── second automated review: timeline, sources, keyable 3D overlays ───────────

def test_lead_plan_with_gaps_or_new_length_is_refused():
    from ugc.director.lead import direct, timeline_problem

    draft = plan_shots(demo(), status=READY)
    gap = draft.model_copy(deep=True)
    gap.shots[1].start += 1.0                                    # a hole after shot 1
    assert "starts at" in timeline_problem(gap, draft)
    longer = draft.model_copy(deep=True)
    longer.shots[-1].end += 2.0
    assert "must run" in timeline_problem(longer, draft)
    assert timeline_problem(draft, draft) is None
    c, _ = crew(worker_text=gap.model_dump_json())
    plan, log = direct(demo(), c, status=READY)
    assert [(s.start, s.end) for s in plan.shots] == [(s.start, s.end) for s in draft.shots]
    assert any("timeline" in line for line in log)


def test_beat_source_reaches_the_plan_and_the_screen(tmp_path):
    from ugc.director.render import _source_filters

    script = demo()
    script.beats[2].source = "BenchmarkReport2026"
    plan = plan_shots(script, status=READY)
    shot = plan.shots[2]
    assert shot.source == "BenchmarkReport2026"
    story = plan.model_copy(update={"genre": "story"})
    filters = _source_filters(shot, story, tmp_path, "s2")       # shown in every genre
    assert any("drawtext" in f for f in filters)
    assert (tmp_path / "s2_src.txt").read_text(encoding="utf-8") == "Source: BenchmarkReport2026"
    bare = shot.model_copy(update={"source": ""})
    assert _source_filters(bare, plan, tmp_path, "s9") == []


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_keyed_three_overlay_keeps_a_flat_background(tmp_path):
    """A 3D scene used as a keyed overlay gets a plain palette.bg, not the lit sky."""
    js = ROOT / "src" / "ugc" / "motion" / "js"
    if not (js / "node_modules" / "three").is_dir():
        pytest.skip("three.js not installed")
    from ugc.motion.models import MotionScene

    out = {}
    for flat in (False, True):
        spec = MotionScene(renderer="three", kind="bars", width=270, height=480, fps=2, duration_sec=0.5,
                           values=[1, 2], labels=["a", "b"], flat_background=flat)
        work = tmp_path / str(flat)
        work.mkdir()
        payload = {"kind": spec.kind, "width": spec.width, "height": spec.height, "fps": spec.fps,
                   "duration": spec.duration_sec, "title": "", "subtitle": "",
                   "values": spec.values, "labels": spec.labels,
                   "palette": spec.palette.model_dump(), "flat_bg": flat}
        (work / "spec.json").write_text(json.dumps(payload), encoding="utf-8")
        subprocess.run(["node", str(js / "three_scene.mjs"), str(work / "spec.json"),
                        str(work / "frames")], cwd=js, check=True, capture_output=True)
        out[flat] = (work / "frames" / "f00000.svg").read_text(encoding="utf-8")
    assert 'fill="url(#sky)"' in out[False]
    assert 'fill="url(#sky)"' not in out[True]
    assert f'fill="{MotionScene(renderer="three", kind="bars").palette.bg}"' in out[True]
