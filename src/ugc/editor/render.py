"""Render a directed edit with ffmpeg: jump cuts, split-screen panel, punch-ins, word captions,
colour grade, ducked music, sound effects and loudness to -14 LUFS. Free and local.

Passes (all in a scratch folder next to the output):
  A. cut  - drop silences from the speaker footage (jump cuts)
  B. edit - lay out beats, panel graphics, b-roll, captions, grade and the audio mix
"""
from __future__ import annotations

import platform
import shutil
import subprocess
import textwrap
from dataclasses import dataclass
from pathlib import Path

from ..direction.models import Template, shows_number
from . import media
from .timeline import BeatSpan

W, H = 1080, 1920
PANEL_H = 960
# Instagram and TikTok draw their own title bar over the top ~200px: keep key text below it.
SAFE_TOP = 200
BROLL_W, BROLL_H, BROLL_Y = 736, 414, 280   # 16:9, even sizes for the encoder
BG = "0x0e0f13"
ACCENT = "0xffd400"
LABEL = "0xff5a4e"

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
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".gif"}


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


# ── fonts ─────────────────────────────────────────────────────────────────────

def find_font(preferred: str | None = None) -> Path:
    if preferred and Path(preferred).is_file():
        return Path(preferred)
    if shutil.which("fc-match"):
        for name in ("Inter:bold", "Montserrat:bold", "DejaVu Sans:bold", "sans:bold"):
            out = subprocess.run(["fc-match", "-f", "%{file}", name],
                                 capture_output=True, text=True, check=False)
            if out.returncode == 0 and Path(out.stdout.strip()).is_file():
                return Path(out.stdout.strip())
    candidates = {
        "Windows": [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"],
        "Darwin": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                   "/Library/Fonts/Arial Bold.ttf"],
    }.get(platform.system(), ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"])
    for c in candidates:
        if Path(c).is_file():
            return Path(c)
    raise RuntimeError("No bold font found. Pass font='path/to/font.ttf'.")


# Scripts that Latin fonts like Inter don't cover, and the fontconfig language that finds one.
_SCRIPTS = {
    "hi": (0x0900, 0x097F),   # Devanagari: Hindi, Marathi
    "bn": (0x0980, 0x09FF),   # Bengali
    "gu": (0x0A80, 0x0AFF),   # Gujarati
    "pa": (0x0A00, 0x0A7F),   # Gurmukhi
    "ta": (0x0B80, 0x0BFF),   # Tamil
    "te": (0x0C00, 0x0C7F),   # Telugu
    "ar": (0x0600, 0x06FF),   # Arabic, Urdu
}


def font_for_text(text: str, preferred: str | None = None) -> Path:
    """A bold font that can draw `text`: Inter for Latin, a matching font for Indian scripts."""
    if preferred and Path(preferred).is_file():
        return Path(preferred)
    for lang, (lo, hi) in _SCRIPTS.items():
        if any(lo <= ord(ch) <= hi for ch in text) and shutil.which("fc-match"):
            out = subprocess.run(["fc-match", "-f", "%{file}", f":lang={lang}:bold"],
                                 capture_output=True, text=True, check=False)
            if out.returncode == 0 and Path(out.stdout.strip()).is_file():
                return Path(out.stdout.strip())
    return find_font(preferred)


def font_family(path: Path) -> str:
    """Family name of a font file (for the caption style); 'Arial' when it can't be read."""
    if shutil.which("fc-scan"):
        out = subprocess.run(["fc-scan", "-f", "%{family[0]}", str(path)],
                             capture_output=True, text=True, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    return "Arial"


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

def _txt(work: Path, name: str, text: str) -> str:
    (work / name).write_text(text, encoding="utf-8")
    return name


def _wrap(text: str, width: int) -> str:
    """Wrap to at most `width` chars a line, with the lines balanced (no lone last word)."""
    lines = textwrap.wrap(text, width=width, break_long_words=False)
    if len(lines) > 1:
        target = -(-len(text) // len(lines))            # ceil: even split over the same line count
        for w in range(target, width + 1):
            bal = textwrap.wrap(text, width=w, break_long_words=False)
            if len(bal) == len(lines):
                lines = bal
                break
    return "\n".join(lines) or text


def _enable(a: float, b: float) -> str:
    return f"enable='between(t,{a:.3f},{b:.3f})'"


def _panel_filters(spans: list[BeatSpan], work: Path, template: Template) -> list[str]:
    """drawbox/drawtext filters for the top panel (split) or title text (talking head)."""
    f: list[str] = []
    font = "font.ttf"
    items = [s for s in spans if s.counter]
    if template == Template.SPLIT_LISTICLE:
        # Progress row: one square per list item, filled once the item starts.
        x0, y0, size, gap = 270, SAFE_TOP + 10, 34, 10
        for k, s in enumerate(items):
            x = x0 + k * (size + gap)
            f.append(f"drawbox=x={x}:y={y0}:w={size}:h={size}:color=white@0.35:t=3")
            f.append(f"drawbox=x={x}:y={y0}:w={size}:h={size}:color={ACCENT}@1:t=fill:"
                     f"enable='gte(t,{s.start:.3f})'")
    for s in spans:
        en = _enable(s.start, s.end)
        fade = f"alpha='min(1,(t-{s.start:.3f})/0.18)'"
        if template == Template.SPLIT_LISTICLE:
            if s.counter:
                f.append(f"drawbox=x=60:y={SAFE_TOP}:w=180:h=56:color=white@1:t=fill:{en}")
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'c{s.index}.txt', s.counter)}:"
                         f"expansion=none:fontsize=38:fontcolor=0x111111:x=60+(180-text_w)/2:"
                         f"y={SAFE_TOP}+(56-text_h)/2:{en}")
            has_broll = bool(_broll_kind(s.broll))
            if s.headline:
                y = "715" if has_broll else "(960-text_h)/2-60"
                f.append(f"drawtext=fontfile={font}:textfile="
                         f"{_txt(work, f'h{s.index}.txt', _wrap(s.headline, 24 if has_broll else 16))}:expansion=none:"
                         f"fontsize={64 if has_broll else 92}:fontcolor=white:line_spacing=12:"
                         f"x=(w-text_w)/2:y={y}:{fade}:{en}")
            if s.label:
                ly = "805" if has_broll else "600"
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'l{s.index}.txt', s.label)}:"
                         f"expansion=none:fontsize=40:fontcolor={LABEL}:x=(w-text_w)/2:y={ly}:{fade}:{en}")
        elif s.headline:   # talking head: a boxed title near the top
            f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'h{s.index}.txt', _wrap(s.headline, 18))}:"
                     f"expansion=none:fontsize=76:fontcolor=white:line_spacing=10:box=1:"
                     f"boxcolor=black@0.55:boxborderw=26:x=(w-text_w)/2:y=300:{fade}:{en}")
            if s.counter:
                f.append(f"drawtext=fontfile={font}:textfile={_txt(work, f'c{s.index}.txt', s.counter)}:"
                         f"expansion=none:fontsize=40:fontcolor=0x111111:box=1:boxcolor=white@1:"
                         f"boxborderw=14:x=60:y={SAFE_TOP}:{en}")
    return f


