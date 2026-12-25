"""Reel 18 (illusion of novelty): sourced proof and numbers, and the progress bar with flags."""
import shutil
from pathlib import Path

import pytest

from ugc.direction.models import BeatKind, shows_number
from ugc.direction.writer import load_outline
from ugc.editor import Style, edit, media
from ugc.editor.overlays import BAR_X, BAR_Y, progress_markers
from ugc.editor.timeline import BeatSpan, plan_beats
from ugc.quality import check_script

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.mark.parametrize(("text", "is_stat"), [
    ("3 FREE tools", False), ("Saves 40%", True), ("₹1,240 a month", True), ("1977", True),
    ("3x faster", True), ("OpenFilm", False), ("", False),
])
def test_shows_number(text, is_stat):
    assert shows_number(text) is is_stat


def test_proof_and_numbers_need_a_source():
    s = load_outline(EXAMPLE)
    assert {r.id: r.status for r in check_script(s)}["Q32"] == "skip"
    s.beats[2].kind = BeatKind.PROOF
    s.beats[3].on_screen = "Saves 40%"
    res = {r.id: r for r in check_script(s)}
    assert res["Q32"].status == "fail" and "[3, 4]" in res["Q32"].detail
    s.beats[2].source, s.beats[3].source = "IRS.gov", "Neuron, 2006"
    assert {r.id: r.status for r in check_script(s)}["Q32"] == "pass"


def test_source_becomes_the_on_screen_label():
    s = load_outline(EXAMPLE)
    s.beats[1].label, s.beats[1].source = "", "IRS.gov"
    spans = plan_beats(s, 12.0)
    assert spans[1].label == "Source: IRS.gov"


def test_progress_markers_flag_promised_beats():
    spans = [BeatSpan(0, 0, 2, kind="hook", headline="Old topic"),
             BeatSpan(1, 2, 5, kind="item", headline="Penalty is 5%"),
             BeatSpan(2, 5, 8, kind="proof"),
             BeatSpan(3, 8, 10, kind="cta")]
    assert progress_markers(spans, 10) == [(2, "NUMBER"), (5, "PROOF")]


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_progress_bar_fills_over_the_video(tmp_path):
    import subprocess

    raw = tmp_path / "raw.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=640x360:r=30:d=6",
                    "-f", "lavfi", "-i", "sine=f=220:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(raw)], check=True)
    s = load_outline(EXAMPLE)
    s.beats[2].kind, s.beats[2].source = BeatKind.PROOF, "IRS.gov"
    res = edit(raw, s, tmp_path / "out", style=Style(template=s.template, progress_bar=True),
               transcribe=False, cut_silence=False, openfilm=False)
    assert media.probe(res.video).height == 1920

    def filled(t: float) -> int:
        """How many pixels of the bar row are in the accent colour (yellow) at time t."""
        out = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", str(res.video), "-frames:v", "1",
                              "-vf", f"crop=840:4:{BAR_X}:{BAR_Y + 2},format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout
        px = [out[i:i + 3] for i in range(0, len(out), 3)]
        return sum(1 for p in px if p[0] > 180 and p[1] > 150 and p[2] < 90)

    early, late = filled(0.5), filled(res.duration - 0.3)
    assert late > early * 3 and late > 400
