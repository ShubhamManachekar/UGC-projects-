"""A long hotel corridor at night: doors, wall lamps, a red runner, and a tall window at the end."""
import math

from kit import (
    Stage,
    box,
    cloth,
    colour,
    cone,
    dust,
    glow_mat,
    lamp,
    lathe,
    level,
    night_window,
    plain,
    plaster,
    rain,
    rod,
    wood,
)

INFO = {
    "name": "Hotel corridor",
    "about": "Closed doors, wall lamps, a red carpet and a window at the far end.",
    "words": ["corridor", "hallway", "hotel", "lodge", "गलियारा", "गलियारे", "होटल", "लॉज"],
    "light": "lamp",
    "without": ["daylight"],
    "room": {"near": 3.0, "far": 7.6, "side": 1.5, "swing": 16.0, "high": 3.2, "lens": 36.0},
    "look_at": (0.0, 3.0, 1.9),
    "tall": 5.0,
}
W, H, FRONT, END = 2.75, 5.3, -10.0, 15.0        # half width, height, where it starts and stops


def door(x, y, teak, dark, brass, plate):
    s = 1 if x > 0 else -1
    box("door", (.10, 1.75, 3.9), (x - s * .06, y, 1.95), teak, .02)
    for dy in (-1, 1):
        box("door_side", (.22, .16, 4.1), (x - s * .06, y + dy * .95, 2.05), dark, .025)
        for z, tall in ((1.0, 1.35), (2.75, 1.55)):
            box("door_panel", (.05, .62, tall), (x - s * .125, y + dy * .42, z), dark, .03)
    box("door_top", (.24, 2.2, .2), (x - s * .06, y, 4.1), dark, .03)
    knob = lathe("knob", [(0, 0), (.03, .01), (.03, .05), (.075, .09), (.075, .14), (0, .17)],
                 (x - s * .11, y - .68, 1.85), brass, 20)
    knob.rotation_euler = (0, -s * math.pi / 2, 0)
    box("number_plate", (.03, .42, .24), (x - s * .13, y, 3.35), plate, .01)


def build():
    teak = wood("door_wood", (.075, .028, .012), (.20, .085, .036))
    dark = wood("frame_wood", (.030, .012, .007), (.085, .036, .018))
    brass = plain("brass", colour("#C2913F"), .25, metal=1.0)
    wall = plaster("wallpaper", "#2C5B4F", "#1B3F3C", peel="#8F7B57")
    length, middle = END - FRONT, (END + FRONT) / 2
    box("floor", (2 * W, length, .1), (0, middle, -.05), wood("floor_boards", (.035, .016, .009), (.11, .05, .024), (14, .8, 1), .24), 0)
    box("runner", (2.5, length, .03), (0, middle, .012), cloth("runner", "#7A1418", "#520C12", 80), 0)
    for s in (-1, 1):
        box("runner_edge", (.10, length, .034), (s * 1.10, middle, .014), cloth("runner_gold", "#B98A3A", "#8E6526", 80), 0)
        box("wall", (.1, length, H), (s * (W + .05), middle, H / 2), wall, 0)
        box("wainscot", (.06, length, 1.55), (s * (W - .01), middle, .78), dark, 0)
        box("rail", (.13, length, .10), (s * (W - .04), middle, 1.58), teak, .02)
        box("skirting", (.10, length, .26), (s * (W - .03), middle, .13), teak, .02)
        box("cornice", (.24, length, .22), (s * (W - .08), middle, H - .11), dark, .04)
        for i in range(12):
            box("wainscot_panel", (.04, 1.5, 1.0), (s * (W - .05), FRONT + 1.2 + i * 2.05, .86), teak, .03)
    box("ceiling", (2 * W, length, .1), (0, middle, H + .05), plain("ceiling", colour("#3A3A34"), .9), 0)
    for i in range(6):
        box("beam", (2 * W, .22, .26), (0, -7 + i * 4.1, H - .13), dark, .03)
    box("end_wall", (2 * W, .1, H), (0, END, H / 2), wall, 0)
    plate = plain("plate", colour("#D8C48E"), .35, metal=.7)
    for s, places in ((-1, (-4.6, 2.3, 7.6, 12.2)), (1, (-1.7, 5.0, 10.0))):
        for y in places:
            door(s * W, y, teak, dark, brass, plate)
    outside = night_window((0, END - .22, 2.75), 2.1, 3.3, bars=(3, 4), glow=1.4, shine=1500)
    for s in (-1, 1):
        box("curtain", (.62, .16, 3.9), (s * 1.42, END - .36, 2.6), cloth("curtain", "#5A1620", "#35090F", 30), .07)
    box("table", (1.5, .5, .08), (0, END - .75, 1.15), teak, .02)
    for x in (-.65, .65):
        box("table_leg", (.08, .4, 1.1), (x, END - .75, .56), dark, .02)
    lathe("vase", [(0, 0), (.14, 0), (.22, .22), (.12, .45), (.16, .55)], (0, END - .75, 1.19), plain("vase", colour("#23606A"), .2, coat=.6))

    shade, bulb = glow_mat("shade", (1.0, .52, .20), 1.0), glow_mat("bulb", (1.0, .74, .40), 1.0)
    dims = []
    for i, y in enumerate((-3.2, .55, 4.0, 8.8, 13.2)):
        for s in (-1, 1):
            at = (s * (W - .28), y, 3.1)
            lathe("sconce", [(.10, 0), (.19, .34)], at, shade, 24, .008)
            rod("sconce_arm", [(s * (W - .02), y, 2.85), (s * (W - .16), y, 2.78), (s * (W - .28), y, 2.88), (s * (W - .28), y, 3.06)], .022, brass)
            if i < 4:
                dims.append(lamp("sconce", (s * (W - .45), y, 3.45), 26 if i else 16, size=.18))
    for y in (3.4, 10.3):
        rod("cord", [(0, y, H), (0, y, H - .75)], .012, dark)
        lathe("pendant", [(.05, .30), (.12, .26), (.34, .04), (.36, 0)], (0, y, H - 1.05), plain("enamel", colour("#1C2F2E"), .3, coat=.5), 32, .012)
        lathe("pendant_bulb", [(0, -.05), (.06, -.02), (.08, .05), (0, .13)], (0, y, H - 1.04), bulb, 20)
    dims.append(lamp("pendant", (0, 3.4, H - 1.12), 230, size=.10, spot=95, aim=(0, 3.4, 0)))
    dims.append(lamp("pendant_far", (0, 10.3, H - 1.12), 260, size=.10, spot=95, aim=(0, 10.3, 0)))
    haze = [cone("haze", (0, y, H - 1.1), 4.0, .34, 1.9) for y in (3.4, 10.3)]
    specks, drift = dust(90, (-2.0, -2.0, .3), (2.0, 6.0, 4.0))
    drops = rain((-1.2, 1.2), (END - .16, END - .14), 5.0, 1)

    def lamps(k):
        level(shade, 3.2 * k + .02)
        level(bulb, 16 * k)
        level(specks, .08 + .5 * k)
        for m in haze:
            level(m, .055 * k)
        for dim in dims:
            dim(k)

    def tick(t):
        drift(t)
        drops(t)

    return Stage(lamps=lamps, outside=outside, tick=tick)
