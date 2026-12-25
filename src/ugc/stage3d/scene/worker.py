"""One job for Blender: `blender -b --factory-startup -P worker.py -- job.json`.

The job says which scene, which size and which frames. Frames that are already there are skipped,
so a render that was stopped carries on where it was. Lines that start with `@@` are events for
the program that started this one; everything else is Blender talking.
"""
import importlib.util
import json
import math
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "rig")]

import anim
import bpy
import camera
import lights
import mascot
import mathutils
import numpy as np
import studio as st
from emotions import E

CHANGE = .42          # seconds from one emotion to the next
FADE = .35            # seconds from one light look to the next
STRIKES = (.55, 3.6, 6.4, 9.8)
LOOP = {"laugh": .85, "wave": 1.0, "tremble": .42, "tremble_hard": .4, "bounce": .62}
OUTSIDE = {"moonlight": 1.0, "lightning": .9, "rim": .7, "ghost": .45, "alert": .4, "torch": .4,
           "flicker": .6, "lamp": .6, "studio": .6, "golden": .6, "daylight": .8, "idea": .5}


GAIN = {"moonlight": 1.7, "lightning": 1.8, "ghost": 1.25, "alert": 1.15}      # dark looks, lifted for a phone


def say(**event):
    print("@@" + json.dumps(event), flush=True)


