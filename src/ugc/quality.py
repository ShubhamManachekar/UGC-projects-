"""House quality rules: one list that the writer, director, blind reviewers and inspectors all
work from, plus code that measures the rules a machine can check.

Taken from the best reference reels (see docs/reel-insights.md): a hook that lands in under
3.5 seconds, a new scene every 2-4 seconds, cuts on the beat with a sound on each cut, one
locked palette with readable contrast, short on-screen text, platform-safe layout, -14 LUFS.

`measured` rules are checked in code from the script, the timeline and the render.
`judged` rules are checked by the model reviewers and inspectors, who get this list verbatim.
docs/quality-rules.md is generated from RULES (tests keep the two the same).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise

from pydantic import BaseModel

SAFE_TOP_PX = 200
SAFE_BOTTOM_PX = 350
TARGET_LUFS = -14.0


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    kind: str          # measured | judged
    stage: str         # script | timeline | style | render | rights
    check: str         # what passes, in one plain sentence


RULES: list[Rule] = [
    Rule("Q1", "Hook lands fast", "measured", "script",
         "The hook is 12 spoken words or fewer and is said within 3.5 seconds."),
    Rule("Q2", "On-screen text is short", "measured", "script",
         "Every headline or card has 6 words or fewer."),
    Rule("Q3", "One call to action, at the end", "measured", "script",
         "There is exactly one CTA beat and it is the last beat."),
    Rule("Q4", "An open question pulls to the end", "judged", "script",
         "The first 3 seconds open a question or promise that is only paid off near the end."),
    Rule("Q5", "Scenes change fast", "measured", "timeline",
         "Scenes average 4 seconds or less and none holds longer than 6 seconds."),
    Rule("Q6", "Cuts land on the beat", "measured", "timeline",
         "When the music has a beat, at least 80% of cuts are within 50 ms of a beat."),
    Rule("Q7", "Every cut has a sound", "measured", "timeline",
         "At least 70% of scene changes carry a sound effect (whoosh, pop, hit, tick)."),
    Rule("Q8", "One locked palette", "measured", "style",
         "No more than 3 accent colours besides the background and text colours."),
    Rule("Q9", "Text is readable", "measured", "style",
         "Each text colour has a contrast ratio of at least 4.5:1 against its background."),
    Rule("Q10", "Text stays in the safe zone", "measured", "style",
         f"No key text in the top {SAFE_TOP_PX}px or bottom {SAFE_BOTTOM_PX}px of a 1080x1920 frame."),
    Rule("Q11", "Captions are bite-sized", "measured", "timeline",
         "Captions show 3 words or fewer at a time, with the spoken word highlighted."),
    Rule("Q12", "Two type styles at most", "judged", "style",
         "One bold headline face and one small accent style (for example italic serif); no third."),
    Rule("Q13", "Everything moves with easing", "judged", "style",
         "Elements enter with eased motion (overshoot or ease-out); nothing pops in linearly or sits dead."),
    Rule("Q14", "Each frame has one focal point", "judged", "render",
         "In every frame the eye goes to one thing first; nothing overlaps or is cut off."),
    Rule("Q15", "Clean picture", "measured", "render",
         "1080x1920 at 30 fps or more, no black frames over 0.2 s, no frozen picture over 1 s."),
    Rule("Q16", "Loudness for phones", "measured", "render",
         f"Integrated loudness {TARGET_LUFS:.0f} LUFS within 1.5 LU, true peak at or below -1 dBTP."),
    Rule("Q17", "Music we may use", "measured", "rights",
         "Music is your own, CC0, public domain or CC BY / BY-SA with a credit line; nothing else."),
    Rule("Q18", "No real person's likeness", "judged", "rights",
         "No real person's face, voice or name stands in as a character unless they gave permission."),
    Rule("Q19", "Loops cleanly", "judged", "render",
         "When a reel is meant to replay, its last moment leads straight back into its first."),
    Rule("Q20", "Words in the audience's own language and script", "judged", "script",
         "Lyrics and on-screen text use the song's or viewer's own language and script "
         "(for example Devanagari for Hindi), spelled correctly."),
]
BY_ID = {r.id: r for r in RULES}


class RuleResult(BaseModel):
    id: str
    title: str
    status: str        # pass | fail | skip
    detail: str = ""


class QualityReport(BaseModel):
    results: list[RuleResult] = []

    @property
    def failed(self) -> list[RuleResult]:
        return [r for r in self.results if r.status == "fail"]

    @property
    def score(self) -> int:
        checked = [r for r in self.results if r.status != "skip"]
        return round(100 * sum(r.status == "pass" for r in checked) / len(checked)) if checked else 100

    def summary(self) -> str:
        head = f"Quality {self.score}/100"
        if not self.failed:
            return head + ", every measured rule passes."
        return head + ". " + " ".join(f"{r.id} {r.title}: {r.detail}" for r in self.failed)


def rules_prompt(kinds: tuple[str, ...] = ("measured", "judged")) -> str:
    """The rules as the models see them."""
    lines = [f"{r.id}. {r.title}: {r.check}" for r in RULES if r.kind in kinds]
    return "House quality rules (cite the rule id when something breaks one):\n" + "\n".join(lines)


def rules_markdown() -> str:
    out = ["# Quality rules", "",
           ("Generated from `src/ugc/quality.py`; edit the rules there. The writer, director, "
           "blind reviewers and inspectors all get this list. Measured rules are checked in code "
           "on every `ugc crew` run and lyric video; judged rules are scored by the model "
           "reviewers and inspectors."), "",
           "| Id | Rule | How it is checked | Passes when |", "|---|---|---|---|"]
    for r in RULES:
        out.append(f"| {r.id} | {r.title} | {r.kind} ({r.stage}) | {r.check} |")
    out += ["", ("Where they come from: the split listicle (counter, short cards), the story-loop "
            "reel (open question), the lyric video (cuts on the beat, moving camera), the Reels "
            "Factory edit (one palette, a sound on every cut, 2-second scenes, eased motion, "
            "type pairing), the voxel lyric reel (one continuous shot, a seamless loop, lyrics in "
            "Devanagari) and Instagram's own interface (safe zones). See "
            "docs/reel-insights.md."), ""]
    return "\n".join(out)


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
    from .direction.models import BeatKind
    from .direction.review import HOOK_WPM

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
    from .editor.lyric_video import LicenseError, check_license

    try:
        check_license(license, credit)
        return [_r("Q17", True, license)]
    except LicenseError as exc:
        return [_r("Q17", False, str(exc))]


def report(*parts: list[RuleResult]) -> QualityReport:
    return QualityReport(results=[r for p in parts for r in p])
