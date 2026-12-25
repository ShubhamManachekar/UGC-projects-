"""Pipeline orchestrator: trend -> script -> assets -> assemble -> review -> publish.

Every stage uses a real provider. A stage that needs a missing key raises a clear error
(no mock fallback). The approval gate is honored per channel (`require_approval`).
"""
from __future__ import annotations

from pathlib import Path

from . import assets as _assets  # noqa: F401  (registers asset providers)
from . import config, store, trends
from . import publish as _publish  # noqa: F401  (registers publishers)
from .assembly import assemble
from .models import Assets, ContentItem, Status
from .registry import get_provider
from .safety import check_persona, check_publish, load_policy
from .scripts import write_script
from .utils import item_dir


def _persona_prompt(item: ContentItem) -> str:
    sc = item.script
    if sc and sc.shot_list:
        return "; ".join(sc.shot_list[:2])
    return "natural pose, talking to camera, vertical portrait"


def create_item(channel: str) -> ContentItem:
    config.channel(channel)  # validate
    item = ContentItem(id=store.new_id(), channel=channel)
    store.save(item)
    return item


def stage_trend(item: ContentItem) -> ContentItem:
    ch = config.channel(item.channel)
    trend = trends.pick_top(ch.get("niche", ""))
    if not trend:
        raise RuntimeError("No trends found for niche. Check trend provider keys / connectivity.")
    item.trend = trend
    item.status = Status.TREND_PICKED
    store.save(item)
    return item


def stage_script(item: ContentItem) -> ContentItem:
    ch = config.channel(item.channel)
    persona_cfg = config.persona(ch["persona"])
    policy = load_policy(ch["policy_profile"])
    check_persona(persona_cfg, policy)

    assert item.trend is not None, "Run trend stage first."
    if config.providers().get("script", {}).get("director"):
        # Director mode: beats + shots + on-screen text, reviewed, saved beside the item.
        from .direction.writer import direct_script, save_script

        directed, review = direct_script(
            channel_cfg=ch, persona_cfg=persona_cfg, policy=policy, trend=item.trend,
            template=config.providers()["script"].get("template", "split_listicle"),
        )
        save_script(directed, item_dir(config.workspace(), item.id) / "directed_script.json")
        item.notes.append(f"Director review: {review.score}/100")
        item.script = directed.to_script()
    else:
        item.script = write_script(
            channel_cfg=ch, persona_cfg=persona_cfg, trend=item.trend, policy=policy
        )
    item.status = Status.SCRIPTED
    store.save(item)
    return item


def stage_assets(item: ContentItem, video_mode: str = "lipsync") -> ContentItem:
    ch = config.channel(item.channel)
    persona_cfg = config.persona(ch["persona"])
    policy = load_policy(ch["policy_profile"])
    check_persona(persona_cfg, policy)
    prov = config.providers()
    ws = item_dir(config.workspace(), item.id)

    assert item.script is not None, "Run script stage first."

    # 1) Persona image.
    img_cfg = prov.get("image", {})
    image_provider = get_provider("image", img_cfg.get("provider", "flux_replicate"))
    image_path = image_provider.generate(
        prompt=_persona_prompt(item),
        persona_cfg=persona_cfg,
        out_path=ws / "persona.png",
        target_resolution=int(img_cfg.get("target_resolution", 2160)),
    )

    # 2) Voiceover.
    tts_cfg = prov.get("tts", {})
    voice_id = tts_cfg.get("voice_id") or persona_cfg.get("voice_id") or ""
    tts_provider = get_provider("tts", tts_cfg.get("provider", "elevenlabs"))
    audio_path = tts_provider.synthesize(
        text=item.script.voiceover, voice_id=voice_id, out_path=ws / "voice.mp3"
    )

    # 3) Video clip — lip-sync (talking) or motion (dance/trend).
    clips: list[str] = []
    if video_mode == "lipsync":
        lip = get_provider("lipsync", prov.get("lipsync", {}).get("provider", "heygen"))
        clip = lip.render(
            image_path=Path(image_path), audio_path=Path(audio_path), out_path=ws / "clip.mp4"
        )
        clips.append(str(clip))
    else:
        mcfg = prov.get("motion", {})
        motion = get_provider("motion", mcfg.get("provider", "kling"))
        clip = motion.render(
            image_path=Path(image_path),
            prompt=item.script.hook,
            duration_sec=int(mcfg.get("default_clip_sec", 5)),
            out_path=ws / "clip.mp4",
        )
        clips.append(str(clip))

    item.assets = Assets(
        persona_image=str(image_path), voiceover_audio=str(audio_path), clips=clips
    )
    item.status = Status.ASSETS_READY
    store.save(item)
    return item


def stage_assemble(item: ContentItem) -> ContentItem:
    prov = config.providers().get("assembly", {})
    ws = item_dir(config.workspace(), item.id)
    out = assemble(
        clips=[Path(c) for c in item.assets.clips],
        voiceover=Path(item.assets.voiceover_audio) if item.assets.voiceover_audio else None,
        out_path=ws / "final.mp4",
        fps=int(prov.get("fps", 30)),
        captions=bool(prov.get("captions", True)),
    )
    item.final_video = str(out)
    item.status = Status.ASSEMBLED
    store.save(item)
    return item


def stage_gate(item: ContentItem) -> ContentItem:
    ch = config.channel(item.channel)
    if ch.get("require_approval", False):
        item.status = Status.PENDING_REVIEW
    else:
        item.status = Status.APPROVED
    store.save(item)
    return item


def stage_publish(item: ContentItem) -> ContentItem:
    ch = config.channel(item.channel)
    policy = load_policy(ch["policy_profile"])
    sc = item.script
    check_publish(f"{sc.caption} {' '.join(sc.hashtags)}" if sc else "", policy)

    publisher = get_provider("publisher", ch["publisher"])
    item.published_ref = publisher.publish(item)
    item.status = Status.PUBLISHED
    store.save(item)
    return item


def approve(item_id: str) -> ContentItem:
    item = store.get(item_id)
    if not item:
        raise KeyError(f"No item {item_id}")
    if item.status != Status.PENDING_REVIEW:
        raise RuntimeError(f"Item {item_id} is {item.status.value}, not pending_review.")
    item.status = Status.APPROVED
    store.save(item)
    return item


def run(channel: str, *, video_mode: str = "lipsync", auto_publish: bool = False) -> ContentItem:
    """Run the full pipeline end-to-end. Stops at the gate unless auto_publish and approved."""
    item = create_item(channel)
    try:
        stage_trend(item)
        stage_script(item)
        stage_assets(item, video_mode=video_mode)
        stage_assemble(item)
        stage_gate(item)
        if item.status == Status.APPROVED and auto_publish:
            stage_publish(item)
    except Exception as exc:  # persist failure for inspection
        item.error = f"{type(exc).__name__}: {exc}"
        item.status = Status.FAILED
        store.save(item)
        raise
    return item
