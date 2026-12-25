"""Fill a directed script's b-roll slots with generated pictures (and, if asked, short clips).

Every prompt passes the SFW safety check first. With no provider signed in, each slot gets a
free designed card, so the edit never waits on a paid service.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..direction.models import BeatKind, DirectedScript
from ..safety import check_generation_prompt
from .images import generate_image, pick_provider, visuals_config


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
        if beat.broll and Path(beat.broll).is_file() and not overwrite:
            res.skipped.append(f"beat {i + 1}: already has {Path(beat.broll).name}")
            continue
        subject = beat.visual_proof or beat.broll or beat.on_screen or beat.vo
        prompt = f"Vertical video b-roll for: {subject}"
        if beat.visual == "motion" and beat.motion is not None:   # drawn in code, free and local
            from ..motion import render_motion

            scene = beat.motion.model_copy(update={"width": 1280, "height": 720,
                                                   "duration_sec": max(beat.motion.duration_sec,
                                                                       beat.est_duration())})
            try:
                path = render_motion(scene, out / f"broll_{i + 1:02d}.mp4")
                beat.broll = str(Path(path).resolve())
                res.made.append((i + 1, str(path), f"motion:{scene.renderer}"))
                continue
            except Exception as exc:  # noqa: BLE001  renderer missing here: fall back to the free card
                res.skipped.append(f"beat {i + 1}: {scene.renderer} scene failed ({str(exc)[:120]}), "
                                   "used a card")
                path, used = generate_image(prompt, out / f"broll_{i + 1:02d}.png", provider="local",
                                            title=beat.motion.title or subject, cfg=cfg)
                beat.broll = str(Path(path).resolve())
                res.made.append((i + 1, str(path), used))
                continue
        if beat.visual == "slide":                     # facts and numbers: a free designed card
            path, used = generate_image(prompt, out / f"broll_{i + 1:02d}.png", provider="local",
                                        title=beat.visual_proof or beat.on_screen or subject, cfg=cfg)
            beat.broll = str(Path(path).resolve())
            res.made.append((i + 1, str(path), used))
            continue
        if policy is not None:
            check_generation_prompt(prompt, policy)
        try:
            path, used = generate_image(prompt, out / f"broll_{i + 1:02d}.png", provider=used_provider,
                                        aspect="16:9", title=subject, cfg=cfg)
        except Exception as exc:  # noqa: BLE001  a paid provider failed: fall back to the free card
            res.skipped.append(f"beat {i + 1}: {used_provider} failed ({str(exc)[:120]}), used a card")
            path, used = generate_image(prompt, out / f"broll_{i + 1:02d}.png", provider="local",
                                        title=subject, cfg=cfg)
        if (clips or beat.visual == "clip") and used != "local":
            from .clips import omni_clip
            from .look import with_look

            clip = omni_clip(with_look(f"Slow, smooth camera move. {subject}", cfg.get("look")),
                             out / f"broll_{i + 1:02d}.mp4",
                             first_frame=path, aspect="16:9")
            path, used = clip, "gemini_omni"
        beat.broll = str(Path(path).resolve())
        res.made.append((i + 1, str(path), used))
    return res