def load_set(name):
    """By its path, so a set can be called `platform` without hiding Python's own module."""
    spec = importlib.util.spec_from_file_location(f"set_{name}", os.path.join(HERE, "sets", f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── the graphics card ─────────────────────────────────────────────────────────

def use_card(scene):
    """The name of the graphics card Cycles will use, or "" for the processor."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return ""
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            (getattr(prefs, "refresh_devices", None) or prefs.get_devices)()
            found = [d for d in prefs.devices if d.type == kind]
        except Exception:  # noqa: BLE001, S112  this build or this driver doesn't have that kind
            continue
        if found:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return f"{found[0].name} ({kind})"
    return ""


def use_processor(scene):
    scene.cycles.device = "CPU"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = False


def quality(scene, job):
    st.quality(scene, job["width"], job["height"], job["samples"], transparent=job.get("transparent", False), bounces=3)
    c = scene.cycles
    c.adaptive_threshold, c.use_light_tree = .05, False
    c.diffuse_bounces = c.glossy_bounces = 2
    c.transparent_max_bounces = 8
    c.use_auto_tile, c.tile_size = True, 1024              # big frames in pieces, for cards with little memory
    scene.render.image_settings.compression = 30


def render(path, scene):
    """Render to a temporary name and swap, so a stopped render never leaves half a frame."""
    part = path[:-4] + ".part.png"
    try:
        st.render(part)
        if not os.path.exists(part):
            raise RuntimeError("Blender wrote no picture")
    except RuntimeError as exc:
        if scene.cycles.device != "GPU":
            raise
        say(device="", why=str(exc)[:300])                  # out of memory, or the driver gave up
        use_processor(scene)
        st.render(part)
    os.replace(part, path)


# ── what happens when ─────────────────────────────────────────────────────────

def pose_at(scene, t, length):
    """The mascot's controls at second t: hold an emotion, move to the next one, hold that."""
    def held(name, since):
        kind = E[name][2]
        return anim.idle(anim.target(name), kind, ((t - since) / LOOP.get(kind, 1.9)) % 1)

    first, then = scene["emotion"], scene.get("emotion_to") or ""
    at = scene["change_at"] * length
    if not then or then == first or t < at:
        p = held(first, 0)
    elif t < at + CHANGE:
        p = anim.move(held(first, 0), held(then, at), (t - at) / CHANGE)
    else:
        p = held(then, at)
    for blink in np.arange(1.7, length, 2.9):
        p["blink"] = max(p["blink"], math.exp(-((t - blink) / .06) ** 2))
    p["body_turn"] += scene.get("turn", 0.0)
    return p


def light_at(scene, t, length):
    """(look, next look, how far between them, strength of a lightning flash)"""
    look, then = scene["light"], scene.get("light_to") or ""
    at = scene["change_at"] * length
    mix = min(max((t - at) / FADE, 0.0), 1.0) if then and then != look else 0.0
    now = then if mix >= .5 else look
    flash = 0.0
    if now == "lightning":
        since = at if now == then and then != look else 0.0
        flash = max(lights.flash(t - since - s) for s in (STRIKES if since == 0 else (.05, *STRIKES[1:])))
    return look, then, mix, flash


class Scene:
    def __init__(self, job):
        s = self.s = job["scene"]
        self.length = job["length"]
        self.sc = st.reset()
        self.set = load_set(s["set"])
        self.info = self.set.INFO
        self.stage = self.set.build()
        self.m = mascot.Mascot(style=s["style"], cast=9.0) if s["style"] else None
        self.rig = lights.LightRig(practicals=[self.stage.lamps])
        self.cam = st.camera((0, -6, 1.5), (0, 0, 1.2), 50)

    def show(self, t):
        s, u = self.s, min(max(t / self.length, 0.0), 1.0)
        lift = 0.0
        if self.m:
            p = pose_at(s, t, self.length)
            self.m.pose(p)
            lift = p["root_z"] * .35
        look, then, mix, flash = light_at(s, t, self.length)
        gain = GAIN.get(look, 1.0) * (1 - mix) + GAIN.get(then or look, 1.0) * mix
        # the storm look has its own strikes, timed for a short shot, so ask for the look without them
        self.rig.apply("moonlight" if look == "lightning" else look, t,
                       to=("moonlight" if then == "lightning" else then) or None, mix=mix, gain=gain * self.info.get("gain", 1.0),
                       extra_flash=flash)
        moon = OUTSIDE.get(look, .6) * (1 - mix) + OUTSIDE.get(then or look, .6) * mix
        self.stage.outside(moon, flash)
        self.stage.tick(t)
        spot = self.info.get("look_at")
        alone = {} if self.m or not spot else {"tall": self.info.get("tall", 5.0), "aim": spot[2]}
        at = (spot[0], spot[1], 0.0) if alone else (0.0, 0.0, lift)
        if alone and s["framing"] != "wide":
            alone["tall"] *= {"medium": .7, "close": .48}[s["framing"]]
        loc, target, lens = camera.frame(s["camera"], u, t, framing=s["framing"], room=self.info.get("room"),
                                         at=at, amount=s["amount"], **alone)
        face = target if alone else np.array([0, -.35, 1.5])
        camera.put(self.cam, loc, target, lens, focus=np.linalg.norm(loc - face),
                   fstop=self.info.get("fstop", 1.8 if self.m else 5.6))


# ── jobs ──────────────────────────────────────────────────────────────────────

def frames(job):
    """The frames of a shot, or one still."""
    scene = Scene(job)
    todo = [f for f in job["frames"] if not os.path.exists(os.path.join(job["out"], f"{f:05d}.png"))]
    setup(scene.sc, job)
    if job.get("warm_up") and todo:                         # the first picture also loads the renderer
        scene.sc.render.resolution_percentage = 25
        started = time.time()
        scene.show(todo[0] / job["fps"] + .01)
        render(os.path.join(job["out"], "warm_up.png"), scene.sc)
        say(warm_up=round(time.time() - started, 3))
        scene.sc.render.resolution_percentage = 100
    say(building=False, todo=len(todo), of=len(job["frames"]))
    for f in todo:
        started = time.time()
        scene.show(f / job["fps"])
        render(os.path.join(job["out"], f"{f:05d}.png"), scene.sc)
        say(frame=f, seconds=round(time.time() - started, 3))


def setup(scene, job):
    quality(scene, job)
    card = use_card(scene) if job.get("device", "auto") != "cpu" else ""
    if not card:
        use_processor(scene)
    elif hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = True
    say(device=card)


def device(job):
    """Which graphics card this computer renders on, without rendering anything."""
    scene = st.reset()
    card = use_card(scene)
    memory = [d.name for d in bpy.context.preferences.addons["cycles"].preferences.devices if d.use] if card else []
    say(device=card, devices=memory)


def cutouts(job):
    """The mascot alone on a transparent background: into an emotion, then a loop that holds it.
    Every picture has a second one that says which way each pixel faces, for relighting in 2D."""
    sc = st.reset()
    m = mascot.Mascot(style=job["style"])
    st.rig_studio(sc)
    setup(sc, {**job, "transparent": True})
    normals = _normals_material()
    view, look, transform = sc.view_layers[0], sc.view_settings.look, sc.view_settings.view_transform
    todo = [(e, k) for e in job["emotions"] for k in job["kinds"]]
    say(building=False, todo=len(todo), of=len(todo))
    for emotion, kind in todo:
        end, idle = anim.target(emotion), E[emotion][2]
        word, number = kind.split("_")
        n = int(number)
        pose = (anim.move(anim.NEUTRAL, end, n / 10) if word == "in" else anim.idle(end, idle, (n - 1) / 8))
        colour = os.path.join(job["out"], "frames", emotion, kind + ".png")
        facing = os.path.join(job["out"], "normals", emotion, kind + ".png")
        if os.path.exists(colour) and os.path.exists(facing):
            continue
        for path in (colour, facing):
            os.makedirs(os.path.dirname(path), exist_ok=True)
        started = time.time()
        m.pose(pose)
        render(colour, sc)
        view.material_override = normals
        sc.view_settings.look, sc.view_settings.view_transform = "None", "Raw"
        sc.cycles.samples, sc.cycles.use_denoising, sc.render.resolution_percentage = 2, False, 50
        render(facing, sc)
        view.material_override = None
        sc.view_settings.view_transform, sc.view_settings.look = transform, look
        sc.cycles.samples, sc.cycles.use_denoising, sc.render.resolution_percentage = job["samples"], st.denoiser(sc.cycles), 100
        say(frame=f"{emotion}/{kind}", seconds=round(time.time() - started, 3))


def check(job):
    """Is anything between the camera and what it films, for every move and framing of this set?"""
    scene = Scene(job)
    blocked = []
    for move in job["moves"]:
        for framing in camera.FRAMING:
            scene.s.update(camera=move, framing=framing)
            for u in (0.0, .25, .5, .75, .999):
                scene.show(u * scene.length)
                deps = bpy.context.evaluated_depsgraph_get()
                start = mathutils.Vector(scene.cam.location)
                aim = mathutils.Vector((0, -.75, 1.5))
                way = aim - start
                hit, _loc, _n, _i, ob, _m = scene.sc.ray_cast(deps, start, way.normalized(), distance=way.length)
                if hit and not ob.name.startswith(("M_", "dust", "haze", "lightcone", "moonshaft", "rain")):
                    blocked.append([move, framing, u, ob.name])
    say(blocked=blocked)


def _normals_material():
    g = mascot.NT("which_way")
    facing = g.n("VectorTransform", {"Vector": g.n("NewGeometry").outputs["Normal"]}, vector_type="NORMAL",
                 convert_from="WORLD", convert_to="CAMERA").outputs[0]
    shown = g.n("VectorMath", {0: facing, 1: (.5, .5, -.5), 2: (.5, .5, .5)}, operation="MULTIPLY_ADD").outputs[0]
    return g.out(g.n("Emission", {"Color": shown}).outputs[0])


def main(path):
    with open(path, encoding="utf-8") as fh:
        job = json.load(fh)
    os.makedirs(job["out"], exist_ok=True)
    say(building=True, blender=bpy.app.version_string)
    {"frames": frames, "cutouts": cutouts, "check": check, "device": device}[job["do"]](job)
    say(done=True)


if __name__ == "__main__":
    try:
        main(sys.argv[-1])
    except Exception as exc:  # noqa: BLE001  the program that started this one shows the reason
        traceback.print_exc()
        say(error=f"{type(exc).__name__}: {exc}")
        sys.stdout.flush()
        os._exit(1)
