"""Render a shot plan: each shot gets its tool's picture, its layers, its camera move and its
technique card; then the shots are joined with their transitions and the music is laid under.

Everything runs locally with ffmpeg (plus Three.js / Manim for motion layers). Paid tools run
only when the plan asks for them and they are set up; `enforce` has already swapped the rest.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..editor import media
from .camera import camera_filter, overlay_x
from .cards import technique_layout
from .fonts import font_for
from .plan import Camera, Layer, PlannedShot, ShotPlan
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


def shot_length(plan: ShotPlan, i: int) -> float:
    """Seconds of picture that shot i needs, with what its transitions cover."""
    return round(plan.shots[i].length + sum(_ext(plan, i)), 3)


GENERATED = ("antigravity_image", "gemini_image", "openai_image", "omni_clip", "codex_image")


def make_source(layer: Layer, shot: PlannedShot, plan: ShotPlan, work: Path, tag: str,
                length: float) -> tuple[Path, bool]:
    """(file, is_still) for one layer. A picture or clip service that fails at render time
    (expired key, used-up quota, no picture back) is skipped for the next tool in its fallback
    chain that is ready here, ending at the free card; the plan's notes say so."""
    if layer.tool not in GENERATED:
        return _make(layer, shot, plan, work, tag, length)
    from .tools import TOOLS, tool_status

    status = tool_status()
    tried: list[str] = []
    queue = [layer.tool]
    while queue:
        tool = queue.pop(0)
        if tool in tried or (tool != layer.tool and status.get(tool) is not None):
            continue
        tried.append(tool)
        try:
            made = _make(layer.model_copy(update={"tool": tool}), shot, plan, work, tag, length)
        except Exception as exc:  # noqa: BLE001  any service failure: try the next tool
            plan.notes.append(f"Shot {shot.index + 1}: {tool} failed at render ({str(exc)[:120]}).")
            queue.extend(t for t in TOOLS[tool].fallbacks if t in GENERATED)
            continue
        if tool != layer.tool:
            plan.notes.append(f"Shot {shot.index + 1}: used {tool} instead of {layer.tool}.")
            shot.fallback_from = shot.fallback_from or layer.tool
        return made
    plan.notes.append(f"Shot {shot.index + 1}: no picture service worked; used a free card.")
    shot.fallback_from = shot.fallback_from or layer.tool
    return _make(layer.model_copy(update={"tool": "card"}), shot, plan, work, tag, length)


