"""Render a shot plan: each shot gets its tool's picture, its layers, its camera move and its
technique card; then the shots are joined with their transitions and the music is laid under.

Everything runs locally with ffmpeg (plus Three.js / Manim for motion layers). Paid tools run
only when the plan asks for them and they are set up; `enforce` has already swapped the rest.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from ..editor import media
from .camera import camera_filter, overlay_x
from .plan import Layer, PlannedShot, ShotPlan
from .planner import enforce

ACCENT = "0xffb347"
INK = "0xf4f1ea"


def transition_filter(kind: str, sec: float) -> str:
    """xfade for one join. In a custom expr ffmpeg's P runs 1 -> 0 and A is the outgoing shot."""
    if kind == "wipe":           # reel 20: a bright line sweeps across, new shot behind it
        edge = "W*(1-P)"
        expr = (f"if(lt(abs(X-{edge}),3),if(eq(PLANE,0),235,128),"
                f"if(lt(X,{edge}),B,A))")
        return f"xfade=transition=custom:duration={sec}:expr='{expr}'"
    if kind == "light_sweep":    # reel 22: a diagonal band of light reveals the next step
        v = "(X/W*0.75+Y/H*0.25)"
        pos = "((1-P)*1.3-0.15)"
        pick = f"if(lt({v},{pos}),B,A)"
        expr = (f"if(eq(PLANE,0),min(255,{pick}+150*max(0,1-abs({v}-{pos})/0.05)),{pick})")
        return f"xfade=transition=custom:duration={sec}:expr='{expr}'"
    if kind == "whip":
        return f"xfade=transition=slideleft:duration={sec}"
    return f"xfade=transition=fade:duration={sec}"


def _ext(plan: ShotPlan, i: int) -> tuple[float, float]:
    """Extra seconds a shot needs before and after its planned span to cover its transitions."""
    shots = plan.shots
    head = shots[i - 1].transition_sec / 2 if i and shots[i - 1].transition != "cut" else 0.0
    tail = (shots[i].transition_sec / 2
            if i + 1 < len(shots) and shots[i].transition != "cut" else 0.0)
    return head, tail


def make_source(layer: Layer, shot: PlannedShot, plan: ShotPlan, work: Path, tag: str,
                length: float) -> tuple[Path, bool]:
    """(file, is_still) for one layer, made by its tool."""
    tool = layer.tool
    if tool in ("three", "manim"):
        from ..motion import render_motion

        spec = layer.motion
        assert spec is not None, f"shot {shot.index}: {tool} layer has no motion scene"
        spec = spec.model_copy(update={"width": plan.width, "height": plan.height,
                                       "fps": plan.fps,
                                       "duration_sec": round(max(spec.duration_sec, length + 0.2), 2)})
        return render_motion(spec, work / f"{tag}.mp4"), False
    if tool in ("speaker", "screen", "picture"):
        src = Path(layer.source)
        return src, src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    if tool in ("gemini_image", "openai_image"):
        from ..visuals.images import generate_image

        path, _ = generate_image(layer.prompt or layer.text, work / f"{tag}.png",
                                 provider="gemini" if tool == "gemini_image" else "openai",
                                 aspect="9:16", title=layer.text)
        return path, True
    if tool == "omni_clip":
        from ..visuals.clips import omni_clip

        return omni_clip(layer.prompt or layer.text, work / f"{tag}.mp4"), False
    from .cards import safe_fit, title_card

    move = shot.camera.strength if shot.camera.move != "static" else 0.0
    return title_card(layer.text or shot.technique or " ", work / tag, plan.width, plan.height,
                      fit=safe_fit(max(move, 0.04 if shot.camera.move == "handheld" else 0))), True


def _card_filters(shot: PlannedShot, plan: ShotPlan, work: Path, tag: str) -> list[str]:
    """Technique card (reels 20 and 22): optional STEP 02/05 with a segmented bar, the
    technique's name and one plain line. Sits in the safe zone, fades in."""
    if not shot.technique:
        return []
    w, h = plan.width, plan.height
    k = w / 1080
    x0, y0, bw = int(70 * k), int(h * 0.60), int(640 * k)
    lines = [("name", shot.technique, int(54 * k), INK), ("note", shot.technique_note, int(30 * k),
                                                         "0xd8d4cc")]
    has_step = bool(shot.step)
    bh = int((190 if has_step else 140) * k + (0 if shot.technique_note else -40 * k))
    out = [(f"drawbox=x={x0}:y={y0}:w={bw}:h={bh}:color=0x15161c@0.72:t=fill:"
            f"enable='gte(t,0.15)'")]
    font = "_font.ttf"
    y = y0 + int(24 * k)
    alpha = "alpha='min(1,max(0,(t-0.15)/0.3))'"
    if has_step:
        (work / f"{tag}_step.txt").write_text(f"STEP {shot.step}", encoding="utf-8")
        out.append(f"drawtext=fontfile={font}:textfile={tag}_step.txt:fontsize={int(26 * k)}:"
                   f"fontcolor={ACCENT}:x={x0 + int(28 * k)}:y={y}:{alpha}")
        cur, total = (int(p) for p in shot.step.split("/"))
        seg_x = x0 + int(250 * k)
        seg_w = max(6, int((bw - 280 * k) / max(total, 1)) - int(6 * k))
        for s in range(total):
            col = ACCENT if s < cur else "0x8a8a92"
            out.append(f"drawbox=x={seg_x + s * (seg_w + int(6 * k))}:y={y + int(10 * k)}:"
                       f"w={seg_w}:h={max(3, int(6 * k))}:color={col}:t=fill:enable='gte(t,0.15)'")
        y += int(48 * k)
    for key, text, size, col in lines:
        if not text:
            continue
        (work / f"{tag}_{key}.txt").write_text(text, encoding="utf-8")
        out.append(f"drawtext=fontfile={font}:textfile={tag}_{key}.txt:fontsize={size}:"
                   f"fontcolor={col}:x={x0 + int(28 * k)}:y={y}:{alpha}")
        y += int(size * 1.35)
    return out