def _broll_kind(path: str) -> str:
    if not path:
        return ""
    p = Path(path)
    if not p.is_file():
        return ""
    ext = p.suffix.lower()
    return "image" if ext in IMAGE_EXT else "video" if ext in VIDEO_EXT else ""


def check_grade(name: str) -> None:
    if name not in GRADES:
        raise ValueError(f"Unknown grade '{name}'. Choose from: {', '.join(GRADES)}")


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
    info = media.probe(speaker)
    duration = round(spans[-1].end, 3)
    shutil.copy(find_font(style.font), work / "font.ttf")
    split = style.template == Template.SPLIT_LISTICLE
    box_w, box_h = (W, H - PANEL_H) if split else (W, H)

    args: list[str] = ["-i", str(speaker.resolve())]
    n_in = 1
    broll_inputs: dict[int, int] = {}
    for s in spans:
        kind = _broll_kind(s.broll) if split else ""
        if kind == "image":
            args += ["-loop", "1", "-framerate", str(style.fps), "-t", f"{s.length:.3f}",
                     "-i", str(Path(s.broll).resolve())]
        elif kind == "video":
            args += ["-stream_loop", "-1", "-t", f"{s.length:.3f}", "-i", str(Path(s.broll).resolve())]
        else:
            continue
        broll_inputs[s.index] = n_in
        n_in += 1
    music_in = None
    if style.music and Path(style.music).is_file():
        args += ["-stream_loop", "-1", "-i", str(Path(style.music).resolve())]
        music_in, n_in = n_in, n_in + 1
    sfx_in: dict[int, int] = {}
    for s in spans:
        if s.sfx and Path(s.sfx).is_file():
            args += ["-i", str(Path(s.sfx).resolve())]
            sfx_in[s.index], n_in = n_in, n_in + 1

    g: list[str] = []
    # Speaker, re-framed per beat (alternating punch-ins).
    g.append(f"[0:v]fps={style.fps},split={len(spans)}" + "".join(f"[sp{k}]" for k in range(len(spans))))
    for k, s in enumerate(spans):
        zw, zh = int(box_w * s.zoom) // 2 * 2, int(box_h * s.zoom) // 2 * 2
        g.append(f"[sp{k}]trim=start={s.start:.3f}:end={s.end:.3f},setpts=PTS-STARTPTS,"
                 f"scale={zw}:{zh}:force_original_aspect_ratio=increase,crop={box_w}:{box_h},"
                 f"setsar=1[seg{k}]")
    look = [f for f in (GRADES.get(style.grade, ""),) if f]
    if style.lut and Path(style.lut).is_file():
        shutil.copy(style.lut, work / "look.cube")
        look.append("lut3d=file=look.cube")
    g.append("".join(f"[seg{k}]" for k in range(len(spans))) + f"concat=n={len(spans)}:v=1:a=0"
             + ("," + ",".join(look) if look else "") + "[spk]")
    g.append(f"color=c={BG}:s={W}x{H}:r={style.fps}:d={duration:.3f}[bg]")
    g.append(f"[bg][spk]overlay=0:{PANEL_H if split else 0}:shortest=1[base]")

    cur = "base"
    for s in spans:
        if s.index not in broll_inputs:
            continue
        i = broll_inputs[s.index]
        g.append(f"[{i}:v]fps={style.fps},scale={BROLL_W}:{BROLL_H}:force_original_aspect_ratio=decrease,"
                 f"pad={BROLL_W}:{BROLL_H}:(ow-iw)/2:(oh-ih)/2:color={BG},setsar=1,"
                 f"setpts=PTS-STARTPTS+{s.start:.3f}/TB[br{s.index}]")
        g.append(f"[{cur}][br{s.index}]overlay={(W - BROLL_W) // 2}:{BROLL_Y}:eof_action=pass:{_enable(s.start, s.end)}"
                 f"[o{s.index}]")
        cur = f"o{s.index}"

    if style.progress_bar:
        g.extend(_progress_graph(spans, duration, style.fps, cur))
        cur = "pbar"
    post = _panel_filters(spans, work, style.template)
    if style.progress_bar:
        post.extend(_progress_labels(spans, duration, work))
    if ass is not None:
        if ass.resolve() != (work / "captions.ass").resolve():
            shutil.copy(ass, work / "captions.ass")
        post.append("ass=captions.ass:fontsdir=.")
    post.append("format=yuv420p")
    g.append(f"[{cur}]" + ",".join(post) + "[vout]")

    # Audio: voice (+ ducked music) (+ sfx), then loudness.
    mix = []
    if info.has_audio:
        g.append("[0:a]aresample=48000,asplit=2[voice][vkey]")
        mix.append("[voice]")
        if music_in is not None:
            g.append(f"[{music_in}:a]aresample=48000,atrim=0:{duration:.3f},volume={style.music_volume}[bed]")
            g.append("[bed][vkey]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[duck]")
            mix.append("[duck]")
        else:
            g.append("[vkey]anullsink")
    elif music_in is not None:
        g.append(f"[{music_in}:a]aresample=48000,atrim=0:{duration:.3f},volume={style.music_volume}[bed]")
        mix.append("[bed]")
    for idx, i in sfx_in.items():
        ms = int(next(s for s in spans if s.index == idx).start * 1000)
        g.append(f"[{i}:a]aresample=48000,adelay={ms}|{ms},volume=0.8[fx{idx}]")
        mix.append(f"[fx{idx}]")
    if mix:
        g.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:normalize=0,"
                 f"loudnorm=I={style.target_lufs}:TP=-1.5:LRA=11,aresample=48000[aout]")

    args += ["-filter_complex", ";".join(g), "-map", "[vout]"]
    if mix:
        args += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    args += ["-t", f"{duration:.3f}", "-r", str(style.fps), "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", "-movflags", "+faststart", str(out.resolve())]
    _run_in(work, args)
    return out


