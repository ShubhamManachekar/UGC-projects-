"""Lyric music video: licence guard, lyric parsing, beat tracking and a short real render."""
import itertools
import shutil
import subprocess
from pathlib import Path

import pytest

from ugc.editor import media
from ugc.editor.beats import detect_beats
from ugc.editor.lyric_video import (
    LicenseError,
    Line,
    check_license,
    parse_lyrics,
    plan_words,
    render_lyric_video,
)

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def test_license_guard():
    assert check_license("own", "") == "own"
    assert check_license("CC0", "") == "cc0"
    with pytest.raises(LicenseError, match="credit"):
        check_license("cc-by", "")
    assert check_license("cc-by", "Song by Artist, CC BY 4.0") == "cc-by"
    for bad in ("", "copyrighted", "all-rights-reserved", "spotify"):
        with pytest.raises(LicenseError):
            check_license(bad, "credit")


def test_parse_plain_and_lrc():
    lines = parse_lyrics("# comment\nhello there world\n\n[00:04.50] second line\n[ar:Someone]\n")
    assert [ln.words for ln in lines] == [["hello", "there", "world"], ["second", "line"]]
    assert lines[0].at is None and lines[1].at == 4.5


def test_plan_words_one_per_beat_with_rests():
    beats = [i * 0.5 for i in range(40)]
    cues = plan_words([Line(["a", "b"]), Line(["c"])], beats, lead_in=2, rest=1)
    assert [(c.word, c.start) for c in cues] == [("a", 1.0), ("b", 1.5), ("c", 2.5)]
    assert all(c.end > c.start for c in cues)


def test_plan_words_follows_lrc_time():
    beats = [i * 0.5 for i in range(40)]
    cues = plan_words([Line(["x"]), Line(["late", "line"], at=6.1)], beats, lead_in=0)
    assert cues[1].start == 6.0 and cues[2].start == 6.5


def test_plan_words_stops_at_end():
    beats = [i * 0.5 for i in range(10)]
    cues = plan_words([Line(["w"] * 30)], beats, lead_in=0, end=4.0)
    assert cues and cues[-1].start < 4.0 and cues[-1].end <= 4.0


def _click_track(path: Path, bpm: int = 120, seconds: int = 8) -> Path:
    period = 60 / bpm
    expr = f"0.9*sin(2*PI*60*mod(t,{period}))*exp(-12*mod(t,{period}))"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"aevalsrc='{expr}':s=44100:d={seconds}", str(path)], check=True)
    return path


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_beat_tracking_on_click_track(tmp_path):
    bpm, beats = detect_beats(_click_track(tmp_path / "click.wav", 120))
    assert bpm == pytest.approx(120, abs=2)
    assert beats[0] < 0.05
    gaps = [b - a for a, b in itertools.pairwise(beats)]
    assert all(abs(g - 0.5) < 0.02 for g in gaps)


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_renders_vertical_lyric_video(tmp_path):
    track = _click_track(tmp_path / "beat.wav", 120, 5)
    res = render_lyric_video(track, "one two three four", tmp_path / "lyric.mp4", license="cc-by",
                             credit="Test beat, CC BY 4.0", title="Test", duration=4.0)
    info = media.probe(res.video)
    assert (info.width, info.height) == (1080, 1920) and info.has_audio
    assert info.duration == pytest.approx(4.0, abs=0.2)
    assert [c.word for c in res.cues] == ["one", "two", "three", "four"]
    assert not (tmp_path / "_lyric_work").exists()


def test_render_refuses_unlicensed_music(tmp_path):
    with pytest.raises(LicenseError):
        render_lyric_video(tmp_path / "missing.mp3", "x", tmp_path / "o.mp4", license="unknown")