def render_shot(shot: PlannedShot, plan: ShotPlan, work: Path, *, head: float = 0.0,
                tail: float = 0.0, cards: bool = True) -> Path:
    length = shot.length + head + tail
    tag = f"s{shot.index:02d}"
    args: list[str] = []
    filters: list[str] = []
    for j, layer in enumerate(shot.layers):
        src, still = make_source(layer, shot, plan, work, f"{tag}_{j}", length)
        if still:
            args += ["-loop", "1", "-framerate", str(plan.fps), "-t", f"{length:.3f}", "-i", str(src.resolve())]
        else:
            seek = (shot.start - head) if layer.tool in ("speaker", "screen") else 0.0
            args += ["-ss", f"{max(0.0, seek):.3f}", "-t", f"{length:.3f}", "-i", str(src.resolve())]
    cam = camera_filter(shot.camera, length, plan.width, plan.height)
    filters.append(f"[0:v]fps={plan.fps},{cam},format=yuv420p[v0]")
    last = "v0"
    for j, layer in enumerate(shot.layers[1:], start=1):
        bx, by, bw = layer.box
        ow = int(plan.width * bw) // 2 * 2
        key = ",colorkey=0x11131a:0.12:0.08" if layer.key_background and layer.tool in (
            "three", "manim") else ""
        filters.append(f"[{j}:v]fps={plan.fps},scale={ow}:-2{key},format=yuva420p[o{j}]")
        x = overlay_x(shot.camera, length, plan.width * bx, plan.width, layer.depth + 1.0)
        filters.append(f"[{last}][o{j}]overlay=x='{x}':y={int(plan.height * by)}:eval=frame:"
                       f"shortest=1[v{j}]")
        last = f"v{j}"
    card = _card_filters(shot, plan, work, tag) if cards else []
    final = f"[{last}]" + (",".join(card) if card else "null") + ",setsar=1,format=yuv420p[out]"
    filters.append(final)
    out = work / f"{tag}.mp4"
    media.run_ffmpeg([*args, "-filter_complex", ";".join(filters), "-map", "[out]",
                      "-t", f"{length:.3f}", "-r", str(plan.fps), "-c:v", "libx264", "-preset",
                      "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-an", out.name], cwd=work)
    return out


def join(plan: ShotPlan, clips: list[Path], out: Path, work: Path) -> Path:
    args: list[str] = []
    for c in clips:
        args += ["-i", str(c.resolve())]
    parts = [f"[{i}:v]fps={plan.fps},settb=AVTB,setpts=PTS-STARTPTS[c{i}]" for i in range(len(clips))]
    acc = "c0"
    for i in range(1, len(clips)):
        prev = plan.shots[i - 1]
        label = f"j{i}"
        if prev.transition == "cut" or prev.transition_sec <= 0:
            parts.append(f"[{acc}][c{i}]concat=n=2:v=1:a=0,settb=AVTB[{label}]")
        else:
            offset = prev.end - prev.transition_sec / 2
            parts.append(f"[{acc}][c{i}]{transition_filter(prev.transition, prev.transition_sec)}:"
                         f"offset={offset:.3f},settb=AVTB[{label}]")
        acc = label
    vmap = f"[{acc}]"
    amap: list[str] = []
    if plan.music and Path(plan.music).is_file():
        args += ["-i", str(Path(plan.music).resolve())]
        n = len(clips)
        fade = max(0.0, plan.duration - 0.6)
        parts.append(f"[{n}:a]atrim=0:{plan.duration:.3f},afade=t=out:st={fade:.3f}:d=0.6,"
                     f"asetpts=PTS-STARTPTS[a]")
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    media.run_ffmpeg([*args, "-filter_complex", ";".join(parts), "-map", vmap, *amap,
                      "-t", f"{plan.duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                      str(out.resolve())], cwd=work)
    return out


def render_plan(plan: ShotPlan, out: str | Path, *, work: str | Path | None = None,
                status: dict[str, str | None] | None = None, cards: bool = True) -> Path:
    """Render the whole plan to `out` (mp4). Returns the path."""
    from ..editor.render import find_font

    plan = enforce(plan, status)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = (Path(work) if work else out.parent / f"{out.stem}_shots").resolve()
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(find_font(), work / "_font.ttf")
    clips = []
    for i, shot in enumerate(plan.shots):
        head, tail = _ext(plan, i)
        clips.append(render_shot(shot, plan, work, head=head, tail=tail, cards=cards))
    join(plan, clips, out, work)
    plan.save(out.with_suffix(".plan.json"))
    return out
