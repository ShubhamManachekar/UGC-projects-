"""Final assembly with burned-in captions, using real ffmpeg and a fixed transcript."""
import shutil

import pytest

from ugc.assembly import ffmpeg_assembler as fa
from ugc.editor import media

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def test_assemble_burns_captions_with_absolute_paths(tmp_path, monkeypatch):
    clip, voice = tmp_path / "clip.mp4", tmp_path / "voice.wav"
    media.run_ffmpeg(["-f", "lavfi", "-i", "color=black:s=320x568:d=1", str(clip)])
    media.run_ffmpeg(["-f", "lavfi", "-i", "sine=d=1", str(voice)])

    def fake_srt(_audio, work):
        srt = work / "_captions.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nHELLO\n\n", encoding="utf-8")
        return srt

    monkeypatch.setattr(fa, "_transcribe_to_srt", fake_srt)
    out = fa.assemble(clips=[clip], voiceover=voice, out_path=(tmp_path / "out" / "final.mp4"))
    info = media.probe(out)
    assert (info.width, info.height) == (1080, 1920)
    peak = media.run_ffmpeg(["-i", str(out), "-vf", "signalstats,metadata=print", "-an",
                             "-f", "null", "-"], tail_lines=1).stderr
    assert max(float(x.split("=")[1]) for x in peak.split() if "YMAX=" in x) > 100  # white text


def test_hindi_words_get_the_shipped_font(monkeypatch):
    from ugc.editor import fonts

    monkeypatch.setattr(fonts, "_fc_match", lambda _pattern: None)      # as on Windows
    assert fonts.HINDI_FONT.is_file()
    assert fonts.font_for_text("3 बजे की लोकल") == fonts.HINDI_FONT
    assert fonts.font_for_text("3 am train") == fonts.find_font()
