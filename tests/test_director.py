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
        tool, prompt = Path(cmd[0]).name, kw.get("input") or (cmd[2] if len(cmd) > 2 else "")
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
            Path(cmd[cmd.index("-o") + 1]).write_text(self.worker_text, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if tool == "agy":
            return subprocess.CompletedProcess(cmd, 0, json.dumps(
                {"status": "success", "response": self.worker_text}), "")
        raise AssertionError(cmd)


def crew(installed=("claude", "codex", "agy"), enabled=True, **fake) -> tuple[Crew, FakeRun]:
    run = FakeRun(**fake)
    cfg = {"enabled": enabled, "prefer": "signin", "timeout_sec": 5, "max_redos": 1,
           "claude_bin": "claude", "codex_bin": "codex", "agy_bin": "agy"}
    return Crew(cfg, which=lambda b: f"/bin/{b}" if b in installed else None, run=run), run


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
    assert any("gemini skipped: agy not installed" in line for line in res.log)
    assert any("chatgpt skipped: codex not installed" in line for line in res.log)


def test_crew_is_off_by_default_and_says_so():
    c, _ = crew(enabled=False)
    res = c.dispatch("script", "x")
    assert not res.ok and "no member could do it" in res.log[-1]
    assert "sign-in crew is off" in c.status()["opus"]["why_not"]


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
