"""Render a directed edit with ffmpeg: jump cuts, split-screen panel, punch-ins, word captions,
colour grade, ducked music, sound effects and loudness to -14 LUFS. Free and local.

Passes (all in a scratch folder next to the output):
  A. cut  - drop silences from the speaker footage (jump cuts)
  B. edit - lay out beats, panel graphics, b-roll, captions, grade and the audio mix
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from ..direction.models import Template
from . import media
from .fonts import find_font
from .layout import BG, BROLL_H, BROLL_W, BROLL_Y, PANEL_H, H, W
from .overlays import between, broll_kind, panel_filters, progress_graph, progress_labels
from .timeline import BeatSpan

GRADES = {
    "none": "",
    "warm": "colorbalance=rs=.06:bs=-.06:rm=.04:bm=-.04,eq=saturation=1.08",
    "golden_hour": "colorbalance=rs=.10:gs=.03:bs=-.10:rh=.08:bh=-.06,"
                   "eq=contrast=1.05:saturation=1.12,vignette=PI/5",
    "cool": "colorbalance=rs=-.04:bs=.06,eq=saturation=1.02",
    "punchy": "eq=contrast=1.12:saturation=1.2,unsharp=5:5:0.6",
    "cinematic": "curves=preset=medium_contrast,colorbalance=rs=-.03:bs=.04:rh=.05:bh=-.04,"
                 "vignette=PI/4",
}


@dataclass
class Style:
    template: Template = Template.SPLIT_LISTICLE
    grade: str = "none"
    lut: str | None = None          # path to a .cube LUT (applied after the preset)
    music: str | None = None        # background bed, ducked under the voice
    music_volume: float = 0.22
    fps: int = 30
    font: str | None = None         # path to a .ttf/.otf; found automatically when None
    target_lufs: float = -14.0
    sound_design: bool = False      # synthesized whoosh/pop/ding on the beat starts (free)
    progress_bar: bool = False      # a bar that fills over the video, with markers for promised beats


# ── pass A: jump cuts ─────────────────────────────────────────────────────────

def cut_silences(src: Path, out: Path, keep: list[tuple[float, float]], fps: int = 30) -> Path:
    """Concatenate the kept ranges of `src` (video + audio) into `out`."""
    info = media.probe(src)
    if not keep:
        raise ValueError("Nothing to keep: the footage is all silence.")
    parts, labels = [], []
    for i, (a, b) in enumerate(keep):
        parts.append(f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS,fps={fps}[v{i}]")
        if info.has_audio:
            parts.append(f"[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[v{i}][a{i}]")
        else:
            labels.append(f"[v{i}]")
    a_flag = 1 if info.has_audio else 0
    parts.append("".join(labels) + f"concat=n={len(keep)}:v=1:a={a_flag}[v]" + ("[a]" if a_flag else ""))
    args = ["-i", str(src), "-filter_complex", ";".join(parts), "-map", "[v]"]
    if a_flag:
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", str(out)]
    media.run_ffmpeg(args)
    return out


# ── pass B: the edit ──────────────────────────────────────────────────────────

def check_grade(name: str) -> None:
    if name not in GRADES:
        raise ValueError(f"Unknown grade '{name}'. Choose from: {', '.join(GRADES)}")


@dataclass
class _Inputs:
    """ffmpeg's input arguments, and which input number each beat's b-roll and sound got."""
    args: list[str]
    broll: dict[int, int] = field(default_factory=dict)
    music: int | None = None
    sfx: dict[int, int] = field(default_factory=dict)


def _collect_inputs(speaker: Path, spans: list[BeatSpan], style: Style) -> _Inputs:
    split = style.template == Template.SPLIT_LISTICLE
    inputs = _Inputs(["-i", str(speaker.resolve())])
    n_in = 1
    for s in spans:
        kind = broll_kind(s.broll) if split else ""
        if kind == "image":
            inputs.args += ["-loop", "1", "-framerate", str(style.fps), "-t", f"{s.length:.3f}",
                            "-i", str(Path(s.broll).resolve())]
        elif kind == "video":
            inputs.args += ["-stream_loop", "-1", "-t", f"{s.length:.3f}", "-i", str(Path(s.broll).resolve())]
        else:
            continue
        inputs.broll[s.index] = n_in
        n_in += 1
    if style.music and Path(style.music).is_file():
        inputs.args += ["-stream_loop", "-1", "-i", str(Path(style.music).resolve())]
        inputs.music, n_in = n_in, n_in + 1
    for s in spans:
        if s.sfx and Path(s.sfx).is_file():
            inputs.args += ["-i", str(Path(s.sfx).resolve())]
            inputs.sfx[s.index], n_in = n_in, n_in + 1
    return inputs


def _video_graph(spans: list[BeatSpan], broll: dict[int, int], ass: Path | None, duration: float,
                 work: Path, style: Style) -> list[str]:
    """Speaker with punch-ins and grade, then b-roll, progress bar, panel and captions: [vout]."""
    split = style.template == Template.SPLIT_LISTICLE
    box_w, box_h = (W, H - PANEL_H) if split else (W, H)
    g: list[str] = []
    # Speaker, re-framed per beat (alternating punch-ins).
    g.append(f"[0:v]fps={style.fps},split={len(spans)}" + "".join(f"[sp{k}]" for k in range(len(spans))))
    for k, s in enumerate(spans):
        zw, zh = int(box_w * s.zoom) // 2 * 2, int(box_h * s.zoom) // 2 * 2
        g.append(f"[sp{k}]trim=start={s.start:.3f}:end={s.end:.3f},setpts=PTS-STARTPTS,"
                 f"scale={zw}:{zh}:force_original_aspect_ratio=increase,crop={box_w}:{box_h},"
                 f"setsar=1[seg{k}]")
    look = [GRADES[style.grade]] if GRADES[style.grade] else []
    if style.lut and Path(style.lut).is_file():
        shutil.copy(style.lut, work / "look.cube")
        look.append("lut3d=file=look.cube")
    g.append("".join(f"[seg{k}]" for k in range(len(spans))) + f"concat=n={len(spans)}:v=1:a=0"
             + ("," + ",".join(look) if look else "") + "[spk]")
    g.append(f"color=c={BG}:s={W}x{H}:r={style.fps}:d={duration:.3f}[bg]")
    g.append(f"[bg][spk]overlay=0:{PANEL_H if split else 0}:shortest=1[base]")

    cur = "base"
    for s in spans:
        if s.index not in broll:
            continue
        i = broll[s.index]
        g.append(f"[{i}:v]fps={style.fps},scale={BROLL_W}:{BROLL_H}:force_original_aspect_ratio=decrease,"
                 f"pad={BROLL_W}:{BROLL_H}:(ow-iw)/2:(oh-ih)/2:color={BG},setsar=1,"
                 f"setpts=PTS-STARTPTS+{s.start:.3f}/TB[br{s.index}]")
        g.append(f"[{cur}][br{s.index}]overlay={(W - BROLL_W) // 2}:{BROLL_Y}:eof_action=pass:{between(s.start, s.end)}"
                 f"[o{s.index}]")
        cur = f"o{s.index}"

    if style.progress_bar:
        g.extend(progress_graph(spans, duration, style.fps, cur))
        cur = "pbar"
    post = panel_filters(spans, work, style.template)
    if style.progress_bar:
        post.extend(progress_labels(spans, duration, work))
    if ass is not None:
        if ass.resolve() != (work / "captions.ass").resolve():
            shutil.copy(ass, work / "captions.ass")
        post.append("ass=captions.ass:fontsdir=.")
    post.append("format=yuv420p")
    g.append(f"[{cur}]" + ",".join(post) + "[vout]")
    return g


def _audio_graph(spans: list[BeatSpan], inputs: _Inputs, has_voice: bool, duration: float,
                 style: Style) -> list[str]:
    """Voice (+ ducked music) (+ sfx), then loudness: [aout]. Empty when there is no sound."""
    g: list[str] = []
    mix = []
    if has_voice:
        g.append("[0:a]aresample=48000,asplit=2[voice][vkey]")
        mix.append("[voice]")
        if inputs.music is not None:
            g.append(f"[{inputs.music}:a]aresample=48000,atrim=0:{duration:.3f},volume={style.music_volume}[bed]")
            g.append("[bed][vkey]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[duck]")
            mix.append("[duck]")
        else:
            g.append("[vkey]anullsink")
    elif inputs.music is not None:
        g.append(f"[{inputs.music}:a]aresample=48000,atrim=0:{duration:.3f},volume={style.music_volume}[bed]")
        mix.append("[bed]")
    for idx, i in inputs.sfx.items():
        ms = int(next(s for s in spans if s.index == idx).start * 1000)
        g.append(f"[{i}:a]aresample=48000,adelay={ms}|{ms},volume=0.8[fx{idx}]")
        mix.append(f"[fx{idx}]")
    if mix:
        g.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:normalize=0,"
                 f"loudnorm=I={style.target_lufs}:TP=-1.5:LRA=11,aresample=48000[aout]")
    return g


def render_edit(
    speaker: Path,
    spans: list[BeatSpan],
    ass: Path | None,
    out: Path,
    work: Path,
    style: Style,
) -> Path:
    check_grade(style.grade)
    if not spans:
        raise ValueError("No beats to render.")
    has_voice = media.probe(speaker).has_audio
    duration = round(spans[-1].end, 3)
    shutil.copy(find_font(style.font), work / "font.ttf")

    inputs = _collect_inputs(speaker, spans, style)
    video = _video_graph(spans, inputs.broll, ass, duration, work, style)
    audio = _audio_graph(spans, inputs, has_voice, duration, style)
    args = [*inputs.args, "-filter_complex", ";".join(video + audio), "-map", "[vout]"]
    if audio:
        args += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    args += ["-t", f"{duration:.3f}", "-r", str(style.fps), "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-movflags", "+faststart", str(out.resolve())]
    media.run_ffmpeg(args, cwd=work, tail_lines=15)
    return out
