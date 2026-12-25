"""What a set is built from: boxes, turned shapes, tubes, and a few materials that look good.

Measures are in the mascot's own units: it stands at (0, 0, 0), faces -Y (toward the camera) and
is about 2.3 high, so a door is about 4 high and a ceiling 5 to 6. A set's `build` returns a
`Stage`, which says how to dim its lamps, what is outside its windows, and what moves.
"""
import math
from collections.abc import Callable
from dataclasses import dataclass

import bpy
import numpy as np
import studio as st
from mascot import NT, Grid, ball, c4, plain, srgb, tube
from study_set import box, cone_mat, floor_mat, glow_mat, lathe, wall_mat, wood

__all__ = [
    "NT",
    "Grid",
    "Stage",
    "ball",
    "box",
    "c4",
    "cloth",
    "colour",
    "cone",
    "cone_mat",
    "dust",
    "floor_mat",
    "glow_mat",
    "lamp",
    "lathe",
    "level",
    "night_window",
    "plain",
    "plaster",
    "quiet",
    "rain",
    "rod",
    "srgb",
    "tube",
    "wall_mat",
    "wood",
]


@dataclass
class Stage:
    lamps: Callable[[float], None] = lambda _level: None          # 0 = off, 1 = on
    outside: Callable[[float, float], None] = lambda _moon, _flash: None
    tick: Callable[[float], None] = lambda _seconds: None


def rod(name, points, radius, material, sides=12):
    """A round bar through these points. Two are enough: it is cut finely so its ends are round."""
    p = np.array(points, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    cut = np.unique(np.concatenate([d, np.linspace(0, d[-1], 12), np.clip([radius * .5, d[-1] - radius * .5], 0, d[-1])]))
    fine = np.stack([np.interp(cut, d, p[:, i]) for i in range(3)], -1)
    g = Grid(name, [(len(fine), sides, False, True)], material)
    g.set(tube(fine, radius, sides))
    return g.ob


def colour(hex_code):
    """`#rrggbb` as the renderer's own numbers."""
    return tuple(srgb(hex_code))


def level(material, value):
    """Set how strongly a `glow_mat` or `cone_mat` material shines."""
    material.node_tree.nodes["k"].outputs[0].default_value = value


def plaster(name, light, dark, peel=None, rough=.8, bump=.35):
    """A painted wall that isn't flat: two tones, and patches where the paint came off."""
    g = NT(name)
    tc = g.n("TexCoord").outputs["Object"]
    big = g.n("TexNoise", {"Vector": tc, "Scale": .9, "Detail": 7.0}).outputs[0]
    fine = g.n("TexNoise", {"Vector": tc, "Scale": 14.0, "Detail": 4.0}).outputs[0]
    c = g.mix(g.step(big, .35, .68), colour(light), colour(dark))
    h = g.math("MULTIPLY", fine, .35)
    if peel:
        off = g.step(big, .64, .70)
        c = g.mix(g.math("MULTIPLY", off, .7), c, colour(peel))
        h = g.math("ADD", h, g.math("MULTIPLY", off, -.8))
    bump_node = g.n("Bump", {"Height": h, "Strength": bump, "Distance": .02}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": rough, "Normal": bump_node}).outputs[0])


def cloth(name, a, b=None, scale=60.0, sheen=.3):
    g = NT(name)
    tc = g.n("TexCoord").outputs["Object"]
    weave = g.n("TexNoise", {"Vector": tc, "Scale": scale, "Detail": 2.0}).outputs[0]
    soft = g.n("TexNoise", {"Vector": tc, "Scale": 1.6, "Detail": 3.0}).outputs[0]
    c = g.mix(g.step(soft, .3, .7), colour(a), colour(b or a))
    bump = g.n("Bump", {"Height": weave, "Strength": .4, "Distance": .008}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .92, "Sheen Weight": sheen,
                                        "Sheen Roughness": .5, "Normal": bump}).outputs[0])


def lamp(name, at, watts, tint=(1, .64, .30), size=.12, spot=None, aim=(0, 0, 0)):
    """A light with its full strength kept, so `dim(level)` can turn it down and up again."""
    o = st.light(name, "SPOT" if spot else "POINT", at, aim, watts, tint, size, spot or 45, .6)

    def dim(value):
        o.data.energy = watts * value
        o.hide_render = value <= .001

    return dim


def quiet(o):
    """The camera sees it, but it throws no shadow and lights nothing (fog, dust, light in the air)."""
    for name in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_transmission",
                 "visible_volume_scatter"):
        setattr(o, name, False)


def cone(name, at, drop, top=.25, bottom=1.5, tint=(1, .60, .26)):
    """Light you can see in the air under a lamp. Returns its material for `level`."""
    m = cone_mat(name, tint, .1)
    g = Grid(name, [(48, 10, True, False)], m, uv=True)
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)[:, None]
    v = np.linspace(0, 1, 10)[None, :]
    r = top + (bottom - top) * v
    x, y, z = at
    g.set(np.stack([x + np.cos(a) * r, y + np.sin(a) * r, z - drop * v + 0 * a], -1))
    quiet(g.ob)
    return m


