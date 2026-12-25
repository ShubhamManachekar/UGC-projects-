"""An old hotel room: made bed, bedside lamp, wardrobe, a framed picture and rain on the window."""
import math

import numpy as np
from kit import (
    Grid,
    Stage,
    box,
    cloth,
    colour,
    dust,
    glow_mat,
    lamp,
    lathe,
    level,
    night_window,
    plain,
    plaster,
    rod,
    tube,
    wood,
)

INFO = {
    "name": "Hotel room",
    "about": "A made bed, a bedside lamp, a wardrobe that isn't quite shut and a night window.",
    "words": ["room", "bedroom", "bed", "guest", "wardrobe", "sleep", "कमरा", "कमरे", "बिस्तर", "नींद", "मेहमान"],
    "light": "lamp",
    "without": ["daylight"],
    "room": {"near": 3.0, "far": 7.2, "side": 1.7, "swing": 24.0, "high": 3.0, "lens": 38.0},
    "look_at": (.4, 2.0, 1.8),
    "tall": 4.8,
}
W, BACK, H = 4.5, 4.3, 5.2
WINDOW = -1.05


def bed(teak, dark):
    x, y = 3.05, 2.65
    sheet = cloth("sheet", "#D9CBB0", "#B9A98C", 90)
    blanket = cloth("blanket", "#7C2A2C", "#4E1520", 70)
    box("bed_base", (2.5, 3.1, .42), (x, y, .42), dark, .04)
    for dx in (-1.1, 1.1):
        for dy in (-1.4, 1.4):
            box("bed_foot", (.14, .14, .24), (x + dx, y + dy, .12), teak, .02)
    box("mattress", (2.36, 2.95, .40), (x, y, .80), sheet, .14)
    box("blanket", (2.52, 2.05, .30), (x, y - .50, .90), blanket, .13)
    box("blanket_fold", (2.54, .38, .16), (x, y + .54, 1.04), sheet, .07)
    for dx in (-.58, .58):
        box("pillow", (.98, .60, .30), (x + dx, y + 1.10, 1.14), sheet, .14, (14, 0, dx * 6))
    box("headboard", (2.7, .14, 1.9), (x, BACK - .12, 1.35), teak, .05)
    for dx in (-.85, 0, .85):
        box("headboard_panel", (.70, .06, .95), (x + dx, BACK - .21, 1.55), dark, .04)
    rod("headboard_top", [(x - 1.38, BACK - .12, 2.32), (x, BACK - .12, 2.48), (x + 1.38, BACK - .12, 2.32)], .075, teak)


def wardrobe(teak, dark, brass, black):
    x, y = -3.45, 3.35
    box("wardrobe", (1.7, 1.3, 3.9), (x, y, 1.95), dark, .03)
    box("wardrobe_top", (1.9, 1.45, .16), (x, y - .02, 3.96), teak, .04)
    box("wardrobe_dark", (1.45, .05, 3.5), (x, y - .645, 1.92), black, 0)
    box("wardrobe_door", (.76, .06, 3.5), (x - .40, y - .69, 1.92), teak, .02)
    box("wardrobe_open", (.76, .06, 3.5), (x + .69, y - .92, 1.92), teak, .02, (0, 0, -38))
    for dx, dy in ((-.10, -.75), (.47, -1.18)):
        lathe("wardrobe_knob", [(0, 0), (.02, .01), (.045, .05), (0, .08)], (x + dx, y + dy, 1.95), brass, 16).rotation_euler = (math.pi / 2, 0, 0)


