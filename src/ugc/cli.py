"""Command-line interface for the UGC automation pipeline."""
from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import config, pipeline, store
from .app.cli import Studio
from .models import Status
from .registry import available
from .safety import load_policy
from .stage3d.cli import app as stage_app

app = typer.Typer(help="Make short videos: idea, script, shots, pictures, finished file. New here? Run: ugc app",
                  cls=Studio, no_args_is_help=True)
app.add_typer(stage_app, name="stage")
console = Console()


@app.command()
def channels() -> None:
    """List configured channels."""
    table = Table("key", "name", "persona", "publisher", "approval")
    for key, ch in config.channels().items():
        table.add_row(
            key,
            ch.get("display_name", ""),
            ch.get("persona", ""),
            ch.get("publisher", ""),
            "required" if ch.get("require_approval") else "auto",
        )
    console.print(table)


@app.command()
def providers() -> None:
    """Show configured providers and all registered (swappable) options."""
    from . import assets, publish, trends  # noqa: F401  (force provider registration)

    console.print("[bold]Configured:[/bold]", config.providers())
    for cap in ["trends", "script", "image", "lipsync", "motion", "tts", "publisher"]:
        console.print(f"[bold]{cap}[/bold] registered: {available(cap) or '(import on use)'}")


@app.command()
def doctor() -> None:
    """Check which API keys are present (so you know what can run)."""
    keys = [
        "ANTHROPIC_API_KEY", "REPLICATE_API_TOKEN", "FAL_KEY", "GEMINI_API_KEY",
        "HEYGEN_API_KEY", "ELEVENLABS_API_KEY", "YOUTUBE_API_KEY",
        "IG_ACCESS_TOKEN", "IG_BUSINESS_ACCOUNT_ID", "OPENAI_API_KEY",
    ]
    table = Table("env var", "present")
    for k in keys:
        table.add_row(k, "[green]yes[/green]" if config.env(k) else "[red]no[/red]")
    console.print(table)
    from .auth import status

    signin = Table("service", "signed in with")
    for name, how in status().items():
        signin.add_row(name, how)
    console.print(signin)
    from .motion import availability

    motion = Table("motion renderer", "ready")
    for name, reason in availability().items():
        motion.add_row(name, "[green]yes[/green]" if reason is None else f"[red]{reason}[/red]")
    console.print(motion)


@app.command()
def policy(channel: str) -> None:
    """Show the resolved SFW policy for a channel (base floor + profile)."""
    ch = config.channel(channel)
    console.print(load_policy(ch["policy_profile"]))


@app.command()
def trends(channel: str, limit: int = 10) -> None:
    """Fetch current trends for a channel's niche (real APIs)."""
    from . import trends as trend_mod

    ch = config.channel(channel)
    for t in trend_mod.find_trends(ch.get("niche", ""), limit=limit):
        console.print(f"[{t.source}] {t.score:>5.0f}  {t.title}  {' '.join(t.hashtags)}")


@app.command()
def run(
    channel: str,
    video_mode: str = typer.Option("lipsync", help="lipsync | motion"),
    auto_publish: bool = typer.Option(False, help="Publish immediately if not gated."),
) -> None:
    """Run the full pipeline for a channel."""
    item = pipeline.run(channel, video_mode=video_mode, auto_publish=auto_publish)
    console.print(f"[green]Done[/green] id={item.id} status={item.status.value} "
                  f"video={item.final_video}")


@app.command()
def review(status: str = "pending_review", channel: str | None = None) -> None:
    """List items (default: those pending review)."""
    items = store.list_items(status=Status(status), channel=channel)
    table = Table("id", "channel", "status", "hook", "video")
    for it in items:
        table.add_row(
            it.id, it.channel, it.status.value,
            (it.script.hook if it.script else "")[:40], it.final_video or "",
        )
    console.print(table)


@app.command()
def approve(item_id: str, publish: bool = typer.Option(False, help="Publish after approving.")) -> None:
    """Approve a pending item (and optionally publish it)."""
    item = pipeline.approve(item_id)
    console.print(f"[green]Approved[/green] {item.id}")
    if publish:
        item = pipeline.stage_publish(item)
        console.print(f"[green]Published[/green] {item.id} -> {item.published_ref}")


