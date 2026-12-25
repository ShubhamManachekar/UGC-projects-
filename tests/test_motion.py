"""Motion scenes drawn in code (Three.js and Manim): the model, the script gate, rendering, b-roll."""
from pathlib import Path

import pytest

from ugc.direction.validate import validate_script
from ugc.direction.writer import load_outline
from ugc.motion import MANIM_KINDS, THREE_KINDS, MotionScene, availability, render_motion
from ugc.quality import check_delivery

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"
READY = availability()


def test_kinds_and_unknown_scene():
    assert MotionScene(renderer="three", kind="windows").kinds() == THREE_KINDS
    assert MotionScene(renderer="manim", kind="counter").kinds() == MANIM_KINDS
    with pytest.raises(ValueError, match="has no scene"):
        render_motion(MotionScene(renderer="manim", kind="windows"), "/tmp/x.mp4")
    with pytest.raises(ValueError):
        MotionScene(renderer="blender", kind="x")


def test_gate_checks_motion_beats():
    s = load_outline(EXAMPLE)
    b = s.beats[1]
    b.visual, b.claim, b.visual_proof = "motion", "it saves time", "a counter to 40 hours"
    msgs = [p.message for p in validate_script(s) if p.level == "error"]
    assert any("needs a scene" in m for m in msgs)
    b.motion = MotionScene(renderer="three", kind="counter")
    msgs = [p.message for p in validate_script(s) if p.level == "error"]
    assert any("three has no scene 'counter'" in m for m in msgs)
    b.motion = MotionScene(renderer="manim", kind="counter", title="Hours saved", values=[40])
    assert [p for p in validate_script(s) if p.level == "error"] == []
    # Motion is free, so it doesn't count against the AI-visual budget.
    assert all("AI pictures" not in p.message for p in validate_script(s))


@pytest.mark.skipif(READY["three"] is not None, reason=str(READY["three"]))
@pytest.mark.parametrize("kind", THREE_KINDS)
def test_three_scenes_render(tmp_path, kind):
    out = render_motion(MotionScene(renderer="three", kind=kind, title="Test", values=[3, 5, 2],
                                    duration_sec=1.0), tmp_path / f"{kind}.mp4")
    assert check_delivery(out, target_sec=1.0)[0].status == "pass"


@pytest.mark.skipif(READY["three"] is not None, reason=str(READY["three"]))
def test_a_hindi_title_is_drawn_with_a_font_that_has_the_letters(tmp_path, monkeypatch):
    from ugc.motion import three

    seen = []
    real = three.media.run_ffmpeg
    monkeypatch.setattr(three.media, "run_ffmpeg", lambda args, **kw: seen.append(args) or real(args, **kw))
    out = render_motion(MotionScene(renderer="three", kind="windows", title="ट्रेन के लिए", subtitle="3:33",
                                    duration_sec=1.0), tmp_path / "hindi.mp4")
    words = seen[0][seen[0].index("-vf") + 1]
    assert words.count("fontfile=font.ttf") == 2
    assert check_delivery(out, target_sec=1.0)[0].status == "pass"


@pytest.mark.skipif(READY["manim"] is not None, reason=str(READY["manim"]))
@pytest.mark.parametrize("kind", MANIM_KINDS)
def test_manim_scenes_render(tmp_path, kind):
    out = render_motion(MotionScene(renderer="manim", kind=kind, title="Test", values=[3, 5, 2],
                                    labels=["A", "B", "C"], duration_sec=3.0, width=540, height=960),
                        tmp_path / f"{kind}.mp4")
    assert check_delivery(out, target_sec=3.0, size=(540, 960))[0].status == "pass"


@pytest.mark.skipif(READY["three"] is not None, reason=str(READY["three"]))
def test_broll_renders_motion_beats(tmp_path):
    from ugc.visuals.broll import fill_broll

    s = load_outline(EXAMPLE)
    for b in s.beats:
        b.visual = "face"
    b = s.beats[1]
    b.visual, b.claim, b.visual_proof = "motion", "x", "y"
    b.motion = MotionScene(renderer="three", kind="bars", title="Views", values=[2, 4, 3],
                           duration_sec=1.0)
    res = fill_broll(s, tmp_path)
    beat, path, used = res.made[0]
    assert (beat, used) == (2, "motion:three") and path.endswith(".mp4")
    assert check_delivery(path, size=(1280, 720))[0].status == "pass"