def _make(layer: Layer, shot: PlannedShot, plan: ShotPlan, work: Path, tag: str,
          length: float) -> tuple[Path, bool]:
    tool = layer.tool
    if tool in ("three", "manim"):
        from ..motion import render_motion

        spec = layer.motion
        assert spec is not None, f"shot {shot.index}: {tool} layer has no motion scene"
        keyed = layer.role != "base" and layer.key_background
        spec = spec.model_copy(update={"flat_background": keyed or spec.flat_background,
                                       "width": plan.width, "height": plan.height,
                                       "fps": plan.fps,
                                       "duration_sec": round(max(spec.duration_sec, length + 0.2), 2)})
        return render_motion(spec, work / f"{tag}.mp4"), False
    if tool in ("blender", "mascot"):
        from ..stage3d.render import layer_clip

        return layer_clip(layer, shot, plan, work / f"{tag}.mp4", length), False
    if tool in ("speaker", "screen", "picture"):
        src = Path(layer.source)
        return src, src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    if tool in ("antigravity_image", "codex_image"):
        from .signin_pictures import antigravity_picture, codex_picture

        make = antigravity_picture if tool == "antigravity_image" else codex_picture
        return make(layer.prompt or layer.text, work / f"{tag}.png",
                    width=plan.width, height=plan.height), True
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
    technique's name and one plain line, sized to fit its box, in the safe zone, fading in."""
    if not shot.technique or not plan.shows_labels:     # stories carry no technique labels
        return []
    k = plan.width / 1080
    avoid = None
    if shot.base.tool == "manim":                  # keep the card off the diagram
        src = work / f"{tag}_0.mp4"
        avoid = content_box(src) if src.is_file() else None
    elif shot.base.tool == "three" and shot.base.motion and not shot.base.motion.title:
        # An untitled 3D scene fills the middle and bottom: put the card at the top.
        avoid = (0, int(plan.height * 0.3), plan.width, int(plan.height * 0.65))
    reserve = int(60 * k) if shot.source.strip() else 0
    cl = technique_layout(shot.technique, shot.technique_note, shot.step, plan.width, plan.height,
                          avoid=avoid, reserve_bottom=reserve)
    font = f"{tag}_font.ttf"
    shutil.copy(font_for(f"{shot.technique} {shot.technique_note}"), work / font)
    out = [(f"drawbox=x={cl.x}:y={cl.y}:w={cl.w}:h={cl.h}:color=0x15161c@0.78:t=fill:"
            f"enable='gte(t,0.15)'")]
    alpha = "alpha='min(1,max(0,(t-0.15)/0.3))'"
    if cl.step:
        cur, total = cl.step
        (work / f"{tag}_step.txt").write_text(f"STEP {shot.step}", encoding="utf-8")
        out.append(f"drawtext=fontfile={font}:expansion=none:textfile={tag}_step.txt:fontsize={int(26 * k)}:"
                   f"fontcolor={ACCENT}:x={cl.x + cl.pad}:y={cl.step_y}:{alpha}")
        seg_x = cl.x + cl.pad + int(200 * k)
        gap = int(6 * k)
        seg_w = max(6, (cl.x + cl.w - cl.pad - seg_x) // max(total, 1) - gap)
        for s in range(total):
            col = ACCENT if s < cur else "0x8a8a92"
            out.append(f"drawbox=x={seg_x + s * (seg_w + gap)}:y={cl.step_y + int(10 * k)}:"
                       f"w={seg_w}:h={max(3, int(6 * k))}:color={col}:t=fill:enable='gte(t,0.15)'")
    for i, line in enumerate(cl.lines):
        name = f"{tag}_{line.key}{i}.txt"
        (work / name).write_text(line.text, encoding="utf-8")
        col = INK if line.key == "name" else "0xd8d4cc"
        out.append(f"drawtext=fontfile={font}:expansion=none:textfile={name}:fontsize={line.size}:"
                   f"fontcolor={col}:x={line.x}:y={line.y}:{alpha}")
    return out


def _source_filters(shot: PlannedShot, plan: ShotPlan, work: Path, tag: str) -> list[str]:
    """The claim's source, small, on a plate just above the app's buttons (rule Q32). Shown in
    every genre, since a number without its source is not allowed anywhere."""
    if not shot.source.strip():
        return []
    from .cards import source_line
    from .fonts import text_width

    text, size, x, y = source_line(shot.source, plan.width, plan.height)
    (work / f"{tag}_src.txt").write_text(text, encoding="utf-8")
    font = f"{tag}_sfont.ttf"
    shutil.copy(font_for(text), work / font)
    pad = int(size * 0.4)
    tw = int(text_width(text, size))
    box = (f"drawbox=x={x - pad}:y={y - pad}:w={tw + 2 * pad}:h={int(size * 1.3) + 2 * pad}:"
           f"color={PLATE}@{PLATE_ALPHA}:t=fill")
    words = (f"drawtext=fontfile={font}:expansion=none:textfile={tag}_src.txt:fontsize={size}:"
             f"fontcolor=0xd8d4cc:x={x}:y={y}")
    return [box, words]


def _headline_filters(shot: PlannedShot, plan: ShotPlan, work: Path, tag: str) -> list[str]:
    """A picture or footage carries no words, so the beat's headline is set on it, near the top
    of the safe zone, on a dark plate so it reads over any picture."""
    text = shot.base.text if needs_plate(shot) else ""
    if not text.strip():
        return []
    from .cards import layout
    from .fonts import text_width

    w, h = plan.width, plan.height
    lines, size = layout(text, w, fit=0.78, max_lines=3, max_size=w * 0.085)
    lead = int(size * 1.25)
    pad = int(size * 0.45)
    tw = int(max(text_width(line, size) for line in lines))
    top = max(int(h * 200 / 1920) + pad, int(h * 0.13))
    font = f"{tag}_hfont.ttf"
    shutil.copy(font_for(text), work / font)
    out = [(f"drawbox=x={(w - tw) // 2 - pad}:y={top - pad}:w={tw + 2 * pad}:"
            f"h={len(lines) * lead + 2 * pad - int(size * 0.25)}:color={PLATE}@{PLATE_ALPHA}:t=fill")]
    for i, line in enumerate(lines):
        name = f"{tag}_h{i}.txt"
        (work / name).write_text(line, encoding="utf-8")
        out.append(f"drawtext=fontfile={font}:expansion=none:textfile={name}:fontsize={size}:fontcolor={INK}:"
                   f"x=(w-text_w)/2:y={top + i * lead}")
    return out


PLATE = "0x0d0f16"
PLATE_ALPHA = 0.82


def content_box(video: Path) -> tuple[int, int, int, int] | None:
    """(x, y, w, h) of what a motion scene draws on its flat background, from its last frame."""
    proc = media.run_ffmpeg(["-sseof", "-0.2", "-i", str(video), "-frames:v", "1", "-vf",
                             "bbox=min_val=45", "-f", "null", "-"])
    return parse_bbox(proc.stderr)


def parse_bbox(stderr: str) -> tuple[int, int, int, int] | None:
    """(x, y, w, h) from the last `crop=w:h:x:y` that ffmpeg's bbox filter printed."""
    found = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", stderr)
    if not found:
        return None
    w, h, x, y = (int(v) for v in found[-1])
    return (x, y, w, h) if w > 0 and h > 0 else None


def key_color(layer: Layer) -> str:
    """The colour to make transparent on a motion overlay: its own scene's background."""
    bg = layer.motion.palette.bg if layer.motion else "#11131a"
    return "0x" + bg.lstrip("#")


def needs_plate(shot: PlannedShot) -> bool:
    """Words or numbers keyed over a picture, footage or clip get a dark plate behind them, so
    they read against any picture (contrast, rule Q9)."""
    return shot.base.tool not in ("card", "three", "manim")


def render_shot(shot: PlannedShot, plan: ShotPlan, work: Path, *, head: float = 0.0,
                tail: float = 0.0, cards: bool = True) -> Path:
    length = shot.length + head + tail
    tag = f"s{shot.index:02d}"
    args: list[str] = []
    filters: list[str] = []
    sources: list[Path] = []
    stills: list[bool] = []
    for j, layer in enumerate(shot.layers):
        src, still = make_source(layer, shot, plan, work, f"{tag}_{j}", length)
        sources.append(src)
        stills.append(still)
        if still:
            args += ["-loop", "1", "-framerate", str(plan.fps), "-t", f"{length:.3f}", "-i",
                     str(src.resolve())]
        else:
            seek = (shot.start - head) if layer.tool in ("speaker", "screen") else 0.0
            args += ["-ss", f"{max(0.0, seek):.3f}", "-t", f"{length:.3f}", "-i", str(src.resolve())]
    # A video shorter than its shot holds its last frame, so every shot keeps its planned length
    # and the cuts stay on the beat.
    hold = [f",tpad=stop_mode=clone:stop_duration={length:.3f}" if not s else ""
            for s in stills]
    # Blender's own camera makes the move inside the set, so the finished picture is left alone.
    move = Camera() if shot.base.tool == "blender" else shot.camera
    cam = camera_filter(move, length, plan.width, plan.height)
    filters.append(f"[0:v]fps={plan.fps}{hold[0]},{cam},format=yuv420p[v0]")
    last = "v0"
    for j, layer in enumerate(shot.layers[1:], start=1):
        if layer.role == "foreground":
            # A picture layer in front: same move, stronger, so it travels and grows faster
            # than the layer behind it (real parallax).
            fcam = shot.camera.model_copy(update={
                "strength": min(0.6, shot.camera.strength * (1 + 0.7 * layer.depth) + 0.02),
                "shake_px": shot.camera.shake_px * (1 + 0.5 * layer.depth)})
            ff = camera_filter(fcam, length, plan.width, plan.height)
            filters.append(f"[{j}:v]fps={plan.fps}{hold[j]},format=yuva420p,{ff},"
                           f"format=yuva420p[o{j}]")
            filters.append(f"[{last}][o{j}]overlay=x=0:y=0:shortest=1[v{j}]")
            last = f"v{j}"
            continue
        bx, by, bw = layer.box
        ow = int(plan.width * bw) // 2 * 2
        keyed = layer.key_background and layer.tool in ("three", "manim")
        key = f",colorkey={key_color(layer)}:0.12:0.08" if keyed else ""
        filters.append(f"[{j}:v]fps={plan.fps}{hold[j]},scale={ow}:-2{key},format=yuva420p[o{j}]")
        x = overlay_x(shot.camera, length, plan.width * bx, plan.width, layer.depth + 1.0)
        y = int(plan.height * by)
        if keyed and needs_plate(shot):
            box = content_box(sources[j])
            if box:
                scale = ow / (layer.motion.width if layer.motion else plan.width)
                bx0, by0, bw0, bh0 = (int(v * scale) for v in box)
                padp = int(0.05 * plan.width)
                pw, ph = (bw0 + 2 * padp) // 2 * 2, (bh0 + 2 * padp) // 2 * 2
                filters.append(f"color=c={PLATE}@{PLATE_ALPHA}:s={pw}x{ph}:r={plan.fps}:"
                               f"d={length:.3f},format=yuva420p[p{j}]")
                filters.append(f"[{last}][p{j}]overlay=x='{x}+{bx0 - padp}':y={y + by0 - padp}:"
                               f"eval=frame[q{j}]")
                last = f"q{j}"
        filters.append(f"[{last}][o{j}]overlay=x='{x}':y={y}:eval=frame:shortest=1[v{j}]")
        last = f"v{j}"
    card = (_headline_filters(shot, plan, work, tag) + _card_filters(shot, plan, work, tag)
            + _source_filters(shot, plan, work, tag) if cards else [])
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
    n_in = len(clips)
    voices: list[str] = []
    # The speaker's own voice, cut at the same times as the picture and placed on the timeline.
    for shot in plan.shots:
        src = shot.base.source
        if shot.base.tool != "speaker" or not src or not media.probe(src).has_audio:
            continue
        ms = round(shot.start * 1000)
        args += ["-ss", f"{shot.start:.3f}", "-t", f"{shot.length:.3f}",
                 "-i", str(Path(src).resolve())]
        parts.append(f"[{n_in}:a]aresample=48000,asetpts=PTS-STARTPTS,adelay={ms}|{ms}[vo{n_in}]")
        voices.append(f"[vo{n_in}]")
        n_in += 1
    fade = max(0.0, plan.duration - 0.6)
    music = None
    if plan.music and Path(plan.music).is_file():
        args += ["-i", str(Path(plan.music).resolve())]
        vol = 0.25 if voices else 1.0              # music sits under the voice
        parts.append(f"[{n_in}:a]aresample=48000,atrim=0:{plan.duration:.3f},volume={vol},"
                     f"asetpts=PTS-STARTPTS[mus]")
        music = "[mus]"
    tracks = voices + ([music] if music else [])
    if tracks:
        head = (f"{''.join(tracks)}amix=inputs={len(tracks)}:normalize=0:duration=longest,"
                if len(tracks) > 1 else tracks[0])
        parts.append(f"{head}atrim=0:{plan.duration:.3f},afade=t=out:st={fade:.3f}:d=0.6[a]")
        amap = ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    media.run_ffmpeg([*args, "-filter_complex", ";".join(parts), "-map", vmap, *amap,
                      "-t", f"{plan.duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                      str(out.resolve())], cwd=work)
    return out


def render_plan(plan: ShotPlan, out: str | Path, *, work: str | Path | None = None,
                status: dict[str, str | None] | None = None, cards: bool = True) -> Path:
    """Render the whole plan to `out` (mp4). Returns the path."""
    plan = enforce(plan, status)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = (Path(work) if work else out.parent / f"{out.stem}_shots").resolve()
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, shot in enumerate(plan.shots):
        head, tail = _ext(plan, i)
        clips.append(render_shot(shot, plan, work, head=head, tail=tail, cards=cards))
    join(plan, clips, out, work)
    plan.save(out.with_suffix(".plan.json"))
    return out
