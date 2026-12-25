"""Kinetic lyric music video: every word lands on a beat, the camera never stops moving.

Idea from a reference reel (a lyric video built by Claude agents). This version is free and
local: beats come from the track, words pop in one per beat, the background is a drifting,
rotating grid that pulses on every beat, and each lyric line gets its own colour scene.

Music rule: only music you own or that is free-licensed. `license` must be one of
own | cc0 | public-domain | cc-by | cc-by-sa, and CC BY / BY-SA need a credit line, which is
burned into the video and returned for the caption. Anything else is refused.
"""
from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import media
from .beats import detect_beats
from .fonts import font_for_text

W, H, FPS = 1080, 1920, 30
ALLOWED_LICENSES = {"own", "cc0", "public-domain", "cc-by", "cc-by-sa"}
NEEDS_CREDIT = {"cc-by", "cc-by-sa"}
TINT_ALPHA = 0.62
PALETTES = {
    "neon": [("0x4a0d6e", "0xff2e88"), ("0x0a4a8a", "0x29d3ff"), ("0x7a3300", "0xffd000")],
    "rose": [("0x8a1446", "0xffd1e0"), ("0x5c0a2a", "0xff7ab0"), ("0xb01e5a", "0xffffff")],
    "mono": [("0x0d0d0d", "0xffffff"), ("0x161616", "0xffd400"), ("0x0d0d0d", "0x7cf7c5")],
}
_LRC = re.compile(r"^\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)$")


class LicenseError(ValueError):
    pass


@dataclass
class Line:
    words: list[str]
    at: float | None = None          # from an LRC timestamp, seconds


@dataclass
class WordCue:
    word: str
    start: float
    end: float
    line: int
    index: int                       # position in its line


@dataclass
class LyricResult:
    video: Path
    bpm: float
    cues: list[WordCue]
    credit: str = ""
    notes: list[str] = field(default_factory=list)
    quality: object | None = None    # ugc.quality.QualityReport


def check_license(license: str, credit: str) -> str:
    lic = (license or "").strip().lower()
    if lic not in ALLOWED_LICENSES:
        raise LicenseError(
            f"Music licence {license!r} isn't allowed. Use music you own or free-licensed music: "
            + ", ".join(sorted(ALLOWED_LICENSES)) + ".")
    if lic in NEEDS_CREDIT and not credit.strip():
        raise LicenseError(f"{lic.upper()} music needs a credit line (title, artist, licence, link).")
    return lic


def parse_lyrics(text: str) -> list[Line]:
    """Plain lines (one word per beat) or LRC lines like `[00:12.50] words here`."""
    lines = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        m = _LRC.match(raw)
        if m:
            words = m.group(3).split()
            if words:
                lines.append(Line(words, int(m.group(1)) * 60 + float(m.group(2))))
        elif not raw.startswith("["):
            lines.append(Line(raw.split()))
    return lines


def plan_words(lines: list[Line], beats: list[float], *, lead_in: int = 4, rest: int = 1,
               end: float | None = None) -> list[WordCue]:
    """Put each word on a beat. Plain lyrics: start after `lead_in` beats, `rest` beats between
    lines. LRC lyrics: each line starts on the beat nearest its timestamp."""
    if not beats:
        raise ValueError("No beats found in the track.")
    step = (beats[-1] - beats[0]) / max(1, len(beats) - 1) if len(beats) > 1 else 0.5
    grid = list(beats)
    while end and grid[-1] + step < end + 8 * step:     # extend the grid past the track's end
        grid.append(round(grid[-1] + step, 3))
    cues: list[WordCue] = []
    b = lead_in
    for li, line in enumerate(lines):
        if line.at is not None:
            b = max(b, min(range(len(grid)), key=lambda k: abs(grid[k] - line.at)))
        for wi, word in enumerate(line.words):
            if b + 1 >= len(grid):
                return _close(cues, end)
            cues.append(WordCue(word, grid[b], grid[b + 1], li, wi))
            b += 1
        b += rest
    return _close(cues, end)


