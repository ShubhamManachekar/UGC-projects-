"""`ugc stage`: the 3D sets and the mascot from the command line, and the check for a new set."""
from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from . import blender, catalog, cutout, render
from .models import STAGE_MOVES, StageScene

console = Console()
app = typer.Typer(help="3D sets and the mascot, rendered with Blender.")

SET = typer.Option("study", "--set", help="Where it happens. See `ugc stage list`.")
WHO = typer.Option("", "--who", help="jugnu, mitti, siyar or none. Empty is the channel's own mascot.")
EMOTION = typer.Option("curious", help="How the mascot feels.")
EMOTION_TO = typer.Option("", help="What that turns into.")
LIGHT = typer.Option("", help="Light look. Empty is the set's own.")
LIGHT_TO = typer.Option("", help="The look it changes to.")
CAMERA = typer.Option("push_in", help="Camera move.")
FRAMING = typer.Option("wide", help="wide, medium or close.")
PICTURE = typer.Option(Path("content/look.jpg"), help="Where to save the picture.")
CLIP = typer.Option(Path("content/stage.mp4"), help="Where to save the clip.")
PACK = typer.Option(Path("mascot_pack.zip"), help="Where to save it.")
LENGTH = typer.Option(3.0, min=0.2, max=30.0, help="Seconds.")


@app.callback(invoke_without_command=True)
def about(ctx: typer.Context) -> None:
    """What is ready on this PC, and how to get what isn't."""
    if ctx.invoked_subcommand:
        return
    why, found = blender.available(), blender.find()
    if why or not found:
        console.print(escape(why or "Blender isn't here."))
    else:
        console.print(f"{found[1]} is ready, on {render.device() or 'the processor (no graphics card that Blender can use)'}.")
        size = render.final_quality()
        console.print(f"Videos are rendered at {render.QUALITIES[size].about}.")
    who = catalog.default_character()
    name = catalog.CHARACTERS[who]["name"]
    console.print(f"The mascot is {name}. "
                  + ("Its pack is here." if cutout.has_any(who) else escape(cutout.available() or "Blender draws its pictures when needed.")))


@app.command("list")
def list_all() -> None:
    """Every set, emotion, light look and camera move."""
    table = Table("set", "what it is", "its own light")
    for key, info in catalog.sets().items():
        table.add_row(key, f"{info['name']}. {info['about']}", info["light"])
    console.print(table)
    for title, names in (("Mascots", catalog.CHARACTERS), ("Light", catalog.LIGHTS), ("Camera", catalog.MOVES),
                         ("Framing", catalog.FRAMING), ("Emotions", catalog.emotions())):
        console.print(f"[bold]{title}:[/bold] {', '.join(names)}")


def _scene(**kw: str) -> StageScene:
    from pydantic import ValidationError

    if kw["character"]:
        kw["character"] = "" if kw["character"] == "none" else kw["character"]
    else:
        kw["character"] = catalog.default_character()
    try:
        return StageScene.model_validate(kw)
    except ValidationError as exc:
        raise typer.BadParameter("; ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())) from exc


@app.command()
def look(set_name: str = SET, who: str = WHO, emotion: str = EMOTION, emotion_to: str = EMOTION_TO, light: str = LIGHT,
         light_to: str = LIGHT_TO, camera: str = CAMERA, framing: str = FRAMING, length: float = LENGTH,
         out: Path = PICTURE) -> None:
    """One quick picture of a shot."""
    scene = _scene(set=set_name, character=who, emotion=emotion, emotion_to=emotion_to, light=light, light_to=light_to,
                   camera=camera, framing=framing)
    console.print(f"Saved {_run(lambda: render.render_still(scene, length, out))}", markup=False)


@app.command("render")
def render_cmd(set_name: str = SET, who: str = WHO, emotion: str = EMOTION, emotion_to: str = EMOTION_TO,
               light: str = LIGHT, light_to: str = LIGHT_TO, camera: str = CAMERA, framing: str = FRAMING,
               length: float = LENGTH,
               quality: str = typer.Option("auto", help="preview, auto, fast, good or best."),
               out: Path = CLIP) -> None:
    """One shot as a clip. Stop it with Ctrl+C; the same command carries on."""
    if quality not in ("preview", *render.FINAL):
        raise typer.BadParameter(f"{quality} isn't one of preview, {', '.join(render.FINAL)}.")
    scene = _scene(set=set_name, character=who, emotion=emotion, emotion_to=emotion_to, light=light, light_to=light_to,
                   camera=camera, framing=framing)
    console.print(f"Saved {_run(lambda: render.render_clip(scene, length, out, quality=quality))}", markup=False)


@app.command()
def check(set_name: str = typer.Argument(..., help="A set's file name without .py.")) -> None:
    """Try every camera move in a set and say where something stands in front of the lens."""
    scene = StageScene(set=set_name, camera="static", amount=1.3)
    job = {**render.shot_for(scene, 4.0, "preview").job, "do": "check", "moves": list(STAGE_MOVES),
           "out": str(render.home())}
    said = _run(lambda: blender.run(job))
    blocked = next((e["blocked"] for e in said if "blocked" in e), [])
    for row in blocked:
        console.print(f"Blocked: {row}", markup=False)
    if blocked:
        raise typer.Exit(1)
    console.print(f"{set_name}: the mascot is in view through all {len(STAGE_MOVES)} camera moves.")


@app.command()
def pack(file: Path, who: str = WHO) -> None:
    """Add the mascot's ready-made pictures, so it can stand in front of a picture without Blender."""
    try:
        n = cutout.add_pack(file, who)
    except (OSError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"{n} pictures added.")


@app.command("make-pack")
def make_pack(files: list[Path], out: Path = PACK) -> None:
    """Make one small pack from the big PNG zips the mascot was rendered to."""
    console.print(f"{cutout.make_pack(files, out)} pictures in {out}", markup=False)


def _run(work):
    try:
        return work()
    except blender.BlenderError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
