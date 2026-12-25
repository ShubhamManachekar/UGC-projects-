"""Code that measures the `measured` rules from a script, a timeline and a render."""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise

from .rules import BY_ID, SAFE_BOTTOM_PX, SAFE_TOP_PX, TARGET_LUFS, QualityReport, RuleResult

# ── measurements ──────────────────────────────────────────────────────────────

def _r(rule_id: str, ok: bool | None, detail: str = "") -> RuleResult:
    status = "skip" if ok is None else ("pass" if ok else "fail")
    return RuleResult(id=rule_id, title=BY_ID[rule_id].title, status=status, detail=detail)


def _luminance(hex_color: str) -> float:
    h = hex_color.lower().replace("0x", "").replace("#", "")[:6]
    rgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(fg: str, bg: str) -> float:
    a, b = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return round((a + 0.05) / (b + 0.05), 2)


@dataclass
class Palette:
    background: str
    text: list[str]
    accents: list[str] = field(default_factory=list)


def check_script(script) -> list[RuleResult]:
    from ..direction.models import BeatKind, shows_number
    from ..direction.review import HOOK_WPM

    out = []
    hook = script.beats[0] if script.beats else None
    if hook is None:
        return [_r("Q1", False, "no beats")]
    words = len(hook.vo.split())
    secs = hook.duration_sec or round(words / HOOK_WPM * 60, 1)
    out.append(_r("Q1", words <= 12 and secs <= 3.5, f"{words} words, about {secs}s"))
    long_cards = [b.on_screen for b in script.beats if len(b.on_screen.split()) > 6]
    out.append(_r("Q2", not long_cards, ", ".join(f'"{c}"' for c in long_cards)))
    ctas = [i for i, b in enumerate(script.beats) if b.kind == BeatKind.CTA]
    out.append(_r("Q3", len(ctas) == 1 and ctas[0] == len(script.beats) - 1,
                  f"{len(ctas)} CTA beat(s)" + ("" if not ctas else f", last at beat {ctas[-1] + 1}")))
    shown = [i for i, b in enumerate(script.beats) if b.visual and b.visual != "face"]
    if any(b.visual for b in script.beats):
        missing = [i + 1 for i in shown if not (script.beats[i].claim and script.beats[i].visual_proof)]
        out.append(_r("Q23", not missing, f"beats without a claim: {missing}" if missing else ""))
        ai = sum(b.visual in ("photo", "clip") for b in script.beats)
        out.append(_r("Q24", ai <= max(1, len(script.beats) // 5), f"{ai} AI visuals in {len(script.beats)} beats"))
    else:
        out += [_r("Q23", None, "no visual plan"), _r("Q24", None, "no visual plan")]
    from ..direction.humanize import find_tells

    tells = [t for b in script.beats for t in find_tells(b.vo)] + find_tells(script.caption)
    out.append(_r("Q25", not tells, "; ".join(f"{t.kind}: {t.text}" for t in tells[:4])))
    needs = [i for i, b in enumerate(script.beats)
             if b.kind == BeatKind.PROOF or shows_number(b.on_screen)]
    if needs:
        unsourced = [i + 1 for i in needs if not script.beats[i].source.strip()]
        out.append(_r("Q32", not unsourced, f"beats without a source: {unsourced}" if unsourced else
                      f"{len(needs)} sourced"))
    else:
        out.append(_r("Q32", None, "no proof or number beats"))
    from ..visuals.look import vague_words

    notes = [(i + 1, f"{b.broll} {b.visual_proof} {b.motion.title if b.motion else ''}")
             for i, b in enumerate(script.beats)]
    if any(t.strip() for _, t in notes):
        vague = [f"beat {i}: {', '.join(vague_words(t))}" for i, t in notes if vague_words(t)]
        out.append(_r("Q35", not vague, "; ".join(vague)))
    else:
        out.append(_r("Q35", None, "no b-roll notes"))
    return out


def check_voice_start(first_word: float | None) -> list[RuleResult]:
    if first_word is None:
        return [_r("Q22", None, "no words")]
    return [_r("Q22", first_word <= 0.5, f"first word at {first_word:.2f}s")]


def check_delivery(video, target_sec: float | None = None,
                   size: tuple[int, int] = (1080, 1920)) -> list[RuleResult]:
    """Q29: plays, right size, right length (a skipped length when none was asked)."""
    from ..editor import media

    try:
        info = media.probe(video)
    except Exception as exc:  # noqa: BLE001 - unreadable file is the failure being checked
        return [_r("Q29", False, f"does not play: {exc}")]
    problems = []
    if info.duration <= 0 or not info.width:
        problems.append("no picture")
    if (info.width, info.height) != size:
        problems.append(f"{info.width}x{info.height}, asked {size[0]}x{size[1]}")
    if target_sec is not None and abs(info.duration - target_sec) > 0.5:
        problems.append(f"{info.duration:.1f}s, asked {target_sec:.1f}s")
    return [_r("Q29", not problems, "; ".join(problems) or f"{info.width}x{info.height}, {info.duration:.1f}s")]


def check_opening(video) -> list[RuleResult]:
    """Frame 0 not black, and the picture changes within half a second."""
    import re

    from ..editor import media

    def stat(args):
        proc = media.run_ffmpeg([*args, "-f", "null", "-"])
        m = re.findall(r"YAVG=([0-9.]+)", proc.stderr)
        return float(m[-1]) if m else 0.0

    y0 = stat(["-i", str(video), "-frames:v", "1", "-vf",
               "signalstats,metadata=print:key=lavfi.signalstats.YAVG"])
    diff = stat(["-i", str(video), "-ss", "0.5", "-i", str(video), "-filter_complex",
                 ("[0:v]trim=end_frame=1,setpts=PTS-STARTPTS[a];[1:v]trim=end_frame=1,setpts=PTS-STARTPTS[b];"
                 "[a][b]blend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG"),
                 "-frames:v", "1"])
    ok = y0 > 16 and diff > 1.0
    out = [_r("Q21", ok, f"frame 0 brightness {y0:.0f}, change by 0.5s {diff:.1f}")]
    # Letterbox: cropdetect finds the picture area; bars show up as a much shorter height.
    proc = media.run_ffmpeg(["-i", str(video), "-t", "3", "-vf", "cropdetect=limit=24:round=2:reset=0",
                             "-f", "null", "-"])
    crops = re.findall(r"crop=(\d+):(\d+):\d+:\d+", proc.stderr)
    if crops:
        w, h = (int(v) for v in crops[-1])
        out.append(_r("Q27", h >= 1920 * 0.9 and w >= 1080 * 0.9, f"picture area {w}x{h}"))
    return out


def check_timeline(starts: list[float], duration: float, *, beats: list[float] | None = None,
                   sfx_at: list[float] | None = None, caption_words: int | None = None,
                   fps: float = 30.0) -> list[RuleResult]:
    """`starts`: scene start times (first is 0). `sfx_at`: times effects start."""
    out = []
    edges = sorted({*starts, duration})
    lens = [b - a for a, b in pairwise(edges) if b > a]
    if lens:
        avg, mx = sum(lens) / len(lens), max(lens)
        out.append(_r("Q5", avg <= 4.0 and mx <= 6.0, f"average {avg:.1f}s, longest {mx:.1f}s"))
    else:
        out.append(_r("Q5", None))
    cuts = [s for s in starts if s > 0.05]
    if beats and cuts:
        tol = max(0.05, 1.5 / fps)
        on = sum(any(abs(c - b) <= tol for b in beats) for c in cuts)
        out.append(_r("Q6", on / len(cuts) >= 0.8, f"{on} of {len(cuts)} cuts on a beat"))
    else:
        out.append(_r("Q6", None, "no beat grid"))
    if sfx_at is not None and starts:
        hit = sum(any(abs(s - x) <= 0.1 for x in sfx_at) for s in starts)
        out.append(_r("Q7", hit / len(starts) >= 0.7, f"{hit} of {len(starts)} scene changes have a sound"))
    else:
        out.append(_r("Q7", None, "no sound design"))
    if caption_words is not None:
        out.append(_r("Q11", caption_words <= 3, f"{caption_words} words per caption"))
    return out


def check_style(palette: Palette, *, safe_top: int, safe_bottom: int) -> list[RuleResult]:
    out = [_r("Q8", len(set(palette.accents)) <= 3, f"{len(set(palette.accents))} accent colours")]
    worst = min((contrast_ratio(t, palette.background), t) for t in palette.text + palette.accents)
    out.append(_r("Q9", worst[0] >= 4.5, f"lowest contrast {worst[0]}:1 ({worst[1]})"))
    out.append(_r("Q10", safe_top >= SAFE_TOP_PX and safe_bottom >= SAFE_BOTTOM_PX,
                  f"text from {safe_top}px to {1920 - safe_bottom}px"))
    return out


def check_render(frames=None, audio=None) -> list[RuleResult]:
    out = []
    if frames is not None:
        long_black = [b for b in frames.black if b[1] - b[0] > 0.2]
        long_frozen = [f for f in frames.frozen if f[1] - f[0] > 1.0]
        ok = (frames.width, frames.height) == (1080, 1920) and frames.fps >= 29.9 and not long_black \
            and not long_frozen
        out.append(_r("Q15", ok, f"{frames.width}x{frames.height} at {frames.fps:.0f} fps, "
                                 f"{len(long_black)} black, {len(long_frozen)} frozen"))
    if audio is not None and audio.has_audio and audio.lufs is not None:
        tp = audio.true_peak_db if audio.true_peak_db is not None else 0.0
        ok = abs(audio.lufs - TARGET_LUFS) <= 1.5 and tp <= -1.0
        out.append(_r("Q16", ok, f"{audio.lufs} LUFS, true peak {tp} dB"))
    return out


def check_music(license: str | None, credit: str = "") -> list[RuleResult]:
    if license is None:
        return [_r("Q17", None, "no music")]
    from ..editor.lyric_video import LicenseError, check_license

    try:
        check_license(license, credit)
        return [_r("Q17", True, license)]
    except LicenseError as exc:
        return [_r("Q17", False, str(exc))]


def report(*parts: list[RuleResult]) -> QualityReport:
    return QualityReport(results=[r for p in parts for r in p])
