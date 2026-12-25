"""Videos made without filming: the director's shot plan (`ugc.director`), shown and edited here.

The shot plan is always worked out from the current script, then your own choices for a shot
(kept in `choices.json`) go on top. Pictures that cost money are made in the Pictures step and
handed to the renderer as files, so making the video itself never spends anything.

`ugc.director` is a separate piece of the project. Without it this style isn't offered.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..direction.models import DirectedScript
from ..stage3d import catalog
from . import costs, plan, stage, videos

if TYPE_CHECKING:
    from ..director.plan import ShotPlan

# tool -> (name, what it means)
TOOLS = {
    "card": ("Word card", "Big words on a dark card, drawn on this PC."),
    "three": ("3D scene", "Windows piling up, flying bits or 3D bars, drawn on this PC."),
    "blender": ("3D set", "A real room with the mascot acting in it, rendered on this PC. Takes minutes, not seconds."),
    "mascot": ("The mascot", "Stands in front of the picture."),
    "manim": ("Numbers and charts", "A counter, a bar chart or steps, drawn on this PC."),
    "picture": ("My own picture", "A photo, screenshot or clip that you add."),
    "speaker": ("Me on camera", "A clip of you that you add for this shot."),
    "screen": ("Screen recording", "A recording that you add for this shot."),
    "gemini_image": ("Gemini picture", "An AI picture, about ₹3."),
    "openai_image": ("OpenAI picture", "An AI picture, priced by OpenAI."),
    "omni_clip": ("AI video clip", "A moving clip made by Gemini."),
    "antigravity_image": ("Gemini, on your plan", ("Through your Google sign-in. About 2 minutes and 1% of a "
                          "five-hour limit for each picture.")),
    "codex_image": ("ChatGPT, on your plan", "Through your ChatGPT sign-in. Counts toward your plan's Codex limits."),
}
CAMERA = {
    "static": ("Hold still", "Calm. Lets the words land."),
    "push_in": ("Push in", "Moves closer. Says: this matters."),
    "pull_out": ("Pull out", "Moves back. Shows the bigger picture."),
    "pan_left": ("Pan left", "Slides left. Reveals what's next."),
    "pan_right": ("Pan right", "Slides right. Reveals what's next."),
    "tilt_up": ("Tilt up", "Looks up. Shows height or scale."),
    "tilt_down": ("Tilt down", "Looks down. Lands on a detail."),
    "orbit": ("Orbit", "Circles around. Makes a thing feel solid."),
    "parallax": ("Parallax", "Front and back move apart. Adds depth to a flat picture."),
    "handheld": ("Handheld", "Small shakes. Feels live and close."),
}
JOINS = {"cut": "Straight cut", "wipe": "Bright line wipes across", "light_sweep": "Band of light sweeps over",
         "whip": "Fast slide", "fade": "Soft fade"}


def available() -> bool:
    return importlib.util.find_spec("ugc.director") is not None


def _tools() -> dict[str, Any]:
    from ..director.tools import TOOLS as known

    return known


def cost_of(tool: str) -> str:
    """free | paid (a bill) | plan (no bill, but it uses up a subscription's limits)"""
    found = _tools().get(tool)
    return found.cost if found else "free"


def is_made_first(tool: str) -> bool:
    """Made in the Pictures step, after you've seen what it takes. The rest is drawn with the video."""
    return cost_of(tool) != "free"


def needs_file(tool: str) -> bool:
    found = _tools().get(tool)
    return found is not None and found.needs_source


def named(value: str, names: dict[str, Any]) -> str:
    found = names.get(value, value.replace("_", " ").capitalize())
    return found if isinstance(found, str) else found[0]


# ── the plan ──────────────────────────────────────────────────────────────────

def choices(video: videos.Video) -> dict[int, dict[str, str]]:
    return {int(k): v for k, v in (videos.read_json(video.dir / "choices.json", {}) or {}).items()}


def choose(video: videos.Video, script: DirectedScript, shot: int, change: dict[str, str]) -> None:
    from ..director.plan import CAMERA_MOVES, TRANSITIONS

    moves = tuple(dict.fromkeys((*CAMERA_MOVES, *stage.STAGE_MOVES)))
    allowed = {"tool": tuple(t for t, known in _tools().items() if not known.overlay), "move": moves,
               "transition": TRANSITIONS, **stage.allowed()}
    for key, value in change.items():
        if key not in allowed or value not in ("", *allowed[key]):
            raise ValueError(f"{value or key} isn't something the director can do.")
    now = choices(video)
    now[shot] = {k: v for k, v in {**now.get(shot, {}), **change}.items() if v}
    videos.write_json(video.dir / "choices.json", {str(k): v for k, v in now.items() if v})


def build(video: videos.Video, script: DirectedScript, status: dict[str, str | None], *,
          music: str | None = None, files: bool = True) -> ShotPlan:
    """The plan as it stands: the director's draft (or the lead's), your choices, your files."""
    from ..director.plan import Camera, Layer, ShotPlan
    from ..director.planner import enforce, motion_for, plan_shots, technique_for

    lead = videos.read_json(video.dir / "lead_plan.json")
    if lead and lead.get("script") == videos.script_hash(script):
        out = ShotPlan.model_validate(lead["plan"])
        out.music = music
    else:
        clean = script.model_copy(deep=True)
        out = plan_shots(clean, status=status, music=music)
    mine, have = choices(video), videos.pictures(video) if files else {}
    for shot in out.shots:
        beat = script.beats[shot.beat if shot.beat is not None else shot.index]
        pick = mine.get(shot.index, {})
        tool = pick.get("tool") or shot.fallback_from or shot.base.tool
        path = have.get(shot.index)
        if path is not None:
            shot.layers = [Layer(tool="picture", source=str(path), text=beat.on_screen),
                           *(x for x in shot.layers if x.tool == "mascot")]
            shot.fallback_from = ""
            if not is_made_first(tool):                      # yours, so the director's reason no longer fits
                shot.reason = "You added this picture."
                shot.technique, shot.technique_note = technique_for("picture", None, shot.camera)
        elif "tool" in pick:
            spec = motion_for(tool, beat, out.width, out.height, shot.length) if tool in ("three", "manim") else None
            shot.layers = [Layer(tool=tool, text=beat.on_screen or beat.vo, prompt=beat.visual_proof or beat.broll,
                                 motion=spec)]
            shot.fallback_from, shot.reason = "", "You chose this."
            shot.technique, shot.technique_note = technique_for(tool, spec, shot.camera)
        base = shot.base
        if base.tool not in ("card", "three", "manim", "blender"):       # its title goes over it; the spoken words are captions
            base.prompt, base.text = base.prompt or base.text, beat.on_screen
        if "move" in pick and base.tool != "blender":
            move = catalog.PLAIN_MOVE.get(pick["move"], pick["move"])
            shot.camera = Camera(move=move, strength=0.0 if move == "static" else 0.14)
        stage.apply(shot, beat, pick)
        if "transition" in pick:
            shot.transition = pick["transition"]
            shot.transition_sec = 0.0 if pick["transition"] == "cut" else 0.4
    if out.shots:
        out.shots[-1].transition, out.shots[-1].transition_sec = "cut", 0.0
    return enforce(out, status)


def wanted(video: videos.Video, script: DirectedScript, status: dict[str, str | None]) -> dict[int, str]:
    """Shot -> the tool it is meant to use, before any fallback, ignoring files already there."""
    mine = choices(video)
    drawn = build(video, script, status, files=False)
    want = {s.index: mine.get(s.index, {}).get("tool") or s.base.tool for s in drawn.shots}
    there = {s.index for s in drawn.shots if s.base.source and Path(s.base.source).exists()}      # named in the script
    return {i: t for i, t in want.items() if i not in there}


def to_make(want: dict[int, str], have: set[int], only: list[int] | None = None) -> dict[int, str]:
    """The shots whose picture a service makes, and that still need it."""
    return {i: t for i, t in want.items()
            if is_made_first(t) and (i in only if only is not None else i not in have)}


def waiting(want: dict[int, str], have: set[int]) -> list[int]:
    """Shots that can't be drawn while the video is made: ones a service makes, and ones that need your file."""
    return [i for i, t in want.items() if i not in have and (is_made_first(t) or needs_file(t))]


def estimate(make: dict[int, str]) -> costs.Estimate:
    pics = [t for t in make.values() if t in ("gemini_image", "openai_image")]
    clips = sum(t == "omni_clip" for t in make.values())
    gemini = pics.count("gemini_image")
    lines = []
    if gemini:
        lines.append(f"{gemini} picture{'s' if gemini > 1 else ''} from Gemini.")
    if len(pics) > gemini:
        lines.append(f"{len(pics) - gemini} from OpenAI, which sets its own price.")
    if clips:
        lines.append(f"{clips} moving clip{'s' if clips > 1 else ''} from Gemini, counted as "
                     f"{costs.CLIP_SECONDS} seconds each.")
    on_plan = sum(cost_of(t) == "plan" for t in make.values())
    if on_plan:
        lines.append(costs.on_your_plan(on_plan))
    bill = bool(pics or clips)
    usd = gemini * costs.GEMINI_IMAGE_USD + clips * costs.CLIP_SECONDS * costs.CLIP_USD_PER_SEC
    who = " and ".join(n for n, on in (("Google", gemini or clips), ("OpenAI", len(pics) > gemini)) if on)
    return costs.Estimate(paid=bill, plan=bool(on_plan) and not bill, low_usd=usd, high_usd=usd, known=len(pics) == gemini, who=who,
                          lines=lines or ["Every other shot is drawn when the video is made, free."])


# ── for the screens ───────────────────────────────────────────────────────────

def describe(video: videos.Video, script: DirectedScript, status: dict[str, str | None], url: Any = str) -> list[dict[str, Any]]:
    whole = build(video, script, status)
    built, order = {s.index: s for s in whole.shots}, {s.index: i for i, s in enumerate(whole.shots)}
    now, mine = videos.script_hash(script), choices(video)
    want, have = wanted(video, script, status), videos.pictures(video)
    lead = videos.read_json(video.dir / "lead_plan.json") or {}
    by_lead = lead.get("script") == videos.script_hash(script)      # else nobody made anything yet
    shots = plan.describe(script)
    for row in shots:
        shot = built.get(row["index"])
        if shot is None:
            continue
        tool = want.get(shot.index, shot.base.tool)
        row.update(start=shot.start, seconds=shot.length, tool=tool, tool_name=named(tool, TOOLS),
                   cost=cost_of(tool), needs_file=needs_file(tool),
                   camera=_camera(shot),
                   transition=shot.transition, technique=shot.technique, technique_note=shot.technique_note,
                   why=_reason(shot), worker=shot.worker if by_lead else "",
                   layers=[named(x.tool, TOOLS) for x in shot.layers if x.role != "base"],
                   stage=stage.describe(video, now, whole, order[shot.index], mine.get(shot.index, {}), url),
                   chosen=mine.get(shot.index, {}), waiting=shot.index in waiting(want, set(have)))
    return shots


def _camera(shot: Any) -> dict[str, str]:
    if shot.base.tool == "blender":                          # the set has a few moves of its own
        move = shot.base.stage.camera
        return {"move": move, "name": named(move, catalog.MOVES), "source": "plan"}
    return {"move": shot.camera.move, "name": named(shot.camera.move, CAMERA), "source": "plan"}


def _reason(shot: Any) -> str:
    """The director's reason without the technical part about what isn't installed."""
    why = shot.reason.split("; ")[0].strip().rstrip(".")
    why = f"{why[:1].upper()}{why[1:]}." if why else ""
    if shot.fallback_from:
        why += (f" The first choice, {_lower(named(shot.fallback_from, TOOLS))}, isn't ready on this PC. "
                f"For now: {_lower(named(shot.base.tool, TOOLS))}.")
    return why.strip()


def _lower(name: str) -> str:
    return name if name.startswith(("3D", "AI", "Gemini", "OpenAI", "ChatGPT")) else name[:1].lower() + name[1:]


def plain_notes(shot_plan: ShotPlan) -> list[str]:
    """What the finished video's notes say, without install commands."""
    kept = [n for n in shot_plan.notes if "unavailable" not in n]
    return kept + [f"Shot {s.index + 1}: {_reason(s)}" for s in shot_plan.shots if s.fallback_from]


def catalogue(status: dict[str, str | None]) -> dict[str, Any]:
    from ..director.plan import CAMERA_MOVES, TRANSITIONS

    return {
        "tools": [{"id": "", "name": "Director's pick", "about": "Chosen for this shot from what's ready.",
                   "cost": "free", "off": ""}]
        + [{"id": t, "name": named(t, TOOLS), "about": TOOLS.get(t, ("", known.label))[1], "cost": known.cost,
            "off": "" if status.get(t) is None else _why(str(status[t]))} for t, known in _tools().items() if not known.overlay],
        "stage": stage.catalogue(status),
        "camera": [{"id": m, "name": named(m, CAMERA), "about": CAMERA.get(m, ("", ""))[1]} for m in CAMERA_MOVES],
        "transitions": [{"id": t, "name": named(t, JOINS)} for t in TRANSITIONS], "camera_renders": True}


def _why(reason: str) -> str:
    if "not built yet" in reason:
        return "Not possible yet"
    if "switched" in reason:
        return "Switched off, see Tools"
    if "KEY" in reason or "sign-in" in reason or "signed in" in reason:
        return "Not signed in, see Tools"
    return "Not installed yet, see Tools"


def crew_rows() -> list[dict[str, Any]]:
    """The crew's members that run on your own sign-ins, for the Tools screen."""
    from ..director import signin
    from ..director.crew import WORKERS, Crew

    rows = []
    for name, now in Crew().status().items():
        account = signin.BY_BINARY[WORKERS[name].cli]
        jobs = ", ".join(j.replace("_", " ") for j in WORKERS[name].good_at)
        title = {"chatgpt": "ChatGPT"}.get(name, name.capitalize())
        rows.append({"id": f"crew:{name}", "name": title + (" (leads the crew)" if WORKERS[name].lead else ""),
                     "group": "crew", "state": SHOWN["ready" if now["backend"] else signin.state(account.id).state],
                     "use": jobs[:1].upper() + jobs[1:], "how": f"Through your {account.name} sign-in" if now["backend"] else "",
                     "cost": f"Uses {now['uses']}" if now["uses"] else "", "needed": False,
                     "fix": "" if now["backend"] else f"{now['why_not'][:1].upper()}{now['why_not'][1:]}."})
    return rows


# what `signin.state` found -> what the Tools screen shows
SHOWN = {"ready": "ready", "signed_out": "needs_sign_in", "with_key": "needs_sign_in", "unclear": "needs_sign_in",
         "missing": "not_installed", "off": "off"}
_USED_FOR = {"gemini": ("Pictures and picture ideas", "Google AI plan's"),
             "chatgpt": ("Pictures and scripts", "ChatGPT plan's"),
             "claude": ("Leads the crew and writes scripts", "Claude plan's")}


def signin_rows() -> list[dict[str, Any]]:
    """Your own accounts: connected or not, and how to get there."""
    from ..director import signin

    rows = []
    for id_, now in signin.check_all().items():
        acc, (use, plan) = signin.ACCOUNTS[id_], _USED_FOR[id_]
        rows.append({"id": f"signin:{id_}", "account": id_, "name": acc.name, "group": "signin", "state": SHOWN[now.state],
                     "use": f"{use}, through {acc.tool}", "how": "", "needed": False,
                     "cost": f"No bill. Counts toward your {plan} limits",
                     "why": now.state, "fix": f"{now.why[:1].upper()}{now.why[1:]}." if now.why else "",
                     "install": signin.install_command(id_) if now.state == "missing" else ""})
    return rows