def dust(n=90, low=(-2.4, -2.2, .3), high=(2.4, 2.4, 3.4), seed=5):
    """Specks that drift in the light. Returns (material, tick)."""
    p = np.random.RandomState(seed).rand(n, 4)
    g = NT("dust")
    glow = g.n("Emission", {"Color": (1, .8, .55, 1), "Strength": g.value("k", .5)}).outputs[0]
    m = g.out(g.n("AddShader", {0: glow, 1: g.n("BsdfTransparent").outputs[0]}).outputs[0])
    specks = Grid("dust", [(6, 5, True, False)] * n, m)
    quiet(specks.ob)
    unit = ball((0, 0, 0), (1, 1, 1), 6, 5)[None]
    low, high = np.array(low), np.array(high)

    def tick(t):
        at = np.stack([p[:, 0] + .02 * np.sin(t * .7 + p[:, 3] * 9), p[:, 1] + .02 * np.cos(t * .5 + p[:, 2] * 8),
                       (p[:, 2] + t * .012 * (p[:, 3] - .3)) % 1], -1) * (high - low) + low
        specks.set(unit * (.0022 + .0032 * p[:, 3])[:, None, None, None] + at[:, None, None])

    tick(0.0)
    return m, tick


def rain(x=(-5, 5), y=(8, 12), top=7.0, n=200, seed=3):
    """Falling streaks for outside a window. Returns tick."""
    p = np.random.RandomState(seed).rand(n, 4)
    g = NT("rain")
    glow = g.n("Emission", {"Color": (.6, .75, 1, 1), "Strength": .16}).outputs[0]
    drops = Grid("rain", [(2, 2, False, False)] * n,
                 g.out(g.n("AddShader", {0: glow, 1: g.n("BsdfTransparent").outputs[0]}).outputs[0]))
    quiet(drops.ob)

    def tick(t):
        z = top - ((p[:, 2] * 9 + t * (9 + 3 * p[:, 3])) % 9)
        px, py = x[0] + (x[1] - x[0]) * p[:, 0], y[0] + (y[1] - y[0]) * p[:, 1]
        tall, w = .30 + .2 * p[:, 3], .006
        side = [np.stack([np.stack([px + s, py, z], -1), np.stack([px + s, py, z + tall], -1)], 1) for s in (-w, w)]
        drops.set(np.stack(side, 1))

    tick(0.0)
    return tick


def night_window(at, width, height, bars=(2, 3), frame=None, sky="#0B1A3C", glow=1.0, shine=700, facing=0):
    """A window with a night sky, a frame and bars. `facing` turns it: 0 looks toward the camera (-Y), 90
    sits on a left wall, -90 on a right wall. Returns `outside(moon, flash)`."""
    x, y, z = at
    a = math.radians(facing)

    def place(dx, dy, dz):
        return (x + dx * math.cos(a) - dy * math.sin(a), y + dx * math.sin(a) + dy * math.cos(a), z + dz)

    g = NT("night")
    up = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["Generated"]}).outputs[2]
    clouds = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": .9, "Detail": 5.0}).outputs[0]
    c = g.mix(g.step(up, .1, .95), tuple(v * 3.2 for v in colour(sky)), colour(sky))
    c = g.mix(g.math("MULTIPLY", g.step(clouds, .45, .75), .6), c, (.10, .14, .24))
    sky_m = g.out(g.n("Emission", {"Color": c, "Strength": g.value("k", glow)}).outputs[0])
    box("window_sky", (width, .04, height), place(0, .12, 0), sky_m, 0, (0, 0, facing))
    frame = frame or wood("window_wood", (.05, .02, .01), (.14, .06, .03))
    for side in (-1, 1):
        box("window_side", (.14, .22, height + .28), place(side * (width / 2 + .07), 0, 0), frame, .02, (0, 0, facing))
        box("window_top", (width + .28, .22, .14), place(0, 0, side * (height / 2 + .07)), frame, .02, (0, 0, facing))
    for i in range(1, bars[0]):
        box("window_bar", (.05, .08, height), place(-width / 2 + i * width / bars[0], .03, 0), frame, .01, (0, 0, facing))
    for i in range(1, bars[1]):
        box("window_bar", (width, .08, .05), place(0, .03, -height / 2 + i * height / bars[1]), frame, .01, (0, 0, facing))
    front = place(0, -.15, 0)
    moon = st.light("moonlight", "AREA", front, place(0, -4, -1.6), 0, (.42, .60, 1), min(width, height))
    moon.visible_camera = False

    def outside(level_, flash):
        moon.data.energy = shine * level_ * .12 + shine * 5 * flash
        moon.hide_render = moon.data.energy <= .01
        level(sky_m, glow * (.35 + .65 * level_) + 14 * flash)

    outside(1.0, 0.0)
    return outside


def material_names():
    return [m.name for m in bpy.data.materials]
