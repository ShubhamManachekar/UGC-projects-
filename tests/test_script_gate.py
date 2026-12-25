"""Script gate, AI-tell lint, post package, caption zones and the opening/letterbox checks."""
import shutil
import subprocess
from pathlib import Path

import pytest

from ugc.direction.humanize import find_tells
from ugc.direction.validate import validate_script
from ugc.direction.writer import load_outline
from ugc.editor.captions import pick_caption_zone
from ugc.editor.package import write_post_package
from ugc.quality import check_opening, check_script, check_voice_start

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def test_example_passes_the_gate():
    assert [p for p in validate_script(load_outline(EXAMPLE)) if p.level == "error"] == []


def test_visual_must_prove_a_claim_and_ai_visuals_are_rationed():
    s = load_outline(EXAMPLE)
    for b in s.beats:
        b.visual = "photo"
    msgs = [p.message for p in validate_script(s)]
    assert any("must prove something" in m for m in msgs)
    assert any("AI pictures or clips" in m for m in msgs)
    for b in s.beats:
        b.claim, b.visual_proof = "x", "y"
    res = {r.id: r.status for r in check_script(s)}
    assert res["Q23"] == "pass" and res["Q24"] == "fail"


def test_too_long_and_unsourced_numbers():
    s = load_outline(EXAMPLE)
    for b in s.beats:
        b.duration_sec = 20
    s.beats[1].on_screen = "Saves 87% of time"
    msgs = [p.message for p in validate_script(s, brief="free tools that replace paid apps")]
    assert any("limit is 90s" in m for m in msgs)
    assert any("isn't in the brief" in m for m in msgs)


def test_ai_tells():
    assert not find_tells("Number one. OpenFilm. Your coding agent edits the whole video for you.")
    tells = {t.kind for t in find_tells("Let's dive into the world of editing \u2014 it\u2019s fast \u2014 really. "
                                        "It's not just a tool, it's a revolution.")}
    assert {"stock phrase", "dashes", "not X but Y"} <= tells
    s = load_outline(EXAMPLE)
    s.caption = "Unlock the power of free tools."
    assert {r.id: r.status for r in check_script(s)}["Q25"] == "fail"


def test_post_package(tmp_path):
    s = load_outline(EXAMPLE)
    s.caption, s.hashtags = "Three free tools.", ["video", "#editing"]
    write_post_package(s, tmp_path, credit="Beat by Me, CC0")
    cap = (tmp_path / "caption.txt").read_text()
    assert "Music: Beat by Me, CC0" in cap and "#video #editing" in cap
    assert "TOOLS" in (tmp_path / "first_comment.txt").read_text()


def test_voice_start_rule():
    assert check_voice_start(0.3)[0].status == "pass"
    assert check_voice_start(1.2)[0].status == "fail"
    assert check_voice_start(None)[0].status == "skip"


def _video(path: Path, vf: str, seconds: int = 3) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=s=1080x1920:d={seconds}:r=30", "-vf", vf, "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return path


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_opening_and_letterbox(tmp_path):
    good = {r.id: r.status for r in check_opening(_video(tmp_path / "g.mp4", "null"))}
    assert good == {"Q21": "pass", "Q27": "pass"}
    boxed = _video(tmp_path / "b.mp4", "scale=1080:608,pad=1080:1920:0:656:black")
    assert {r.id: r.status for r in check_opening(boxed)}["Q27"] == "fail"
    black = _video(tmp_path / "k.mp4", "drawbox=c=black:t=fill:enable='lt(t,1)'")
    assert {r.id: r.status for r in check_opening(black)}["Q21"] == "fail"


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_caption_zone_avoids_busy_band(tmp_path):
    # Calm grey frame with a busy pattern only in the low band.
    v = _video(tmp_path / "z.mp4", "drawbox=c=gray:t=fill,drawgrid=w=12:h=12:t=2:c=white:"
                                   "enable=1,crop=1080:1920", 2)
    busy_low = tmp_path / "zl.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=2",
                    "-f", "lavfi", "-i", "testsrc2=s=1080x200:d=2", "-filter_complex",
                    "[0][1]overlay=0:1250", "-pix_fmt", "yuv420p", str(busy_low)], check=True)
    zone, scores = pick_caption_zone(busy_low, prefer=("low", "center"))
    assert zone == "center" and scores["low"] > scores["center"]
    zone_all, _ = pick_caption_zone(v, prefer=("low", "center"))
    assert zone_all is None                                   # everything busy: skip captions


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_delivered_as_asked(tmp_path):
    from ugc.quality import check_delivery

    v = _video(tmp_path / "d.mp4", "null", 3)
    assert check_delivery(v)[0].status == "pass"
    assert check_delivery(v, target_sec=3.0)[0].status == "pass"
    assert check_delivery(v, target_sec=15.0)[0].status == "fail"
    assert check_delivery(v, size=(1920, 1080))[0].status == "fail"
    (tmp_path / "bad.mp4").write_bytes(b"not a video")
    assert check_delivery(tmp_path / "bad.mp4")[0].status == "fail"