@app.command()
def publish(item_id: str) -> None:
    """Publish an approved item."""
    item = store.get(item_id)
    if not item:
        raise typer.BadParameter(f"No item {item_id}")
    item = pipeline.stage_publish(item)
    console.print(f"[green]Published[/green] {item.id} -> {item.published_ref}")


# ── Creative direction + editor ──────────────────────────────────────────────


@app.command("analyze-reel")
def analyze_reel_cmd(
    video: str,
    transcribe: bool = typer.Option(False, help="Transcribe with faster-whisper for hook + pace."),
    out: str | None = typer.Option(None, help="Folder for breakdown.json and keyframes."),
) -> None:
    """Break down a reference reel (shots, pacing, dead air, loudness, hook). Free, local."""
    from .direction.breakdown import analyze_reel

    bd = analyze_reel(video, out_dir=out, transcribe=transcribe)
    console.print(bd.style_notes(), markup=False)
    console.print(f"Loudness: {bd.loudness_lufs} LUFS · keyframes: {len(bd.keyframes)}")


@app.command()
def direct(
    channel: str,
    brief: str = typer.Option("", help="What the video is about, in your words."),
    outline: str | None = typer.Option(None, help="Hand-written YAML/JSON outline (no API call)."),
    style_ref: str | None = typer.Option(None, help="breakdown.json from analyze-reel to match."),
    template: str = typer.Option("split_listicle", help="split_listicle | talking_head"),
    premium: bool = typer.Option(False, help="Use the premium script model."),
    out: str | None = typer.Option(None, help="Where to save the directed script JSON."),
) -> None:
    """Write and direct a script (beats, on-screen text, shots), then review it."""
    from .direction.models import ReelBreakdown, Template
    from .direction.review import review_script
    from .direction.writer import direct_script, load_outline, save_script

    ch = config.channel(channel)
    if outline:
        script = load_outline(outline)
        policy = load_policy(ch["policy_profile"])
        from .safety import check_generation_prompt

        check_generation_prompt(script.all_text(), policy)
        review = review_script(script, max_duration_sec=int(ch.get("max_duration_sec", 60)))
    else:
        from .trends import pick_top

        ref = (ReelBreakdown.model_validate_json(Path(style_ref).read_text(encoding="utf-8"))
               if style_ref else None)
        trend = None if brief else pick_top(ch.get("niche", ""))
        script, review = direct_script(
            channel_cfg=ch, persona_cfg=config.persona(ch["persona"]),
            policy=load_policy(ch["policy_profile"]), trend=trend, brief=brief,
            template=Template(template), style_ref=ref, premium=premium,
        )
    path = save_script(script, out or config.workspace() / f"directed_{store.new_id()}.json")
    console.print(review.summary(), markup=False)
    console.print(f"[green]Saved[/green] {path}")


@app.command("review-script")
def review_script_cmd(path: str, max_sec: int = 60) -> None:
    """Score a directed script for hook, pacing, structure and CTA. Free, local."""
    from .direction.review import review_script
    from .direction.writer import load_outline

    console.print(review_script(load_outline(path), max_duration_sec=max_sec).summary(), markup=False)


