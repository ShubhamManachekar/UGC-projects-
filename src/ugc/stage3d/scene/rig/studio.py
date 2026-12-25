"""Scene helpers: clean scene, camera, lights, render settings."""
import bpy, math
import numpy as np
from mathutils import Vector

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = "CYCLES"
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    return sc

def denoiser(c):
    """Some Linux packages of Blender are built without the denoiser: render on, just grainier."""
    try: c.denoiser = "OPENIMAGEDENOISE"; return True
    except TypeError: return False

def quality(sc, w, h, spp=32, transparent=False, bounces=5, look="AgX - Medium High Contrast", exposure=0.):
    r = sc.render; r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    r.film_transparent = transparent; r.use_persistent_data = True
    c = sc.cycles; c.samples = spp; c.use_adaptive_sampling = True; c.adaptive_threshold = .03
    c.use_denoising = denoiser(c); c.max_bounces = bounces; c.diffuse_bounces = 3; c.glossy_bounces = 3
    c.transparent_max_bounces = 12; c.sample_clamp_indirect = 4; c.caustics_reflective = c.caustics_refractive = False
    sc.view_settings.view_transform = "AgX"
    try: sc.view_settings.look = look
    except Exception: pass
    sc.view_settings.exposure = exposure
    r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA" if transparent else "RGB"

def world(sc, col, strength):
    bg = sc.world.node_tree.nodes.get("Background") or sc.world.node_tree.nodes.new("ShaderNodeBackground")
    if not sc.world.node_tree.nodes.get("World Output"):
        o = sc.world.node_tree.nodes.new("ShaderNodeOutputWorld"); sc.world.node_tree.links.new(bg.outputs[0], o.inputs[0])
    bg.inputs[0].default_value = (*col, 1); bg.inputs[1].default_value = strength

def light(name, kind, loc, target, power, col, size=1., spot=45, blend=.6):
    d = bpy.data.lights.new(name, kind); o = bpy.data.objects.new(name, d); bpy.context.scene.collection.objects.link(o)
    d.energy = power; d.color = col; o.location = loc
    if kind == "AREA": d.size = size
    if kind in ("SPOT", "POINT"): d.shadow_soft_size = size
    if kind == "SPOT": d.spot_size = math.radians(spot); d.spot_blend = blend
    aim(o, target); return o

def aim(o, target):
    o.rotation_euler = (Vector(target) - Vector(o.location)).to_track_quat("-Z", "Y").to_euler()

def camera(loc, target, lens=70):
    c = bpy.data.cameras.new("Cam"); o = bpy.data.objects.new("Cam", c); bpy.context.scene.collection.objects.link(o)
    c.lens = lens; c.sensor_fit = "VERTICAL"; c.sensor_height = 24; o.location = loc; aim(o, target); bpy.context.scene.camera = o; return o

def render(path):
    bpy.context.scene.render.filepath = path; bpy.ops.render.render(write_still=True)

def rig_studio(sc, wide=False):
    """Neutral, even light used for the ready-made picture frames."""
    world(sc, (.30, .36, .46), .42)
    light("key", "AREA", (-2.6, -3.4, 3.6), (0, 0, 1.3), 200, (1, .94, .86), 1.6)
    light("fill", "AREA", (3.0, -3.0, 1.6), (0, 0, 1.2), 45, (.75, .86, 1), 2.0).visible_glossy = False
    light("rim", "AREA", (1.8, 2.8, 3.0), (0, 0, 1.4), 230, (.78, .90, 1), 1.0)
    return camera((.55, -8, 1.45), (0, 0, 1.235), 60)