def _close(cues: list[WordCue], end: float | None) -> list[WordCue]:
    if end is not None:
        cues = [c for c in cues if c.start < end]
        if cues:
            cues[-1].end = min(max(cues[-1].end, cues[-1].start + 0.5), end)
    return cues


def _background_filters(cues: list[WordCue], dur: float, colors: list[tuple[str, str]],
                        period: float, phase: float) -> list[str]:
    """A big grid that slowly rotates and drifts (the camera), pulsing on each beat."""
    bw, bh = 2000, 3000           # big enough that the rotation never shows a corner
    bg = [f"color=c=black:s={bw}x{bh}:r={FPS}:d={dur}",
          "drawgrid=w=120:h=120:t=4:color=white@0.30",
          f"rotate=a='0.06*sin(2*PI*t/7)':ow={bw}:oh={bh}:c=black",
          (f"crop={W + 160}:{H + 160}:x='{(bw - W - 160) // 2}+170*sin(2*PI*t/9)':"
          f"y='{(bh - H - 160) // 2}+220*sin(2*PI*t/11)'"),
          f"scale={W}:{H}"]
    # Per-line colour scene: a tinted wash over the grid.
    lines = sorted({c.line for c in cues})
    for li in lines:
        lc = [c for c in cues if c.line == li]
        a = 0.0 if li == lines[0] else lc[0].start
        b_ = dur if li == lines[-1] else next(c for c in cues if c.line == li + 1).start
        tint, _ = colors[li % len(colors)]
        bg.append(f"drawbox=x=0:y=0:w=iw:h=ih:color={tint}@{TINT_ALPHA}:t=fill:enable='between(t,{a:.3f},{b_:.3f})'")
    # Beat pulse: a quick white flash that decays.
    bg.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.10:t=fill:"
              f"enable='lt(mod(t-{phase:.3f},{period:.4f}),0.06)'")
    bg.append("vignette=PI/6")
    return bg


def _text_filters(cues: list[WordCue], dur: float, colors: list[tuple[str, str]], period: float,
                  work: Path, *, title: str, credit: str, show_credit: bool) -> list[str]:
    """Title, one big word per beat with its line so far under it, and the music credit."""
    txt = []
    if title:
        (work / "title.txt").write_text(title.upper(), encoding="utf-8")
        t_end = cues[0].start
        txt.append(f"drawtext=fontfile=font.ttf:textfile=title.txt:expansion=none:fontcolor=white:"
                   f"fontsize=110:x=(w-text_w)/2:y=(h-text_h)/2:"
                   f"alpha='min(1,t/0.4)*min(1,max(0,({t_end:.3f}-t)/0.3))':enable='lt(t,{t_end:.3f})'")
    for k, c in enumerate(cues):
        _, accent = colors[c.line % len(colors)]
        fname = f"w{k}.txt"
        (work / fname).write_text(c.word.upper(), encoding="utf-8")
        size = 230 if len(c.word) <= 5 else (180 if len(c.word) <= 8 else 140)
        s = c.start
        # Pop in big on the beat, settle; small bounce on y; alternate accent and white.
        col = accent if k % 2 == 0 else "white"
        txt.append(f"drawtext=fontfile=font.ttf:textfile={fname}:expansion=none:fontcolor={col}:"
                   f"fontsize='{size}*(1+0.55*exp(-14*max(0,t-{s:.3f})))':borderw=6:bordercolor=black@0.6:"
                   f"x=(w-text_w)/2:y='(h-text_h)/2-60*exp(-9*max(0,t-{s:.3f}))*cos(18*(t-{s:.3f}))':"
                   f"enable='between(t,{s:.3f},{c.end:.3f})'")
        # The line so far, small, under the big word.
        line_words = [x.word for x in cues if x.line == c.line and x.index <= c.index]
        pname = f"p{k}.txt"
        (work / pname).write_text(" ".join(line_words).upper(), encoding="utf-8")
        nxt = cues[k + 1].start if k + 1 < len(cues) else dur
        stop = nxt if k + 1 < len(cues) and cues[k + 1].line == c.line else min(dur, c.end + period)
        txt.append(f"drawtext=fontfile=font.ttf:textfile={pname}:expansion=none:fontcolor=white@0.85:"
                   f"fontsize=54:x=(w-text_w)/2:y=h*0.66:enable='between(t,{s:.3f},{stop:.3f})'")
    if show_credit:
        (work / "credit.txt").write_text(f"Music: {credit}", encoding="utf-8")
        txt.append("drawtext=fontfile=font.ttf:textfile=credit.txt:expansion=none:fontcolor=white@0.8:"
                   "fontsize=30:x=(w-text_w)/2:y=h-430")
    return txt