@app.command()
def edit(
    footage: str,
    script: str = typer.Option(..., help="Directed script (.json/.yaml)."),
    out: str | None = typer.Option(None, help="Output folder (default: content/edit_<id>)."),
    template: str | None = typer.Option(None, help="Override the script's template."),
    grade: str = typer.Option("none", help="none | warm | golden_hour | cool | punchy | cinematic"),
    lut: str | None = typer.Option(None, help="A .cube LUT applied after the grade."),
    music: str | None = typer.Option(None, help="Background music, ducked under the voice."),
    cut_silence: bool = typer.Option(True, help="Remove pauses (jump cuts)."),
    transcribe: bool | None = typer.Option(None, help="Force (or disable) faster-whisper captions."),
    openfilm: bool = typer.Option(True, help="Also write an OpenFilm project to edit by hand."),
    font: str | None = typer.Option(None, help="Bold .ttf/.otf for titles and captions."),
    sound: bool = typer.Option(False, help="Add whoosh/pop/ding effects on the beats (free)."),
    progress: bool = typer.Option(False, help="Show a progress bar with markers for promised beats."),
    broll: bool = typer.Option(False, help="Generate b-roll pictures first (ugc visuals)."),
) -> None:
    """Edit raw talking footage into a finished 1080x1920 video from a directed script."""
    from .direction.models import Template
    from .direction.writer import load_outline
    from .editor import Style
    from .editor import edit as run_edit

    ds = load_outline(script)
    style = Style(template=Template(template) if template else ds.template, grade=grade, lut=lut,
                  music=music, font=font, sound_design=sound, progress_bar=progress)
    dest = out or str(config.workspace() / f"edit_{store.new_id()}")
    if broll:
        from .visuals.broll import fill_broll

        made = fill_broll(ds, Path(dest) / "broll")
        ds = made.script
        for b, _path, used in made.made:
            console.print(f"b-roll beat {b}: {used}", markup=False)
    res = run_edit(footage, ds, dest, style=style, cut_silence=cut_silence, transcribe=transcribe,
                   openfilm=openfilm)
    for note in res.notes:
        console.print(note, style="yellow", markup=False)
    console.print(f"[green]Done[/green] {res.duration:.1f}s · captions: {res.captions_source}")
    if res.video:
        console.print(f"Video: {res.video}")
    if res.openfilm_dir:
        console.print(f"OpenFilm project: {res.openfilm_dir}  (npx -y openfilm@latest open <folder>)")


@app.command()
def visuals(
    script: str,
    out: str | None = typer.Option(None, help="Folder for the pictures (default: next to the script)."),
    provider: str = typer.Option("auto", help="auto | gemini | openai | local (free)."),
    clips: bool = typer.Option(False, help="Also animate each picture with Gemini Omni Flash (paid)."),
    channel: str | None = typer.Option(None, help="Channel whose safety policy to apply."),
) -> None:
    """Make b-roll pictures for a directed script and save a copy that points at them."""
    from .direction.writer import load_outline, save_script
    from .visuals.broll import fill_broll

    ds = load_outline(script)
    policy = load_policy(config.channel(channel)["policy_profile"]) if channel else None
    dest = Path(out) if out else Path(script).with_suffix("").parent / (Path(script).stem + "_broll")
    res = fill_broll(ds, dest, policy=policy, provider=provider, clips=clips)
    for b, path, used in res.made:
        console.print(f"beat {b}: {used} -> {path}", markup=False)
    for note in res.skipped:
        console.print(note, style="yellow", markup=False)
    saved = save_script(res.script, dest / "directed_script.json")
    console.print(f"[green]Saved[/green] {saved}")


@app.command()
def crew(
    channel: str,
    brief: str = typer.Option(..., help="What the video is about, in your words."),
    footage: str | None = typer.Option(None, help="Raw talking footage; without it the run stops at the script."),
    style_ref: str | None = typer.Option(None, help="breakdown.json from analyze-reel to match."),
    template: str | None = typer.Option(None, help="split_listicle | talking_head"),
    grade: str = typer.Option("none", help="Colour grade for the first render."),
    music: str | None = typer.Option(None, help="Background music, ducked under the voice."),
    out: str | None = typer.Option(None, help="Output folder."),
) -> None:
    """Opus director + Sonnet crew: plan, write, blind-review, edit, inspect. Prints the cost."""
    from .direction.models import ReelBreakdown
    from .studio import produce

    ref = (ReelBreakdown.model_validate_json(Path(style_ref).read_text(encoding="utf-8"))
           if style_ref else None)
    dest = out or str(config.workspace() / f"crew_{store.new_id()}")
    report = produce(channel=channel, brief=brief, footage=footage, out_dir=dest, style_ref=ref,
                     template=template, grade=grade, music=music)
    console.print(f"Script approved: {report['script_approved']} after {len(report['rounds'])} round(s)",
                  markup=False)
    if "ship" in report:
        console.print(f"Director verdict: {'ship' if report['ship'] else 'needs fixes'} "
                      f"({report['frames_ok']}/{report['frames_checked']} frames clean)", markup=False)
        for fix in report["verdict"].get("fixes", []):
            console.print(f"  fix: {fix}", style="yellow", markup=False)
    console.print(f"Cost of this run: ${report['usage']['cost_usd']:.2f}", markup=False)
    console.print(f"[green]Report[/green] {dest}/crew_report.json")


