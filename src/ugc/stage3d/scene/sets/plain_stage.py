"""An empty stage: a floor that curves up into a coloured backdrop, with a soft pool of light."""
import numpy as np
from kit import NT, Grid, Stage, box, colour, dust, glow_mat, level, plain

INFO = {
    "name": "Plain stage",
    "about": "A smooth backdrop with nothing in the way. The quickest one to render.",
    "words": ["stage", "presenter", "explain", "मंच"],
    "light": "studio",
    "room": {"near": 2.8, "far": 9.0, "side": 3.0, "swing": 40.0, "high": 3.2, "lens": 46.0},
    "look_at": (0.0, 0.0, 1.4),
    "tall": 4.6,
}


def build():
    g = NT("backdrop")
    up = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["Generated"]}).outputs[2]
    grain = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 1.1, "Detail": 5.0}).outputs[0]
    c = g.mix(g.step(up, .0, .7), colour("#2C6A72"), colour("#152F45"))
    c = g.mix(g.math("MULTIPLY", g.step(grain, .45, .75), .35), c, colour("#3E8A86"))
    m = g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .62}).outputs[0])
    n = 40
    a = np.linspace(0, np.pi / 2, n - 16)
    y = np.concatenate([np.linspace(-9, 1.6, 8), 1.6 + 2.4 * np.sin(a), np.full(8, 4.0)])
    z = np.concatenate([np.zeros(8), 2.4 - 2.4 * np.cos(a), np.linspace(2.6, 11, 8)])
    x = np.linspace(-11, 11, 24)
    sheet = Grid("backdrop", [(24, n, False, False)], m)
    sheet.set(np.stack([np.repeat(x[:, None], n, 1), np.repeat(y[None], 24, 0), np.repeat(z[None], 24, 0)], -1))
    warm = glow_mat("strip", (1.0, .62, .28), 1.0)
    dark = plain("strip_case", (.02, .025, .03), .4, metal=.6)
    for s in (-1, 1):                                       # two light strips, so the look has something to dim
        box("strip", (.07, .07, 4.2), (s * 1.42, 2.6, 2.3), warm, .02)
        box("strip_case", (.13, .05, 4.4), (s * 1.42, 2.68, 2.3), dark, .02)
    specks, tick = dust(60)

    def lamps(k):
        level(warm, 5.0 * k + .05)
        level(specks, .08 + .4 * k)

    return Stage(lamps=lamps, tick=tick)