def build():
    teak = wood("teak", (.060, .024, .011), (.175, .075, .033))
    dark = wood("teak_dark", (.030, .012, .007), (.085, .036, .018))
    brass = plain("brass", colour("#C2913F"), .25, metal=1.0)
    black = plain("black", (.002, .002, .003), .95)
    wall = plaster("wall", "#5E4A5C", "#3B2E42", peel="#A58A70", bump=.3)
    box("floor", (2 * W, 14, .1), (0, BACK - 7, -.05), wood("boards", (.040, .018, .010), (.13, .06, .028), (9, .7, 1), .30), 0)
    box("ceiling", (2 * W, 14, .1), (0, BACK - 7, H + .05), plain("ceiling", colour("#37323A"), .9), 0)
    box("back_wall", (2 * W, .1, H), (0, BACK + .05, H / 2), wall, 0)
    for s in (-1, 1):
        box("side_wall", (.1, 14, H), (s * (W + .05), BACK - 7, H / 2), wall, 0)
        box("side_skirting", (.08, 14, .28), (s * (W - .03), BACK - 7, .14), teak, .02)
    box("skirting", (2 * W, .08, .28), (0, BACK - .03, .14), teak, .02)
    box("picture_rail", (2 * W, .10, .10), (0, BACK - .04, 4.25), teak, .02)
    bed(teak, dark)
    wardrobe(teak, dark, brass, black)
    outside = night_window((WINDOW, BACK - .10, 2.75), 1.7, 2.5, bars=(2, 3), glow=1.5, shine=900)
    curtain = cloth("curtain", "#8A5A2C", "#553016", 40)
    folds = np.linspace(0, 1, 60)
    for s in (-1, 1):
        middle = WINDOW + s * 1.16
        x = middle + s * .44 * (folds - .5)
        wave = BACK - .34 + .07 * np.sin(folds * 34)
        g = Grid("curtain", [(60, 14, False, False)], curtain, solid=.02)
        z = np.linspace(.35, 4.35, 14)
        pinch = 1 - .35 * np.exp(-((z - 1.9) / .5) ** 2)
        g.set(np.stack([np.stack([middle + (x - middle) * p, wave, np.full(60, v)], -1) for v, p in zip(z, pinch)], 1))
    rod("curtain_rail", [(WINDOW - 1.5, BACK - .32, 4.38), (WINDOW + 1.5, BACK - .32, 4.38)], .035, brass)
    # bedside table, lamp, clock and a glass
    tx, ty = 1.36, 3.62
    box("side_table", (.72, .66, .08), (tx, ty, 1.16), teak, .02)
    box("side_table_body", (.62, .56, .62), (tx, ty, .84), dark, .02)
    for dx in (-.26, .26):
        for dy in (-.22, .22):
            box("side_table_leg", (.06, .06, .56), (tx + dx, ty + dy, .28), teak, .01)
    lathe("side_table_knob", [(0, 0), (.02, .01), (.04, .04), (0, .07)], (tx, ty - .29, .88), brass, 16).rotation_euler = (math.pi / 2, 0, 0)
    shade, bulb = glow_mat("shade", (1.0, .50, .18), 1.0), glow_mat("bulb", (1.0, .74, .40), 1.0)
    lathe("lamp_base", [(0, 0), (.16, 0), (.16, .03), (.05, .07), (.10, .20), (.11, .30), (.03, .42), (.025, .55), (0, .56)], (tx, ty, 1.2), plain("ceramic", colour("#1F5A60"), .2, coat=.7))
    lathe("lamp_shade", [(.30, 0), (.18, .40)], (tx, ty, 1.70), shade, 36, .008)
    lathe("lamp_bulb", [(0, 0), (.05, .03), (.05, .10), (0, .14)], (tx, ty, 1.76), bulb, 16)
    dims = [lamp("bedside", (tx, ty - .12, 1.98), 130, size=.16), lamp("bedside_up", (tx, ty - .05, 2.25), 60, size=.10)]
    # a hanging lamp in the middle, a rug, a suitcase, a picture
    rod("cord", [(-.2, 1.9, H), (-.2, 1.9, H - .95)], .012, dark)
    lathe("pendant", [(.05, .34), (.14, .30), (.40, .05), (.42, 0)], (-.2, 1.9, H - 1.28), plain("enamel", colour("#5A2A22"), .3, coat=.5), 36, .012)
    lathe("pendant_bulb", [(0, -.05), (.06, -.02), (.08, .05), (0, .13)], (-.2, 1.9, H - 1.26), bulb, 20)
    dims.append(lamp("pendant", (-.2, 1.9, H - 1.34), 330, size=.10, spot=100, aim=(-.2, 1.2, 0)))
    lathe("rug", [(0, .022), (1.62, .022), (1.66, .012), (1.67, 0)], (0, -.1, 0), cloth("rug", "#28545A", "#173A44", 70), 72)
    lathe("rug_ring", [(1.30, .027), (1.42, .027)], (0, -.1, 0), cloth("rug_gold", "#B98A3A", "#8E6526", 70), 72)
    case = cloth("case", "#6A4326", "#3F2514", 25, .05)
    box("suitcase", (1.05, .42, .74), (-1.75, 1.70, .39), case, .07, (0, 0, 14))
    for dx in (-.28, .28):
        box("suitcase_strap", (.08, .45, .77), (-1.75 + dx, 1.70 + dx * .25, .39), brass, .02, (0, 0, 14))
    ring = np.linspace(0, np.pi, 14)
    g = Grid("suitcase_handle", [(14, 10, False, True)], dark)
    g.set(tube(np.stack([-1.75 + .14 * np.cos(ring), 1.70 + .035 * np.cos(ring), .77 + .10 * np.sin(ring)], -1), .022, 10))
    box("picture_frame", (1.15, .07, .85), (3.05, BACK - .05, 3.35), brass, .03, (0, 4, 0))
    box("picture", (.98, .04, .68), (3.05, BACK - .10, 3.35), plaster("picture", "#4C6A5C", "#1E2F3C", peel="#C9A262"), 0, (0, 4, 0))
    specks, drift = dust(80, (-2.6, -1.8, .3), (2.6, 3.0, 4.0))

    def lamps(k):
        level(shade, 2.6 * k + .02)
        level(bulb, 15 * k)
        level(specks, .08 + .45 * k)
        for dim in dims:
            dim(k)

    return Stage(lamps=lamps, outside=outside, tick=drift)