# ── progress bar (idea from reel 18): show where the video is and what is still to come ──

BAR_X, BAR_W, BAR_Y, BAR_H = 120, W - 240, H - 350 - 60, 8
TRACK = "0x3a3f4a"


def progress_markers(spans: list[BeatSpan], duration: float) -> list[tuple[float, str]]:
    """(time, label) for each promised beat: proof and payoff beats, and any beat with a number."""
    out = []
    for s in spans:
        if s.kind in ("proof", "payoff") or shows_number(s.headline):
            label = "NUMBER" if shows_number(s.headline) else s.kind.upper()
            if 0 < s.start < duration:
                out.append((s.start, label))
    return out[-4:]                                   # a few promises, not a ruler


def _progress_graph(spans: list[BeatSpan], duration: float, fps: int, cur: str) -> list[str]:
    d = max(duration, 0.1)
    g = [f"color=c={TRACK}:s={BAR_W}x{BAR_H}:r={fps}:d={d:.3f}[pbtrack]",
         f"color=c={ACCENT}:s={BAR_W}x{BAR_H}:r={fps}:d={d:.3f}[pbfill]",
         f"[pbtrack][pbfill]overlay=x='-w+w*t/{d:.3f}':y=0:eval=frame[pbbar]",
         f"[{cur}][pbbar]overlay={BAR_X}:{BAR_Y}:shortest=1[pbar]"]
    return g


def _progress_labels(spans: list[BeatSpan], duration: float, work: Path) -> list[str]:
    """A flag per promised beat: white with a "?" until the video reaches it, then filled in."""
    f = []
    font = "font.ttf"                                 # copied into the work folder by render()
    for k, (t, label) in enumerate(progress_markers(spans, duration)):
        x = BAR_X + int(BAR_W * t / max(duration, 0.1))
        f.append(f"drawbox=x={x - 2}:y={BAR_Y - 34}:w=4:h={34 + BAR_H}:color=white@0.9:t=fill")
        for suffix, color, enable in ((" ?", "white", f"lt(t,{t:.3f})"), ("", ACCENT, f"gte(t,{t:.3f})")):
            name = _txt(work, f"pb{k}{'q' if suffix else 'd'}.txt", label + suffix)
            f.append(f"drawtext=fontfile={font}:textfile={name}:expansion=none:fontsize=24:"
                     f"fontcolor={color}:box=1:boxcolor={BG}@0.85:boxborderw=6:"
                     f"x={x + 8}:y={BAR_Y - 34}:enable='{enable}'")
    return f


def _run_in(work: Path, args: list[str]) -> None:
    media.run_ffmpeg(args, cwd=work, tail_lines=15)
