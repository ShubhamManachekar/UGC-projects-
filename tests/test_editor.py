"""Editor: captions, silence cuts, beat planning, OpenFilm export, and a real ffmpeg render."""
import json
import shutil
import subprocess
from itertools import pairwise
from pathlib import Path

import pytest

from ugc.direction.writer import load_outline
from ugc.editor import Style, edit, media
from ugc.editor.captions import Word, estimate_words, group_words, write_ass, write_vtt
from ugc.editor.openfilm_export import export_openfilm
from ugc.editor.render import GRADES, check_grade
from ugc.editor.timeline import PUNCH_IN, plan_beats

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def test_parse_silences_and_keep_ranges():
    err = ("[silencedetect] silence_start: 1.5\n[silencedetect] silence_end: 2.7 | silence_duration: 1.2\n"
           "[silencedetect] silence_start: 8.9\n")
    sil = media.parse_silences(err, duration=10.0)
    assert sil == [(1.5, 2.7), (8.9, 10.0)]
    keep = media.keep_ranges(10.0, sil, pad=0.1)
    assert keep == [(0.0, 1.6), (2.6, 9.0)]


def test_parse_scene_times_and_lufs():
    err = "lavfi.scd.score: 30, lavfi.scd.time: 2.002\nlavfi.scd.time: 5.5\nlavfi.scd.time: 2.002"
    assert media.parse_scene_times(err) == [2.002, 5.5]
    assert media.parse_lufs("I:  -23.1 LUFS\n ... I:  -14.2 LUFS") == -14.2


def test_estimate_and_group_words():
    words = estimate_words("Number one. OpenFilm edits it", 0, 3)
    assert words[0].start == 0 and abs(words[-1].end - 3) < 1e-6
    groups = group_words(words, max_words=3)
    assert [w.text for w in groups[0]] == ["Number", "one."]     # breaks at sentence end


def test_plan_beats_with_transcript_follows_words():
    script = load_outline(EXAMPLE)
    words, t = [], 0.0
    for b in script.beats:
        for tok in b.vo.split():
            words.append(Word(tok, t, t + 0.3))
            t += 0.35
        t += 0.5
    spans = plan_beats(script, t, words)
    assert len(spans) == len(script.beats)
    assert spans[1].counter == "01/03" and spans[1].headline == "OpenFilm"
    assert spans[1].start < words[len(script.beats[0].vo.split())].start
    assert spans[-1].end == pytest.approx(t, abs=1e-3)
    assert spans[1].zoom == PUNCH_IN and spans[0].zoom == 1.0
    for a, b in pairwise(spans):
        assert a.end == b.start


def test_plan_beats_without_transcript_fills_duration():
    script = load_outline(EXAMPLE)
    spans = plan_beats(script, 20.0)
    assert spans[0].start == 0 and spans[-1].end == 20.0
    assert all(s.words for s in spans)


def test_ass_highlights_one_word_per_event(tmp_path):
    words = [Word("Hello", 0, .4), Word("big", .4, .8), Word("{world}", .8, 1.2)]
    text = write_ass(words, tmp_path / "c.ass").read_text()
    events = [ln for ln in text.splitlines() if ln.startswith("Dialogue:")]
    assert len(events) == 3
    assert "{world}" not in text and "(world)" in text      # braces can't break ASS tags
    assert events[1].count("\\c&H") == 1


def test_vtt_has_word_timestamps(tmp_path):
    words = [Word("a<b", 0, .5), Word("c", .5, 1.0)]
    text = write_vtt(words, tmp_path / "c.vtt").read_text()
    assert text.startswith("WEBVTT") and "::cue(:past)" in text
    assert "a&lt;b <00:00:00.500>c" in text


def test_unknown_grade_rejected():
    assert "golden_hour" in GRADES
    with pytest.raises(ValueError):
        check_grade("sepia-ish")


def test_openfilm_export_structure(tmp_path):
    script = load_outline(EXAMPLE)
    footage = tmp_path / "raw.mp4"
    footage.write_bytes(b"not really a video")
    spans = plan_beats(script, 10.0)
    words = [w for s in spans for w in s.words]
    film = export_openfilm(out_dir=tmp_path / "film", footage=footage, keep=[(0, 4), (5, 11)],
                           spans=spans, words=words, script=script, template=script.template)
    html = film.read_text()
    assert '<meta name="viewport" content="width=1080, height=1920">' in html
    assert 'src="assets/footage.mp4#t=0.000,4.000" at="0.000"' in html
    assert 'src="assets/footage.mp4#t=5.000,11.000" at="4.000"' in html
    assert '<track kind="captions" src="captions.vtt"' in html
    page = (tmp_path / "film" / "scenes" / "panel.html").read_text()
    assert "window.film" in page and '"counter": "01/03"' in page
    assert (tmp_path / "film" / "captions.vtt").exists()


def _make_footage(path: Path, seconds: int = 12) -> Path:
    # Test pattern with a tone that drops out for 1.2s every 4s (pauses to cut).
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=s=640x360:r=30:d={seconds}",
        "-f", "lavfi", "-i", f"sine=f=220:d={seconds}",
        "-af", "volume='if(lt(mod(t,4),2.8),1,0)':eval=frame",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
    ], check=True)
    return path


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
@pytest.mark.parametrize("template", ["split_listicle", "talking_head"])
def test_full_edit_renders_vertical_video(tmp_path, template):
    from ugc.direction.models import Template

    raw = _make_footage(tmp_path / "raw.mp4")
    script = load_outline(EXAMPLE)
    res = edit(raw, script, tmp_path / "out", style=Style(template=Template(template), grade="warm"),
               transcribe=False)
    info = media.probe(res.video)
    assert (info.width, info.height) == (1080, 1920)
    assert info.has_audio
    assert res.duration < 12 - 2          # pauses were cut
    assert abs(info.duration - res.duration) < 0.25
    assert res.captions_source == "estimated"
    assert (res.openfilm_dir / "film.html").exists()
    assert not (tmp_path / "out" / "_work").exists()
    lufs = media.integrated_loudness(res.video)
    assert lufs is not None and -17 < lufs < -11


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_analyze_reel_measures_cuts(tmp_path):
    from ugc.direction.breakdown import analyze_reel

    a = tmp_path / "a.mp4"
    b = tmp_path / "b.mp4"
    for p, src in [(a, "testsrc2"), (b, "smptebars")]:
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"{src}=s=540x960:r=30:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(p)],
                       check=True)
    lst = tmp_path / "l.txt"
    lst.write_text(f"file '{a}'\nfile '{b}'\nfile '{a}'\n")
    reel = tmp_path / "reel.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", str(reel)], check=True)
    bd = analyze_reel(reel, out_dir=tmp_path / "bd")
    assert bd.aspect == "9:16"
    assert len(bd.shots) == 3
    assert 2.5 < bd.avg_shot_sec < 3.5
    assert len(bd.keyframes) == 3
    saved = json.loads((tmp_path / "bd" / "breakdown.json").read_text())
    assert saved["cuts_per_min"] == bd.cuts_per_min
