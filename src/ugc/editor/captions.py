"""Word-timed captions: transcribe (faster-whisper, local) or estimate, then write ASS / WebVTT.

The ASS style follows the split-screen reels: a short group of words at a time, the word being
spoken highlighted, so viewers who watch muted can still follow.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Word:
    text: str
    start: float
    end: float


def transcribe_words(path: str | Path, model_size: str = "base") -> list[Word]:
    """Word timestamps with faster-whisper (pip install 'ugc-automation[captions]')."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed; run: pip install 'ugc-automation[captions]'"
        ) from exc
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(path), word_timestamps=True, vad_filter=True)
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append(Word(text, round(w.start, 3), round(w.end, 3)))
    return words


def estimate_words(text: str, start: float, end: float) -> list[Word]:
    """Spread words over [start, end] by their length when no transcript is available."""
    tokens = text.split()
    if not tokens or end <= start:
        return []
    weights = [max(2, len(re.sub(r"\W", "", t))) + 1 for t in tokens]
    total = sum(weights)
    words, t = [], start
    for tok, w in zip(tokens, weights):
        d = (end - start) * w / total
        words.append(Word(tok, round(t, 3), round(t + d, 3)))
        t += d
    return words


def group_words(words: list[Word], max_words: int = 3, max_gap: float = 0.6) -> list[list[Word]]:
    """Caption groups: at most `max_words`, broken at sentence ends and pauses."""
    groups: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        if cur and (len(cur) >= max_words or w.start - cur[-1].end > max_gap
                    or cur[-1].text.endswith((".", "!", "?", ",", "।"))):
            groups.append(cur)
            cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    return groups


def _ass_time(t: float) -> str:
    cs = round(max(0.0, t) * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_text(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def write_ass(
    words: list[Word],
    path: str | Path,
    *,
    width: int = 1080,
    height: int = 1920,
    y: int = 1350,
    font: str = "Inter",
    size: int = 74,
    highlight: str = "&H0000D4FF",   # ASS colors are &HAABBGGRR: this is warm yellow
    uppercase: bool = False,
    max_words: int = 3,
) -> Path:
    """Burn-in captions with the active word highlighted (one Dialogue per word)."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,5,2,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for group in group_words(words, max_words=max_words):
        for i, active in enumerate(group):
            end = group[i + 1].start if i + 1 < len(group) else active.end
            parts = []
            for j, w in enumerate(group):
                t = _ass_text(w.text.upper() if uppercase else w.text)
                parts.append("{\\c" + highlight + "\\fscx108\\fscy108}" + t + "{\\r}" if j == i else t)
            text = "{\\pos(" + f"{width // 2},{y}" + ")}" + " ".join(parts)
            lines.append(f"Dialogue: 0,{_ass_time(active.start)},{_ass_time(end)},Cap,,0,0,0,,{text}")
    p = Path(path)
    p.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return p


def _vtt_time(t: float) -> str:
    ms = round(max(0.0, t) * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _vtt_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write_vtt(words: list[Word], path: str | Path, *, max_words: int = 3, line: str = "70%") -> Path:
    """WebVTT with per-word timestamp tags, styled so spoken words light up (OpenFilm caption track)."""
    out = [
        "WEBVTT",
        "",
        "STYLE",
        ("::cue { font-family: Inter, sans-serif; font-size: 64px; font-weight: 800; color: #ffffff;"
         " background: transparent; text-shadow: 0 4px 12px rgba(0,0,0,.85); }"),
        "::cue(:future) { color: rgba(255,255,255,.75); }",
        "::cue(:past) { color: #ffd400; }",
        "",
    ]
    for n, group in enumerate(group_words(words, max_words=max_words), 1):
        start, end = group[0].start, group[-1].end
        body = _vtt_text(group[0].text)
        for w in group[1:]:
            body += f" <{_vtt_time(w.start)}>{_vtt_text(w.text)}"
        out += [f"c{n}", f"{_vtt_time(start)} --> {_vtt_time(end)} line:{line} align:center", body, ""]
    p = Path(path)
    p.write_text("\n".join(out), encoding="utf-8")
    return p


# ── where captions go (idea from aslanzubairaev/reels-factory, MIT; own code) ─────

CAPTION_ZONES = {"low": (1250, 1450), "center": (860, 1060), "top": (330, 530)}
BUSY_LIMIT = 14.0          # mean edge brightness (0-255) above which a zone is too busy


def zone_busyness(video, zones: dict[str, tuple[int, int]] | None = None,
                  samples: int = 6) -> dict[str, float]:
    """Edge density per candidate band of a 1080x1920 frame, averaged over a few frames.
    Higher = more detail (text, graphics, faces) that captions would cover."""
    import re

    from . import media

    zones = zones or CAPTION_ZONES
    dur = max(0.1, media.probe(video).duration)
    step = dur / (samples + 1)
    scores: dict[str, float] = {}
    for name, (y0, y1) in zones.items():
        vals = []
        for k in range(1, samples + 1):
            proc = media.run_ffmpeg([
                "-ss", f"{k * step:.2f}", "-i", str(video), "-frames:v", "1", "-vf",
                ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                f"crop=1080:{y1 - y0}:0:{y0},edgedetect=low=0.1:high=0.3,signalstats,"
                "metadata=print:key=lavfi.signalstats.YAVG"), "-f", "null", "-"])
            m = re.search(r"YAVG=([0-9.]+)", proc.stderr)
            if m:
                vals.append(float(m.group(1)))
        scores[name] = round(sum(vals) / len(vals), 2) if vals else 0.0
    return scores


def pick_caption_zone(video, *, prefer: tuple[str, ...] = ("low", "center", "top"),
                      zones: dict[str, tuple[int, int]] | None = None) -> tuple[str | None, dict]:
    """The calmest band for captions, or None when every band is busy (then skip captions
    rather than cover the picture). Ties go to the order in `prefer`."""
    scores = zone_busyness(video, zones)
    calm = [z for z in prefer if z in scores and scores[z] <= BUSY_LIMIT]
    if not calm:
        return None, scores
    best = min(calm, key=lambda z: (scores[z], prefer.index(z)))
    return best, scores
