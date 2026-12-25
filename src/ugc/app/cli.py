"""The plain commands, and headings for all the others in `ugc --help`.

`Studio` is the only hook in the main command line: it adds these commands to whatever is
registered there and sorts everything under headings. The commands use the same code as the
screens, so a video started in one can be carried on in the other.
"""
from __future__ import annotations

import sys
import time
import webbrowser
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from typer.core import TyperGroup

console = Console()

START, MAKE, CHECK, AUTO = "Start here", "One step at a time", "Look things up", "Automatic pipeline"
HEADINGS = {
    **dict.fromkeys(("app", "new", "next", "videos", "status"), START),
    **dict.fromkeys(("analyze-reel", "direct", "crew", "plan-shots", "render-shots", "visuals", "motion", "stage", "edit", "lyric-video"), MAKE),
    **dict.fromkeys(("review-script", "validate-script", "quality-rules", "doctor", "crew-status", "providers", "channels",
                     "policy"), CHECK),
    **dict.fromkeys(("trends", "run", "review", "approve", "publish"), AUTO),
}
STEP_WORDS = {"idea": "say what it's about", "script": "write the script", "shots": "look over the shots",
              "pictures": "make the pictures", "preview": "make the video", "finish": "post it yourself"}


class Studio(TyperGroup):
    """The `ugc` command with the plain commands in front."""

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        for stream in (sys.stdout, sys.stderr):      # output sent to a file on Windows can't hold ₹ or Hindi
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="replace")
        plain = typer.Typer()
        for name, fn in (("app", open_app), ("new", new), ("next", next_step), ("videos", list_videos),
                         ("status", status)):
            plain.command(name)(fn)
        every = {**typer.main.get_command(plain).commands, **self.commands}
        for name, command in every.items():
            command.rich_help_panel = HEADINGS.get(name, MAKE)
        order = [START, MAKE, CHECK, AUTO]
        self.commands = dict(sorted(every.items(), key=lambda c: order.index(c[1].rich_help_panel)))

    def list_commands(self, ctx: Any) -> list[str]:
        return list(self.commands)


def open_app(
    port: int = typer.Option(8765, help="Used if it's free; otherwise the next one that is."),
    browser: bool = typer.Option(True, help="Open it in your browser."),
) -> None:
    """Open the app in your browser. Only this computer can reach it."""
    from . import server

    running = server.already_open()
    if running:
        console.print("It's already open. Showing it again.")
        if browser:
            webbrowser.open(running)
        return
    srv = server.start(port)
    console.print(f"[bold]UGC studio is open[/bold] at {srv.link}", soft_wrap=True)
    console.print("Only this computer can open it. Keep this window open while you work; press Ctrl+C to close.")
    if browser:
        webbrowser.open(srv.link)
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        srv.app.close()
        srv.server_close()
        server.forget()
        console.print("Closed. Your videos are saved.")


def status(quick: bool = typer.Option(False, "--quick", help="Only what's missing.")) -> None:
    """What's signed in, what's installed, and how to get the rest."""
    from .services import READY, collect

    marks = {READY: "[green]Ready[/green]", "needs_sign_in": "[yellow]Not signed in[/yellow]",
             "not_installed": "[yellow]Not installed[/yellow]"}
    table = Table.grid(padding=(0, 2))
    for row in collect():
        if quick and row["state"] == READY:
            continue
        what = f"[bold]{escape(row['name'])}[/bold]  {escape(row['use'].replace('`', ''))}"
        if row["fix"]:
            what += f"\n[dim]{escape(row['fix'].replace('`', ''))}[/dim]"
        table.add_row(marks[row["state"]], what)
    console.print(table)


def list_videos() -> None:
    """Your videos and what each one needs next."""
    from .api import App

    rows = App(owner=False).list_videos()
    if not rows:
        console.print('Nothing here yet. Start one with: ugc new "what it\'s about"')
        return
    table = Table("video", "next", "length", "id", box=None, pad_edge=False)
    for v in rows:
        table.add_row(escape(v["title"]), STEP_WORDS[v["next"]], f"{v['seconds']:.0f}s" if v["seconds"] else "",
                      v["id"])
    console.print(table)