def render_lyric_video(audio: str | Path, lyrics: str, out_path: str | Path, *, license: str,
                       credit: str = "", title: str = "", palette: str = "neon",
                       bpm: float | None = None, start: float = 0.0,
                       duration: float | None = None, font: str | None = None,
                       keep_work: bool = False) -> LyricResult:
    lic = check_license(license, credit)
    audio = Path(audio)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    info = media.probe(audio)
    total = info.duration - start
    dur = round(min(total, duration) if duration else total, 3)
    if dur <= 1:
        raise ValueError(f"{audio} is too short.")
    tempo, beats = detect_beats(audio, bpm=bpm, start=start, duration=dur)
    cues = plan_words(parse_lyrics(lyrics), beats, end=dur)
    if not cues:
        raise ValueError("No lyrics to show.")
    period = 60 / tempo
    phase = beats[0] if beats else 0.0
    colors = PALETTES.get(palette, PALETTES["neon"])

    work = out.parent / f"_{out.stem}_work"
    work.mkdir(exist_ok=True)
    shutil.copy(font_for_text(lyrics + title, font), work / "font.ttf")

    bg = _background_filters(cues, dur, colors, period, phase)
    txt = _text_filters(cues, dur, colors, period, work, title=title, credit=credit,
                        show_credit=lic in NEEDS_CREDIT or bool(credit))
    graph = ",".join(bg) + "," + ",".join(txt) + "[v]"
    args = ["-y", "-ss", f"{start}", "-t", f"{dur}", "-i", str(audio.resolve()),
            "-filter_complex", f"{graph};[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]",
            "-map", "[v]", "-map", "[a]", "-t", f"{dur}", "-r", str(FPS), "-c:v", "libx264",
            "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(out.resolve())]
    media.run_ffmpeg(args, cwd=work, tail_lines=15)
    media.match_loudness(out, -14.0)
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    quality = lyric_quality(cues, beats, dur, colors, out, lic, credit)
    notes = [f"{tempo:.0f} BPM, {len(cues)} words on beats, {dur:.1f}s", quality.summary()]
    return LyricResult(video=out, bpm=tempo, cues=cues, credit=credit, notes=notes, quality=quality)


def scene_background(tint: str, alpha: float = TINT_ALPHA) -> str:
    """The colour a viewer sees: the tint washed over the near-black grid."""
    h = tint.lower().replace("0x", "")
    return "0x" + "".join(f"{round(int(h[i:i + 2], 16) * alpha):02x}" for i in (0, 2, 4))


def lyric_quality(cues, beats, dur, colors, video, lic, credit):
    """Measured house rules for a lyric video (docs/quality-rules.md)."""
    from ..quality import (
        Palette,
        check_delivery,
        check_music,
        check_opening,
        check_render,
        check_style,
        check_timeline,
        report,
    )
    from ..studio.inspect import check_audio, check_frames

    style = []
    for tint, accent in colors:
        style += check_style(Palette(scene_background(tint), ["0xffffff"], [accent]),
                             safe_top=int(H / 2 - 200), safe_bottom=430)
    worst = {r.id: r for r in style if r.status == "fail"}
    style = [worst.get(r.id, r) for r in style[:3]]
    starts = [c.start for c in cues]
    timeline = [r for r in check_timeline(starts, dur, beats=beats, fps=FPS) if r.id != "Q7"]
    return report(timeline, style, check_render(check_frames(video), check_audio(video)),
                  check_opening(video), check_delivery(video), check_music(lic, credit))
