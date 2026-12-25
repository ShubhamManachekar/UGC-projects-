"""Place a directed script's beats on the footage's timeline.

With a transcript, each beat takes as many spoken words as its voiceover has, in order, so
beats follow what was actually said (retakes and ad-libs drift only locally). Without one,
beats share the footage in proportion to their estimated length.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..direction.models import DirectedScript, word_count
from .captions import Word, estimate_words


@dataclass
class BeatSpan:
    index: int
    start: float
    end: float
    counter: str = ""
    headline: str = ""
    label: str = ""
    broll: str = ""
    sfx: str = ""
    zoom: float = 1.0                       # punch-in for pattern interrupts
    kind: str = ""                          # the beat kind (hook, item, proof, payoff, ...)
    words: list[Word] = field(default_factory=list)

    @property
    def length(self) -> float:
        return round(self.end - self.start, 3)


PUNCH_IN = 1.12


def plan_beats(
    script: DirectedScript, duration: float, words: list[Word] | None = None
) -> list[BeatSpan]:
    if duration <= 0 or not script.beats:
        return []
    spans: list[BeatSpan] = []
    if words:
        cursor = 0
        for i, beat in enumerate(script.beats):
            n = word_count(beat.vo)
            chunk = words[cursor : cursor + n] if n else []
            cursor += n
            start = spans[-1].end if spans else 0.0
            if i == len(script.beats) - 1:
                end = duration
            elif chunk:
                nxt = words[cursor].start if cursor < len(words) else duration
                end = round((chunk[-1].end + nxt) / 2, 3)   # cut in the gap between beats
            else:
                end = start
            spans.append(_span(script, i, start, max(start, min(end, duration)), chunk))
    else:
        est = [b.est_duration() for b in script.beats]
        total = sum(est)
        t = 0.0
        for i, (beat, e) in enumerate(zip(script.beats, est)):
            end = duration if i == len(est) - 1 else round(t + duration * e / total, 3)
            spans.append(_span(script, i, round(t, 3), end, estimate_words(beat.vo, t, end)))
            t = end
    # Alternate framing so the picture changes on every beat.
    for n, s in enumerate(spans):
        s.zoom = PUNCH_IN if n % 2 else 1.0
    return [s for s in spans if s.length > 0.05]


def _span(script: DirectedScript, i: int, start: float, end: float, words: list[Word]) -> BeatSpan:
    b = script.beats[i]
    return BeatSpan(
        index=i, start=round(start, 3), end=round(end, 3), counter=script.counter_for(i),
        headline=b.on_screen, label=b.label or (f"Source: {b.source}" if b.source else ""),
        broll=b.broll, sfx=b.sfx, words=words,
        kind=b.kind.value if hasattr(b.kind, "value") else str(b.kind),
    )
