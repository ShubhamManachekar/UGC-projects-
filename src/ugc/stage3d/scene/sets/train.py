"""A local train coach at night: benches, hanging handles, tube lights, and lights rushing past outside."""
import math

import bpy
import numpy as np
from kit import (
    NT,
    Grid,
    Stage,
    box,
    colour,
    dust,
    glow_mat,
    lamp,
    lathe,
    level,
    plain,
    quiet,
    rod,
    tube,
)

INFO = {
    "name": "Local train coach",
    "about": "Empty benches, swinging handles, tube lights and the city going past outside.",
    "words": ["train", "local", "coach", "platform", "station", "railway", "metro", "ट्रेन", "लोकल", "डिब्बा",
              "डिब्बे", "प्लेटफ़ॉर्म", "प्लेटफॉर्म", "स्टेशन", "रेल"],
    "light": "lamp",
    "without": ["daylight"],
    "room": {"near": 3.0, "far": 7.4, "side": .85, "swing": 8.0, "high": 3.0, "lens": 34.0},
    "look_at": (0.0, 3.0, 1.8),
    "tall": 4.9,
}
W, H, FRONT, END = 3.1, 4.7, -9.0, 13.0


def steel(name, base, rough=.35, metal=.6):
    """Painted or bare metal with scratches, so long flat panels don't look like plastic."""
    g = NT(name)
    tc = g.n("TexCoord").outputs["Object"]
    lines = g.n("TexNoise", {"Vector": g.n("Mapping", {"Vector": tc, "Scale": (1.0, .15, 9.0)}).outputs[0],
                             "Scale": 5.0, "Detail": 6.0}).outputs[0]
    dirt = g.n("TexNoise", {"Vector": tc, "Scale": 1.3, "Detail": 6.0}).outputs[0]
    c = g.mix(g.math("MULTIPLY", g.step(dirt, .45, .75), .55), colour(base), tuple(v * .35 for v in colour(base)))
    r = g.math("MULTIPLY_ADD", lines, .35, rough - .15)
    bump = g.n("Bump", {"Height": lines, "Strength": .08, "Distance": .01}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": r, "Metallic": metal, "Normal": bump}).outputs[0])


def bench(x, y, shell, seat, bar, facing):
    s = 1 if x > 0 else -1
    wide = 1.62
    cx = s * (W - .12 - wide / 2)
    box("bench_seat", (wide, .78, .12), (cx, y, .92), seat, .05)
    box("bench_back", (wide, .12, 1.25), (cx, y + facing * .42, 1.62), seat, .05, (-facing * 6, 0, 0))
    for k in range(4):
        box("bench_slat", (wide - .14, .03, .05), (cx, y + facing * .34, 1.22 + k * .24), shell, .01, (-facing * 6, 0, 0))
    box("bench_leg", (.10, .55, .86), (cx - s * .55, y, .43), bar, .02)
    rod("bench_pole", [(cx - s * wide / 2, y + facing * .42, .05), (cx - s * wide / 2, y + facing * .42, H - .1)], .035, bar)
    g = Grid("bench_grip", [(16, 10, False, True)], bar)
    a = np.linspace(0, np.pi, 16)
    g.set(tube(np.stack([cx - s * (wide / 2 - .16 + .16 * np.cos(a)), 0 * a + y + facing * .45, 2.24 + .14 * np.sin(a)], -1), .024, 10))


def build():
    cream, green = steel("cream_panel", "#B9B08E", .42, .15), steel("green_panel", "#3E6A5E", .40, .2)
    bare = steel("bare_steel", "#9AA3A6", .28, .95)
    pole = plain("pole", colour("#8E979B"), .30, metal=.95)
    seat = steel("seat", "#7A4A2A", .38, .05)
    rubber = plain("rubber", (.012, .012, .014), .6)
    length, middle = END - FRONT, (END + FRONT) / 2
    # floor with raised ribs, walls, curved ceiling
    box("floor", (2 * W, length, .1), (0, middle, -.05), steel("floor", "#3B4244", .30, .4), 0)
    for i in range(9):
        box("floor_rib", (.05, length, .014), (-1.0 + i * .25, middle, .005), bare, 0)
    across, along = np.linspace(-1, 1, 40), np.linspace(FRONT, END, 6)
    roof = Grid("roof", [(40, 6, False, False)], cream)
    curve = H - .75 + .75 * np.sqrt(np.clip(1 - across ** 4, 0, 1))
    roof.set(np.stack([np.repeat(across[:, None] * W, 6, 1), np.repeat(along[None], 40, 0), np.repeat(curve[:, None], 6, 1)], -1))
    pitch = 2.75                                              # one bay: a window between two benches
    bays = [FRONT + pitch * (i + .5) for i in range(int(length / pitch))]
    sill, head = 1.72, 3.18
    for s in (-1, 1):
        x = s * (W + .05)
        box("side_low", (.1, length, sill), (x, middle, sill / 2), green, 0)
        box("side_high", (.1, length, H - head), (x, middle, (H + head) / 2), cream, 0)
        box("sill", (.20, length, .08), (s * (W - .03), middle, sill), bare, .02)
        box("window_head", (.14, length, .08), (s * (W - .02), middle, head), bare, .02)
        for y in bays:
            box("post", (.14, .95, head - sill), (s * (W + .03), y + pitch / 2, (head + sill) / 2), cream, .02)
            for k in range(5):
                rod("window_bar", [(s * (W + .02), y - .92, sill + .22 + k * .25), (s * (W + .02), y + .92, sill + .22 + k * .25)], .018, pole, 8)
        for y in bays:
            bench(s * W, y - .86, green, seat, pole, -1)
            bench(s * W, y + .86, green, seat, pole, 1)
        # luggage rack
        for k in range(4):
            rod("rack", [(s * (W - .16 - k * .20), FRONT, 3.52 - .02 * k), (s * (W - .16 - k * .20), END, 3.52 - .02 * k)], .020, pole, 8)
        for y in bays:
            box("rack_arm", (.85, .05, .07), (s * (W - .44), y + pitch / 2, 3.47), bare, .01)
        rod("handle_rail", [(s * .82, FRONT, 4.02), (s * .82, END, 4.02)], .032, pole)
    # end of the coach: a wall with a door and its little round window
    box("end_wall", (2 * W, .1, H), (0, END, H / 2), cream, 0)
    box("end_door", (1.5, .08, 3.5), (0, END - .08, 1.75), green, .04)
    box("end_door_window", (.72, .05, .95), (0, END - .13, 2.55), plain("glass", (.004, .006, .010), .08, coat=1.0), .05)
    box("end_door_handle", (.05, .08, .42), (.55, END - .16, 1.75), bare, .02)

    # handles: a strap and a triangle, each swinging by itself around the rail
    pivots = []
    ring_at = np.radians([90, 210, 330, 450])
    corners = np.stack([.155 * np.cos(ring_at), 0 * ring_at, .155 * np.sin(ring_at)], -1)
    loop = np.concatenate([np.linspace(corners[i], corners[i + 1], 9)[:-1] for i in range(3)])
    for s in (-1, 1):
        for i, y in enumerate(np.arange(-3.4, 11.5, .92)):
            pivot = bpy.data.objects.new("handle", None)
            bpy.context.scene.collection.objects.link(pivot)
            pivot.location = (s * .82, y, 4.02)
            strap = box("handle_strap", (.055, .02, .50), (0, 0, -.27), rubber, .008)
            tri = Grid("handle_ring", [(len(loop), 8, True, True)], rubber)
            tri.set(tube(loop + [0, 0, -.62], .021, 8, up=(0, 1, 0), closed=True))
            strap.parent = tri.ob.parent = pivot
            pivots.append((pivot, i * .7 + (s > 0) * 1.9))

    # tube lights along the roof
    tubes = glow_mat("tube_light", (.92, 1.0, .86), 1.0)
    dims = []
    for i, y in enumerate((-4.6, -.9, 2.8, 6.5, 10.2)):
        box("tube_case", (.26, 1.5, .10), (0, y, H - .10), cream, .03)
        rod("tube", [(0, y - .66, H - .20), (0, y + .66, H - .20)], .038, tubes)
        if i:
            dims.append(lamp("tube", (0, y, H - .42), 420, (.88, 1.0, .84), .45, 150, (0, y, 0)))
            dims.append(lamp("tube_up", (0, y, H - 1.0), 16, (.88, 1.0, .84), .5))
    for y in (1.0, 8.4):                                      # ceiling fans in their cages
        lathe("fan_cage", [(.42, 0), (.40, -.10), (.24, -.20), (0, -.23)], (0, y, H - .06), bare, 28, .008)

    # outside: dark, with lit windows and lamps that rush past
    night = glow_mat("night", (.010, .018, .045), 1.0)
    for s in (-1, 1):
        box("night", (.1, length + 10, 9), (s * (W + 6.5), middle, 2.5), night, 0)
    rs = np.random.RandomState(4)
    n = 70
    where = rs.rand(n, 4)
    city = Grid("city", [(2, 2, False, False)] * n, glow_mat("city", (1.0, .62, .28), 7.0))
    quiet(city.ob)
    span = length + 14
    flash_light = [lamp("sky_flash", (s * (W + 3.5), 1.5, 4.2), 1.0, (.62, .78, 1), 1.6, 120, (0, 1.5, 1.2)) for s in (-1, 1)]
    passing = lamp("passing", (W + 1.1, 0, 2.9), 210, (1.0, .66, .32), .25, 110, (0, 0, 1.2))
    passer = bpy.data.objects["passing"]

    def outside(moon, flash):
        level(night, .8 + .8 * moon + 26 * flash)
        for dim in flash_light:
            dim(60 * moon + 5200 * flash)

    def tick(t):
        for pivot, phase in pivots:
            pivot.rotation_euler = (.05 * math.sin(t * 2.6 + phase * .4), .10 * math.sin(t * 3.3 + phase) + .03 * math.sin(t * 7.1), 0)
        far = W + 1.6 + 4.2 * where[:, 1]
        side = np.where(where[:, 3] > .5, 1, -1)
        y = (where[:, 0] * span - t * 26 / (1 + .35 * where[:, 1] * 4)) % span + FRONT - 7
        z = 1.2 + 2.9 * where[:, 2]
        tall, wide = .05 + .10 * where[:, 1], .30 + .5 * (1 - where[:, 1])
        quads = [np.stack([np.stack([side * far, y + a, z + b], -1) for b in (0, tall)], 1) for a in (0, wide)]
        city.set(np.stack(quads, 1))
        passer.location.y = 9.0 - (t * 13.0) % 22.0            # one near lamp sweeps through the coach
        drift(t)

    specks, drift = dust(70, (-2.0, -2.0, .4), (2.0, 4.0, 4.0))

    def lamps(k):
        level(tubes, 11 * k + .03)
        level(specks, .06 + .35 * k)
        passing(1.0 if k > .001 else .55)
        for dim in dims:
            dim(k)

    tick(0.0)
    return Stage(lamps=lamps, outside=outside, tick=tick)