@app.command("lyric-video")
def lyric_video(
    audio: str,
    lyrics: str = typer.Option(..., help="Lyrics file: plain lines (one word per beat) or LRC [mm:ss.xx]."),
    license: str = typer.Option(..., help="own | cc0 | public-domain | cc-by | cc-by-sa (nothing else)."),
    credit: str = typer.Option("", help="Credit line; required for CC BY / BY-SA music."),
    title: str = typer.Option("", help="Title card shown before the first word."),
    palette: str = typer.Option("neon", help="neon | rose | mono"),
    bpm: float | None = typer.Option(None, help="Tempo if you know it; found from the track otherwise."),
    start: float = typer.Option(0.0, help="Start this many seconds into the track."),
    duration: float | None = typer.Option(None, help="Length in seconds (default: to the end)."),
    out: str | None = typer.Option(None, help="Output .mp4 path."),
) -> None:
    """Kinetic lyric music video: words land on the beat over a moving grid. Free, local."""
    from .editor.lyric_video import render_lyric_video

    dest = out or str(config.workspace() / f"lyric_{store.new_id()}.mp4")
    res = render_lyric_video(audio, Path(lyrics).read_text(encoding="utf-8"), dest, license=license,
                             credit=credit, title=title, palette=palette, bpm=bpm, start=start,
                             duration=duration)
    for note in res.notes:
        console.print(note, markup=False)
    if res.quality is not None:
        for r in res.quality.failed:
            console.print(f"{r.id} {r.title}: {r.detail}", style="yellow", markup=False)
    if res.credit:
        console.print(f"Put this in the caption too: Music: {res.credit}", style="yellow", markup=False)
    console.print(f"[green]Video[/green] {res.video}")


@app.command()
def motion(
    renderer: str = typer.Option(..., help="three (3D drawn in code) or manim (numbers, charts, steps)"),
    kind: str = typer.Option(..., help="three: windows | debris | bars; manim: counter | bars | steps"),
    title: str = "",
    subtitle: str = "",
    values: str = typer.Option("", help="comma-separated numbers, e.g. 3,5,2,8"),
    labels: str = typer.Option("", help="comma-separated labels, e.g. Mon,Tue,Wed"),
    seconds: float = 4.0,
    wide: bool = typer.Option(False, help="1280x720 instead of vertical 1080x1920"),
    out: str = "out/motion.mp4",
) -> None:
    """Render one motion scene drawn in code (free, local), then check it was delivered as asked."""
    from .motion import MotionScene, render_motion
    from .quality import check_delivery

    w, h = (1280, 720) if wide else (1080, 1920)
    scene = MotionScene(renderer=renderer, kind=kind, title=title, subtitle=subtitle,
                        values=[float(v) for v in values.split(",") if v.strip()],
                        labels=[s.strip() for s in labels.split(",") if s.strip()],
                        duration_sec=seconds, width=w, height=h)
    path = render_motion(scene, out)
    result = check_delivery(path, target_sec=seconds, size=(w, h))[0]
    console.print(f"[green]{path}[/green]  {result.id} {result.status}: {result.detail}", markup=True)