def new(
    idea: str = typer.Argument(..., help="What the video is about, in a line."),
    script: str | None = typer.Option(None, help="A text, .json or .yaml file with your own script."),
    channel: str | None = typer.Option(None, help="Where it's going (see ugc channels)."),
    style: str = typer.Option("", help="pictures (no filming) | split_listicle | talking_head"),
) -> None:
    """Start a video."""
    from pathlib import Path

    from .api import App, Refused

    app = App(owner=False)
    try:
        video = app.create({"brief": idea, "channel": channel, "style": style or app.boot()["styles"][0]["id"]})
        if script:
            video = app.paste_script(video["id"], Path(script).read_text(encoding="utf-8"))
    except (Refused, OSError, KeyError, ValueError) as exc:
        _fail(str(exc))
    console.print(f"Started [bold]{escape(video['title'])}[/bold]. Next: {STEP_WORDS[video['next']]}.")
    console.print(f"Carry on with: ugc next {video['id']}   or see it on screen: ugc app")


def next_step(
    video: str = typer.Argument("", help="The video's id. Leave it out for the one you touched last."),
    yes: bool = typer.Option(False, "--yes", help="Accept the price without being asked."),
    pictures: str = typer.Option("local", help="Who makes the pictures: local (free) | gemini_signin | chatgpt_signin (your plan) | gemini | openai (billed)"),
) -> None:
    """Do the next step for a video. Says the price and asks before anything that costs money."""
    from . import server
    from .api import App, Refused

    if server.already_open():
        _fail("The app is open. Do the next step there, or close it first.")
    app = App()
    rows = app.list_videos()
    if not rows:
        _fail('There are no videos yet. Start one with: ugc new "what it\'s about"')
    try:
        view = app.view(video or rows[0]["id"])
        step = view["next"]
        console.print(f"[bold]{escape(view['title'])}[/bold]: {STEP_WORDS[step]}")
        if step == "shots":
            for s in view["shots"]:
                console.print(f"  {s['index'] + 1}. {s['on_screen'] or s['vo']}  ({s['tool_name']}, "
                              f"{s['camera']['name'] or 'no camera move'})", markup=False)
            if not yes and not typer.confirm("Do these shots look right?"):
                console.print("Change them on screen with: ugc app")
                return
            app.patch(view["id"], {"shots_ok": True})
            console.print("Noted. Run ugc next again to make the pictures.")
            return
        if step == "finish":
            console.print(f"It's ready: {view['takes'][0]['folder']}", markup=False, soft_wrap=True)
            return
        own = not app.quote(view["id"], "write_signin", {})["blocked"]
        writer = "write_signin" if own else "write_crew"
        job, options = {"idea": (writer, {}), "script": (writer, {}),
                        "pictures": ("pictures", {"provider": pictures}),
                        "preview": ("render", {"stand_in": "footage" not in view["uploads"]})}[step]
        quote = app.quote(view["id"], job, options)
        if quote["blocked"]:
            _fail(quote["blocked"]["text"] + " See: ugc status")
        if step == "preview" and options["stand_in"] and view["takes"] and not view["takes"][0]["old"]:
            console.print(f"There's already a draft: {view['takes'][0]['folder']}", markup=False, soft_wrap=True)
            console.print("To finish it, add your clip on screen with: ugc app")
            return
        if quote["paid"]:
            console.print(" ".join(quote["lines"]), markup=False)
            if not yes and not typer.confirm(f"This costs {quote['text']}. Go ahead?"):
                return
        elif quote["plan"]:
            console.print(" ".join(quote["lines"]), markup=False)
        started = app.run(view["id"], job, options, accept_usd=quote["high_usd"] if quote["paid"] else None)
        _follow(app, started["id"])
    except Refused as exc:
        _fail(str(exc))
    except KeyError:
        _fail("There's no video with that id. See: ugc videos")


def _follow(app, job_id: str) -> None:
    said = ""
    try:
        while True:
            job = app.jobs.get(job_id)
            if job["doing"] != said and job["state"] == "running":
                said = job["doing"]
                console.print(f"  {said}", markup=False)
            if job["state"] not in ("running", "waiting"):
                break
            time.sleep(0.3)
    except KeyboardInterrupt:
        app.jobs.close()
        console.print("Stopped.")
        raise typer.Exit(1) from None
    if job["state"] == "failed":
        _fail(f"{job['error']['what']} {job['error']['todo']}")
    view = app.view(job["video"])
    if job["step"] == "render":
        take = view["takes"][0]
        console.print(f"[green]Done.[/green] Take {take['n']}, checks {take['score']}/100")
        console.print(take["folder"], markup=False, soft_wrap=True)
        if take["stand_in"]:
            console.print("This is a draft with a stand-in for you. Add your clip in ugc app.")
    else:
        console.print("[green]Done.[/green]" + (f" It cost about ${job['spent_usd']:.2f}." if job["spent_usd"] else ""))


def _fail(text: str) -> None:
    console.print(text, style="yellow", markup=False)
    raise typer.Exit(1)
