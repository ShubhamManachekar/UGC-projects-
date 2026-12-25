"""Sound designer: short effects written as code (ffmpeg synthesis), placed on the edit's sync
points. Free and offline: no sound library, no licences to track.

Default placement, one effect per beat start:
  hook -> "impact", item/proof -> "whoosh", payoff -> "pop", cta -> "ding".
A beat's own `sfx` wins: a file path is used as is, a name from SOUNDS is synthesized,
"none" turns it off for that beat.
"""
from __future__ import annotations

from pathlib import Path

from ..direction.models import BeatKind, DirectedScript
from ..utils import existing_path
from . import media
from .timeline import BeatSpan

# Each sound is an ffmpeg lavfi source plus an audio filter chain. All under 0.6 s, mono 48 kHz.
SOUNDS: dict[str, tuple[str, str]] = {
    # filtered noise sweeping down: the classic transition whoosh
    "whoosh": ("anoisesrc=color=pink:d=0.45:r=48000:a=0.6",
               ("highpass=f=300,lowpass=f=5000,afade=t=in:d=0.18,afade=t=out:st=0.2:d=0.25,"
               "vibrato=f=6:d=0.3")),
    # short bright blip
    "pop": ("sine=f=880:d=0.09:r=48000",
            "afade=t=out:st=0.02:d=0.07,asetrate=48000*1.25,aresample=48000"),
    # two-tone bell for the call to action
    "ding": ("sine=f=1318:d=0.5:r=48000",
             "aecho=0.6:0.4:60:0.3,afade=t=out:st=0.05:d=0.45"),
    # low thump to land the hook
    "impact": ("sine=f=55:d=0.35:r=48000",
               "volume=2.5,afade=t=out:st=0.03:d=0.32,lowpass=f=180"),
    # soft tick for counters
    "tick": ("sine=f=2000:d=0.03:r=48000", "afade=t=out:st=0.005:d=0.025"),
}

DEFAULT_FOR: dict[BeatKind, str] = {
    BeatKind.HOOK: "impact",
    BeatKind.ITEM: "whoosh",
    BeatKind.PROOF: "whoosh",
    BeatKind.PAYOFF: "pop",
    BeatKind.CTA: "ding",
}


def synth(name: str, out_dir: Path) -> Path:
    """Render one named effect to a wav (cached per work dir)."""
    if name not in SOUNDS:
        raise ValueError(f"Unknown sound {name!r}. Choose from: {', '.join(SOUNDS)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"sfx_{name}.wav"
    if not out.exists():
        src, chain = SOUNDS[name]
        media.run_ffmpeg(["-f", "lavfi", "-i", src, "-af", chain + ",aformat=channel_layouts=mono",
                          "-ar", "48000", str(out)])
    return out


def design(spans: list[BeatSpan], script: DirectedScript, work: Path) -> list[tuple[float, str]]:
    """Set each span's `sfx` to a file. Returns the cue sheet [(time_sec, sound)]."""
    cues: list[tuple[float, str]] = []
    for span in spans:
        beat = script.beats[span.index] if span.index < len(script.beats) else None
        want = (beat.sfx if beat else "") or ""
        if want.lower() == "none":
            span.sfx = ""
            continue
        own = existing_path(want)
        if own and own.is_file():
            span.sfx = str(own.resolve())
            cues.append((span.start, own.name))
            continue
        name = want.lower() if want.lower() in SOUNDS else (DEFAULT_FOR.get(beat.kind) if beat else None)
        if not name:
            continue
        span.sfx = str(synth(name, work / "sfx").resolve())
        cues.append((round(span.start, 3), name))
    return cues
