"""Command-line interface for the UGC automation pipeline."""
from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from . import config, pipeline, store
from .models import Status
from .registry import available
from .safety import load_policy

app = typer.Typer(help="SFW UGC automation: trends -> script -> realistic video -> publish.", no_args_is_help=True)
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
        "IG_ACCESS_TOKEN", "IG_BUSINESS_ACCOUNT_ID",
    ]
    table = Table("env var", "present")
    for k in keys:
        table.add_row(k, "[green]yes[/green]" if config.env(k) else "[red]no[/red]")
    console.print(table)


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


if __name__ == "__main__":
    app()
