"""Fill a directed script's b-roll slots with generated pictures (and, if asked, short clips).

Every prompt passes the SFW safety check first. With no provider signed in, each slot gets a
free designed card, so the edit never waits on a paid service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..direction.models import Beat, BeatKind, DirectedScript
from ..motion import render_motion
from ..safety import check_generation_prompt
from ..utils import existing_path
from .clips import omni_clip
from .images import ON_YOUR_PLAN, generate_image, pick_provider, visuals_config
from .look import with_look


@dataclass
class BrollResult:
    script: DirectedScript
    made: list[tuple[int, str, str]] = field(default_factory=list)   # (beat, path, provider)
    skipped: list[str] = field(default_factory=list)


def wants_broll(kind: BeatKind) -> bool:
    return kind in (BeatKind.ITEM, BeatKind.PROOF, BeatKind.SETUP, BeatKind.PAYOFF)


def fill_broll(script: DirectedScript, out_dir: str | Path, *, policy: dict | None = None,
               provider: str = "auto", clips: bool = False, overwrite: bool = False) -> BrollResult:
    """Make one picture per beat that needs one; returns a copy of the script pointing at them."""
    out = Path(out_dir)
    cfg = visuals_config()
    used_provider = pick_provider(provider if provider != "auto" else cfg["image_provider"])
    new = script.model_copy(deep=True)
    res = BrollResult(script=new)
    for i, beat in enumerate(new.beats):
        if beat.visual in ("face", "screen"):          # the speaker, or a screen recording you supply
            continue
        if not beat.visual and not wants_broll(beat.kind):
            continue
        own = existing_path(beat.broll)
        if own and own.is_file() and not overwrite:
            res.skipped.append(f"beat {i + 1}: already has {own.name}")
            continue
        path, used = _make_visual(beat, i + 1, out, cfg=cfg, policy=policy, provider=used_provider,
                                  clips=clips, skipped=res.skipped)
        beat.broll = str(Path(path).resolve())
        res.made.append((i + 1, str(path), used))
    return res


def _make_visual(beat: Beat, n: int, out: Path, *, cfg: dict, policy: dict | None, provider: str,
                 clips: bool, skipped: list[str]) -> tuple[Path, str]:
    """The picture or clip for beat `n`, and what made it. A failure is noted in `skipped` and
    the beat gets the free card."""
    subject = beat.visual_proof or beat.broll or beat.on_screen or beat.vo
    prompt = f"Vertical video b-roll for: {subject}"
    png, mp4 = out / f"broll_{n:02d}.png", out / f"broll_{n:02d}.mp4"

    def card(title: str) -> tuple[Path, str]:
        return generate_image(prompt, png, provider="local", title=title, cfg=cfg)

    if beat.visual == "motion" and beat.motion is not None:   # drawn in code, free and local
        scene = beat.motion.model_copy(update={
            "width": 1280, "height": 720,
            "duration_sec": max(beat.motion.duration_sec, beat.est_duration())})
        try:
            return render_motion(scene, mp4), f"motion:{scene.renderer}"
        except Exception as exc:  # noqa: BLE001  renderer missing here: fall back to the free card
            skipped.append(f"beat {n}: {scene.renderer} scene failed ({str(exc)[:120]}), used a card")
            return card(beat.motion.title or subject)
    if beat.visual == "slide":                         # facts and numbers: a free designed card
        return card(beat.visual_proof or beat.on_screen or subject)
    if policy is not None:
        check_generation_prompt(prompt, policy)
    try:
        path, used = generate_image(prompt, png, provider=provider, aspect="16:9", title=subject, cfg=cfg)
    except Exception as exc:  # noqa: BLE001  a paid provider failed: fall back to the free card
        skipped.append(f"beat {n}: {provider} failed ({str(exc)[:120]}), used a card")
        path, used = card(subject)
    # Moving clips are billed, so a picture made on your plan stays a picture.
    if (clips or beat.visual == "clip") and used not in ("local", *ON_YOUR_PLAN):
        path = omni_clip(with_look(f"Slow, smooth camera move. {subject}", cfg.get("look")), mp4,
                         first_frame=path, aspect="16:9")
        used = "gemini_omni"
    return path, used