@app.command("validate-script")
def validate_script_cmd(path: str, max_sec: int = 90, brief: str = "") -> None:
    """Gate a directed script before generating anything: length, visual = proof, AI-visual
    budget, unsourced numbers and machine-sounding lines. Free, local."""
    from .direction.validate import validate_script
    from .direction.writer import load_outline

    problems = validate_script(load_outline(path), max_total_sec=max_sec, brief=brief)
    for p in problems:
        where = f"beat {p.beat + 1}: " if p.beat is not None else ""
        console.print(f"[{p.level}] {where}{p.message}", markup=False)
    errors = sum(p.level == "error" for p in problems)
    console.print("[green]Valid[/green]" if not errors else f"[red]{errors} error(s)[/red]")
    raise typer.Exit(1 if errors else 0)


@app.command("quality-rules")
def quality_rules() -> None:
    """The house quality rules the director, reviewers and inspectors check against."""
    from .quality import RULES

    table = Table("id", "rule", "checked by", "passes when")
    for r in RULES:
        table.add_row(r.id, r.title, "code" if r.kind == "measured" else "model review", r.check)
    console.print(table)


@app.command("plan-shots")
def plan_shots_cmd(
    script: str = typer.Argument(..., help="Directed script (.json/.yaml)."),
    music: str | None = typer.Option(None, help="Your own or free-licensed track; cuts snap to its beat."),
    speaker: str | None = typer.Option(None, help="Talking-head footage the speaker shots cut from."),
    screen: str | None = typer.Option(None, help="Screen recording for proof shots."),
    crew: bool = typer.Option(False, help="Let the crew lead (Opus) rewrite the plan; workers fill in prompts."),
    genre: str = typer.Option("explainer", help="explainer | technique | story | music (stories show no technique labels)."),
    out: str = typer.Option("content/shot_plan.json", help="Where to save the plan (JSON)."),
    render: str | None = typer.Option(None, help="Also render the plan to this .mp4."),
    width: int = 1080,
    height: int = 1920,
) -> None:
    """The director picks a tool, layers and a camera move for every shot, from what runs here."""
    from .direction.writer import load_outline
    from .director import plan_shots, render_plan
    from .director.checks import check_plan

    s = load_outline(script)
    footage = {"speaker": speaker or "", "screen": screen or ""}
    log: list[str] = []
    if crew:
        from .director.crew import Crew
        from .director.lead import direct

        plan, log = direct(s, Crew(), music=music, footage=footage, width=width, height=height,
                           genre=genre)
    else:
        plan = plan_shots(s, music=music, footage=footage, width=width, height=height,
                          genre=genre)
    table = Table("#", "time", "tool (layers)", "camera", "into next", "technique", "made by")
    for sh in plan.shots:
        tools = " + ".join(layer.tool for layer in sh.layers)
        table.add_row(str(sh.index + 1), f"{sh.start:.2f}-{sh.end:.2f}", tools,
                      f"{sh.camera.move} {sh.camera.strength:.2f}", sh.transition, sh.technique,
                      sh.worker or "-")
    console.print(table)
    for note in [*plan.notes, *log]:
        console.print(f"- {note}", markup=False)
    for r in check_plan(plan):
        console.print(f"{r.id} {r.status}: {r.detail}", markup=False)
    console.print(f"Saved {plan.save(out)}")
    if render:
        console.print(f"Rendered {render_plan(plan, render)}")


@app.command("render-shots")
def render_shots_cmd(plan: str, out: str = "content/shots.mp4") -> None:
    """Render a shot plan (JSON) to an mp4. Tools that can't run here fall back to free ones."""
    from .director import ShotPlan, render_plan

    console.print(f"Rendered {render_plan(ShotPlan.load(plan), out)}")


@app.command("crew-status")
def crew_status_cmd() -> None:
    """Who is in the crew, how each member runs here (sign-in or key), and what it uses up."""
    from .director import tool_status
    from .director.crew import Crew

    table = Table("member", "runs via", "uses", "why not")
    for name, row in Crew().status().items():
        table.add_row(name, row["backend"] or "-", row["uses"] or "-", row["why_not"] or "")
    console.print(table)
    tools = Table("visual tool", "ready")
    for name, why in tool_status().items():
        tools.add_row(name, "[green]yes[/green]" if why is None else f"[red]{why}[/red]")
    console.print(tools)


if __name__ == "__main__":
    app()
