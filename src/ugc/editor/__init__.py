"""Video editor: turn raw talking footage + a directed script into a finished vertical video,
and optionally an OpenFilm project for hand edits."""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..direction.models import DirectedScript, Template
from . import media
from .captions import (
    CAPTION_ZONES,
    Word,
    estimate_words,
    pick_caption_zone,
    transcribe_words,
    write_ass,
)
from .fonts import find_font, font_family, font_for_text
from .layout import ACCENT, BG, LABEL, PANEL_H, SAFE_TOP
from .openfilm_export import export_openfilm
from .package import write_post_package
from .render import Style, cut_silences, render_edit
from .sfx import design
from .timeline import BeatSpan, plan_beats

__all__ = ["EditResult", "Style", "edit"]


@dataclass
class EditResult:
    video: Path | None
    openfilm_dir: Path | None
    duration: float
    spans: list[BeatSpan]
    captions_source: str                  # "transcript" | "estimated" | "none"
    notes: list[str] = field(default_factory=list)
    quality: object | None = None         # ugc.quality.QualityReport for the measured rules


def edit(
    footage: str | Path,
    script: DirectedScript,
    out_dir: str | Path,
    *,
    style: Style | None = None,
    cut_silence: bool = True,
    transcribe: bool | None = None,       # None = use faster-whisper when installed
    captions: bool = True,
    render: bool = True,
    openfilm: bool = True,
    keep_work: bool = False,
) -> EditResult:
    footage = Path(footage)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    style = style or Style(template=script.template)
    style = replace(style, font=str(font_for_text(script.all_text(), style.font)))
    work = out / "_work"
    work.mkdir(exist_ok=True)
    notes: list[str] = []

    info = media.probe(footage)
    if info.duration <= 0:
        raise ValueError(f"{footage} has no duration; is it a video?")

    speaker, keep = footage, [(0.0, round(info.duration, 3))]
    if cut_silence and info.has_audio:
        speaker, keep = _jump_cuts(footage, info.duration, work, style.fps, notes)
    duration = round(sum(b - a for a, b in keep), 3)

    # Words: transcript when possible, else estimated from the script.
    words: list[Word] = []
    source = "none"
    if info.has_audio and transcribe is not False:
        try:
            words = transcribe_words(speaker)
            source = "transcript"
        except RuntimeError as exc:
            if transcribe:
                raise
            notes.append(f"{exc} Captions are timed from the script instead.")
    spans = plan_beats(script, duration, words or None)
    if not words:
        words = [w for s in spans for w in s.words] or estimate_words(script.voiceover(), 0, duration)
        source = "estimated" if words else "none"
    if style.sound_design:
        cues = design(spans, script, work)
        if cues:
            notes.append("Sound design: " + ", ".join(f"{n} at {t:.1f}s" for t, n in cues))

    ass = None
    y = PANEL_H - 80 if style.template == Template.SPLIT_LISTICLE else 1350
    if captions and words and style.template == Template.TALKING_HEAD:
        y = _calm_caption_y(speaker, notes)
        captions = y is not None
    if captions and words:
        ass = write_ass(words, work / "captions.ass", y=y,
                        font=font_family(find_font(style.font)))

    video = None
    if render:
        video = render_edit(Path(speaker), spans, ass, out / "final.mp4", work, style)
        if media.probe(video).has_audio:
            media.match_loudness(video, style.target_lufs)
    film_dir = None
    if openfilm:
        film_dir = out / "openfilm"
        export_openfilm(out_dir=film_dir, footage=footage, keep=keep, spans=spans, words=words,
                        script=script, template=style.template, music=style.music)
    if script.caption or script.hashtags:
        write_post_package(script, out)
    quality = _quality(script, spans, duration, style, video, caption_y=y if captions else None,
                       first_word=words[0].start if words else None)
    notes.append(quality.summary())
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    return EditResult(video=video, openfilm_dir=film_dir, duration=duration, spans=spans,
                      captions_source=source, notes=notes, quality=quality)


def _jump_cuts(footage: Path, duration: float, work: Path, fps: int,
               notes: list[str]) -> tuple[Path, list[tuple[float, float]]]:
    """Cut the pauses out; returns the footage to use and the ranges kept from the original."""
    keep = media.keep_ranges(duration, media.silences(footage))
    kept = sum(b - a for a, b in keep)
    if not keep or kept >= duration - 0.3:            # nothing worth cutting
        return footage, [(0.0, round(duration, 3))]
    speaker = cut_silences(footage, work / "cut.mp4", keep, fps=fps)
    notes.append(f"Cut {duration - kept:.1f}s of pauses in {len(keep) - 1} jump cuts.")
    return speaker, keep


def _calm_caption_y(speaker: Path, notes: list[str]) -> int | None:
    """Caption height in the calmest band of the frame, or None when every band is busy."""
    zone, scores = pick_caption_zone(speaker, prefer=("low", "center"))
    if zone is None:
        notes.append(f"Captions skipped: every caption area is busy ({scores}).")
        return None
    if zone != "low":
        notes.append(f"Captions moved to the {zone} band, the calmest part of the frame.")
    return sum(CAPTION_ZONES[zone]) // 2


def _quality(script, spans, duration, style, video, *, caption_y=None, first_word=None):
    """Measured house rules (docs/quality-rules.md) for this edit."""
    from ..quality import (
        Palette,
        check_delivery,
        check_opening,
        check_render,
        check_script,
        check_style,
        check_timeline,
        check_voice_start,
        report,
    )

    caption_y = caption_y or 1350
    parts = [check_script(script), check_voice_start(first_word),
             check_timeline([s.start for s in spans], duration,
                            sfx_at=[s.start for s in spans if s.sfx] if style.sound_design else None,
                            caption_words=3, fps=style.fps),
             check_style(Palette(BG, ["0xffffff"], [ACCENT, LABEL]), safe_top=SAFE_TOP,
                         safe_bottom=1920 - (caption_y + 90))]
    if video:
        from ..studio.inspect import check_audio, check_frames

        parts.append(check_render(check_frames(video), check_audio(video, target_lufs=style.target_lufs)))
        parts.append(check_opening(video))
        parts.append(check_delivery(video))
    return report(*parts)
