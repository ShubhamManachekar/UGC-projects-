"""Channel mascot: a firefly, built and posed entirely from numbers (Blender bpy).

    import mascot
    m = mascot.Mascot(style="firefly")
    m.pose(mascot.NEUTRAL)            # dict of named controls, see CONTROLS in README

Faces -Y, up is +Z, stands on z=0, about 2.3 units tall.
"""
import bpy, math
import numpy as np
from mathutils import Matrix, Vector, Euler

rad = np.radians

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

# ------------------------------------------------------------------ meshes
class Grid:
    """A mesh made of one or more (nu x nv) point grids; points can be rewritten every frame."""
    def __init__(self, name, shapes, mat, parent=None, solid=0.0, attrs=(), uv=False, coll=None):
        faces, off = [], 0
        for nu, nv, cu, cv in shapes:
            iu = np.arange(nu if cu else nu - 1); iv = np.arange(nv if cv else nv - 1)
            I, J = np.meshgrid(iu, iv, indexing="ij")
            I2, J2 = (I + 1) % nu, (J + 1) % nv
            f = np.stack([I * nv + J, I2 * nv + J, I2 * nv + J2, I * nv + J2], -1).reshape(-1, 4) + off
            faces.append(f); off += nu * nv
        self.n = off
        me = bpy.data.meshes.new(name)
        me.from_pydata(np.zeros((off, 3)).tolist(), [], np.concatenate(faces).tolist())
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
        for a in attrs:
            kind = "FLOAT_COLOR" if a.startswith("c_") else "FLOAT"
            me.attributes.new(a, kind, "POINT")
        self.me = me
        self.ob = bpy.data.objects.new(name, me)
        (coll or bpy.context.scene.collection).objects.link(self.ob)
        if parent: self.ob.parent = parent
        for mt in (mat if isinstance(mat, (list, tuple)) else [mat]): me.materials.append(mt)
        if solid:
            s = self.ob.modifiers.new("solid", "SOLIDIFY"); s.thickness = solid; s.offset = 0
        if uv:
            layer = me.uv_layers.new(name="UVMap")
            co = []
            for nu, nv, cu, cv in shapes:
                U, V = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
                co.append(np.stack([U, V], -1).reshape(-1, 2))
            co = np.concatenate(co)
            vi = np.zeros(len(me.loops), int); me.loops.foreach_get("vertex_index", vi)
            layer.data.foreach_set("uv", co[vi].ravel())
    def set(self, *grids, **attrs):
        P = np.concatenate([np.asarray(g, float).reshape(-1, 3) for g in grids])
        assert len(P) == self.n, (self.ob.name, len(P), self.n)
        self.me.vertices.foreach_set("co", P.astype(np.float32).ravel())
        for k, v in attrs.items():
            a = self.me.attributes[k]
            if k.startswith("c_"):
                c = np.ones((self.n, 4), np.float32); c[:, :3] = np.asarray(v).reshape(-1, 3)
                a.data.foreach_set("color", c.ravel())
            else:
                a.data.foreach_set("value", np.broadcast_to(np.asarray(v, np.float32).ravel(), (self.n,)).copy())
        self.me.update()

def tube(path, radius, nseg=16, flat=1.0, up=(0, 0, 1), cap=True, closed=False):
    """Rings around a path (n,3); returns (n, nseg, 3). radius scalar or (n,). flat squashes along 'up'."""
    P = np.asarray(path, float); n = len(P)
    r = np.broadcast_to(np.asarray(radius, float), (n,)).copy()
    if closed: T = np.roll(P, -1, 0) - np.roll(P, 1, 0)
    else: T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
    N = np.zeros_like(P); v = np.asarray(up, float)
    for i in range(n):
        w = v - T[i] * v.dot(T[i])
        if np.linalg.norm(w) < 1e-3: w = np.cross(T[i], [1, 0, 0.3])
        N[i] = w / np.linalg.norm(w); v = N[i] if not closed else np.asarray(up, float)
    B = np.cross(T, N)
    if cap and not closed:                       # rounded ends
        k = max(2, n // 10)
        d = np.cumsum(np.r_[0, np.linalg.norm(np.diff(P, axis=0), axis=1)])
        for i in range(n):
            e = min(d[i], d[-1] - d[i])
            if e < r[i]: r[i] *= math.sqrt(max(0.0, 1 - (1 - e / r[i]) ** 2))
    a = np.linspace(0, 2 * np.pi, nseg, endpoint=False)
    return P[:, None] + (np.cos(a)[None, :, None] * N[:, None] * flat + np.sin(a)[None, :, None] * B[:, None]) * r[:, None, None]

def endpts(n):                                    # denser samples at both ends, for round caps
    return 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n))

def bez(p0, p1, p2, p3, n):
    t = endpts(n)[:, None]
    return (1-t)**3*np.array(p0)+3*(1-t)**2*t*np.array(p1)+3*(1-t)*t*t*np.array(p2)+t**3*np.array(p3)

def ball(c, r, nu=24, nv=17):
    a = np.linspace(0, 2*np.pi, nu, endpoint=False); e = np.linspace(-np.pi/2, np.pi/2, nv)
    A, E = np.meshgrid(a, e, indexing="ij")
    return np.array(c) + np.stack([np.cos(A)*np.cos(E), np.sin(A)*np.cos(E), np.sin(E)], -1) * np.array(r)

# --------------------------------------------------------------- materials
def srgb(h):
    c = np.array([int(h[i:i+2], 16) for i in (1, 3, 5)]) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)

class NT:
    """Tiny helper to write shader graphs as code."""
    def __init__(self, name):
        self.m = bpy.data.materials.new(name); self.m.use_nodes = True
        self.t = self.m.node_tree; self.t.nodes.clear()
    def n(self, kind, inp=None, **props):
        nd = self.t.nodes.new("ShaderNode" + kind)
        for k, v in props.items(): setattr(nd, k, v)
        for k, v in (inp or {}).items():
            s = nd.inputs[k]
            if hasattr(v, "links"): self.t.links.new(v, s)
            else: s.default_value = v
        return nd
    def math(self, op, a, b=0.0, c=0.0, clamp=False):
        return self.n("Math", {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp).outputs[0]
    def step(self, x, lo, hi):
        nd = self.n("MapRange", {"Value": x, "From Min": lo, "From Max": hi}, interpolation_type="SMOOTHSTEP")
        return nd.outputs[0]
    def mix(self, f, a, b):
        nd = self.n("Mix", data_type="RGBA")
        for i, v in ((0, f), (6, a), (7, b)):
            if hasattr(v, "links"): self.t.links.new(v, nd.inputs[i])
            else: nd.inputs[i].default_value = (*v, 1) if (i and len(v) == 3) else v
        return nd.outputs[2]
    def attr(self, name, vec=False):
        nd = self.n("Attribute", attribute_name=name); return nd.outputs["Color" if vec else "Fac"]
    def out(self, sh):
        self.n("OutputMaterial", {"Surface": sh}); return self.m
    def value(self, name, v):
        nd = self.n("Value"); nd.name = nd.label = name; nd.outputs[0].default_value = v; return nd.outputs[0]
    def rgb(self, name, v):
        nd = self.n("RGB"); nd.name = nd.label = name; nd.outputs[0].default_value = (*v, 1); return nd.outputs[0]

def c4(c): return (*c, 1)

def skin_mat(name, hole=False, rough=.5, sss=.12, bump=.05, scale=38):
    g = NT(name); col = g.attr("c_col", True)
    tc = g.n("TexCoord").outputs["Object"]
    nz = g.n("TexNoise", {"Vector": tc, "Scale": scale, "Detail": 3.0}).outputs[0]
    big = g.n("TexNoise", {"Vector": tc, "Scale": 5.0, "Detail": 2.0}).outputs[0]
    hsv = g.n("HueSaturation", {"Color": col, "Value": g.math("MULTIPLY_ADD", big, .30, .85)}).outputs[0]
    b = g.n("Bump", {"Height": nz, "Strength": bump, "Distance": .02}).outputs[0]
    p = g.n("BsdfPrincipled", {"Base Color": hsv, "Roughness": rough, "Subsurface Weight": sss, "Subsurface Radius": (.10, .07, .05),
            "Subsurface Scale": .35, "Coat Weight": .12, "Coat Roughness": .35, "Sheen Weight": .25, "Sheen Roughness": .4, "Normal": b}).outputs[0]
    if hole:
        f = g.n("Math", {0: g.attr("hole"), 1: 0.0}, operation="GREATER_THAN").outputs[0]
        p = g.n("MixShader", {0: f, 1: p, 2: g.n("BsdfTransparent").outputs[0]}).outputs[0]
    return g.out(p)

def plain(name, col, rough=.5, coat=0., metal=0., emit=0., sheen=0., sss=0.):
    g = NT(name)
    return g.out(g.n("BsdfPrincipled", {"Base Color": c4(col), "Roughness": rough, "Coat Weight": coat, "Metallic": metal,
        "Emission Color": c4(col), "Emission Strength": emit, "Sheen Weight": sheen, "Subsurface Weight": sss,
        "Subsurface Radius": (.1, .05, .04), "Subsurface Scale": .3}).outputs[0])

def eye_mat(name, iris):
    g = NT(name); a = g.attr("ang"); ir = g.attr("ir"); pr = g.attr("pr")
    white = (.90, .90, .86)
    t = g.n("Math", {0: a, 1: ir}, operation="DIVIDE").outputs[0]
    lo, hi = iris
    irc = g.mix(g.step(t, .35, .95), hi, lo)
    e1 = g.step(g.math("SUBTRACT", a, pr), -.014, .014)
    c = g.mix(e1, (.006, .005, .010), irc)
    ring = g.step(t, .80, 1.0)
    c = g.mix(g.math("MULTIPLY", ring, .85), c, (.012, .010, .015))
    c = g.mix(g.step(g.math("SUBTRACT", a, ir), -.012, .016), c, white)
    # soft shade under the upper lid
    c = g.mix(g.math("MULTIPLY", g.attr("shade"), .55), c, (.10, .13, .17))
    h = g.math("MAXIMUM", g.step(g.attr("h1"), .150, .135), g.math("MULTIPLY", g.step(g.attr("h2"), .070, .058), .6))
    hl = g.math("MULTIPLY", h, g.value("spark", 1.0))
    p = g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .12, "Coat Weight": .6, "Coat Roughness": .03,
            "Emission Color": (1, 1, 1, 1), "Emission Strength": g.math("MULTIPLY", hl, 1.6)}).outputs[0]
    return g.out(p)

def belly_mat(name, dark, belly=None):
    g = NT(name); seg = g.attr("seg"); mask = g.attr("mask")
    nz = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 9.0, "Detail": 2.0}).outputs[0]
    hot = g.rgb("glow_hot", (1.0, .72, .28)); edge = g.rgb("glow_edge", (1.0, .27, .03))
    f = g.math("MULTIPLY", g.step(seg, .05, .95), g.math("MULTIPLY_ADD", nz, .5, .72))
    col = g.mix(f, edge, hot)
    base = g.mix(mask, dark, g.mix(f, *(belly or ((.32, .07, .01), (.92, .40, .07)))))
    st = g.math("MULTIPLY", g.math("MULTIPLY", g.value("glow", 1.0), mask), g.math("MULTIPLY_ADD", f, 1.0, .16))
    p = g.n("BsdfPrincipled", {"Base Color": base, "Roughness": g.math("MULTIPLY_ADD", mask, -.25, .62), "Coat Weight": g.math("MULTIPLY", mask, .5), "Coat Roughness": .15,
            "Emission Color": col, "Emission Strength": st}).outputs[0]
    return g.out(p)

def bulb_mat(name):
    g = NT(name); hot = g.rgb("glow_hot", (1.0, .72, .28))
    lw = g.n("LayerWeight", {"Blend": .35}).outputs["Facing"]
    st = g.math("MULTIPLY", g.value("glow", 1.0), g.math("MULTIPLY_ADD", g.math("SUBTRACT", 1.0, lw), 1.3, .35))
    return g.out(g.n("BsdfPrincipled", {"Base Color": (.9, .6, .25, 1), "Roughness": .25, "Emission Color": hot, "Emission Strength": st}).outputs[0])

def coat_mat(name, a, b):
    g = NT(name); tc = g.n("TexCoord").outputs["UV"]
    sep = g.n("SeparateXYZ", {"Vector": tc}); u, v = sep.outputs[0], sep.outputs[1]
    nz = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 6.0, "Detail": 4.0}).outputs[0]
    rib = g.math("ABSOLUTE", g.math("SINE", g.math("MULTIPLY", u, 22.0)))
    c = g.mix(g.math("MULTIPLY_ADD", nz, 1.0, -.1, clamp=True), a, b)
    c = g.mix(g.math("MULTIPLY", g.step(v, .35, 0.0), .55), c, (.018, .010, .02))
    bp = g.n("Bump", {"Height": g.math("ADD", g.step(rib, 0, .35), g.math("MULTIPLY", nz, .25)), "Strength": .35, "Distance": .012}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .34, "Coat Weight": .7, "Coat Roughness": .18, "Normal": bp}).outputs[0])

def cloth_mat(name, base, s1, s2, nu, nv):
    """Gamcha check."""
    g = NT(name); sep = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["UV"]})
    def stripes(x, k, w): return g.step(g.math("ABSOLUTE", g.math("SUBTRACT", g.math("FRACT", g.math("MULTIPLY", x, k)), .5)), w + .03, w - .03)
    su, sv = stripes(sep.outputs[0], nu, .13), stripes(sep.outputs[1], nv, .13)
    tu, tv = stripes(g.math("ADD", sep.outputs[0], .5 / nu), nu, .035), stripes(g.math("ADD", sep.outputs[1], .5 / nv), nv, .035)
    c = g.mix(g.math("MULTIPLY", g.math("ADD", su, sv, clamp=False), .5), base, s1)
    c = g.mix(g.math("MULTIPLY", g.math("MAXIMUM", tu, tv), .8), c, s2)
    wv = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 130.0, "Detail": 1.0}).outputs[0]
    bp = g.n("Bump", {"Height": wv, "Strength": .35, "Distance": .006}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .85, "Sheen Weight": .6, "Sheen Roughness": .4, "Normal": bp}).outputs[0])

def wing_mat(name):
    g = NT(name); sep = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["UV"]})
    vein = g.step(g.math("ABSOLUTE", g.math("SINE", g.math("MULTIPLY", sep.outputs[1], 14.0))), .16, .02)
    p = g.n("BsdfPrincipled", {"Base Color": g.mix(vein, (.75, .92, .95), (.30, .42, .45)), "Roughness": .15, "Coat Weight": .4,
            "Alpha": g.math("MULTIPLY_ADD", vein, .45, .26), "Emission Color": (.8, .95, 1, 1), "Emission Strength": .05}).outputs[0]
    return g.out(p)

# ------------------------------------------------------------------ styles
STYLES = {
    "firefly": dict(skin="#3FA79B", skin2="#12505A", face="#69C7B2", blush="#E0705A", brow="#0D2A35", line="#0B2029",
                    iris=("#A85A0C", "#F0B02E"), coat=("#8A2B2A", "#5A1620"), trim="#D9A441", shoe="#5B1F1C",
                    cloth=("#E3A92F", "#A8322A", "#F6E7C4"), glow=((1.0, .55, .12), (1.0, .16, .01)), dark="#123A44"),
    "clay": dict(kind="clay", skin="#C96A3C", skin2="#8E3E22", face="#E08E5C", blush="#C2402E", brow="#3A1710", line="#2E120C",
                    iris=("#0E5A5E", "#35B6A6"), coat=("#274A86", "#16294F"), trim="#F2E6CF", shoe="#2B2018",
                    cloth=("#F1E4C8", "#B23A2C", "#2C5A7A"), glow=((1, .5, .1), (1, .2, .0)), dark="#7A3520", belly=("#A54D2A", "#E9CFA4")),
    "jackal": dict(kind="jackal", skin="#C98A4B", skin2="#5E4030", face="#F0D9B0", blush="#D9694E", brow="#33211A", line="#24160F",
                    iris=("#3E7A2C", "#B7D24B"), coat=("#4E5B3A", "#2C3626"), trim="#B98A44", shoe="#3A2418",
                    cloth=("#B8352C", "#F1E1C0", "#5B1620"), glow=((1, .5, .1), (1, .2, .0)), dark="#8A6440", belly=("#CFA874", "#F2DFBC")),
}

# --------------------------------------------------------------- controls
from mascot_controls import NEUTRAL

HEAD_C = np.array([0, 0, 1.56]); HIP = np.array([0, 0, .42])

class Mascot:
    def __init__(self, style="firefly", coll=None, cast=0.):
        S = self.S = {k: v if k in ("kind", "belly") else (tuple(srgb(x) if isinstance(x, str) else np.array(x) for x in v) if isinstance(v, tuple) else srgb(v)) for k, v in STYLES[style].items()}
        self.style = style; self.kind = STYLES[style].get("kind", "firefly"); self.kglow = 1. if self.kind == "firefly" else .0
        if coll is None:
            coll = bpy.data.collections.new("Mascot"); bpy.context.scene.collection.children.link(coll)
        self.coll = coll
        def emp(name, par=None):
            o = bpy.data.objects.new(name, None); coll.objects.link(o); o.parent = par; return o
        self.root = emp("M_root"); self.body = emp("M_body", self.root); self.head = emp("M_head", self.body)
        K = dict(coll=coll)
        skin = skin_mat("M_skin"); self.skin_head = skin_mat("M_skin_head", hole=True)
        line = plain("M_line", S["line"], .5); brow = plain("M_brow", S["brow"], .55, sheen=.4)
        self.m_eye = eye_mat("M_eye", S["iris"]); self.m_belly = belly_mat("M_belly", tuple(S["dark"]), [tuple(srgb(x)) for x in S["belly"]] if "belly" in S else None); self.m_bulb = bulb_mat("M_bulb")
        trim = plain("M_trim", S["trim"], .28, coat=.3, metal=.75)
        coat = coat_mat("M_coat", tuple(S["coat"][0]), tuple(S["coat"][1]))
        drop = plain("M_drop", (.45, .80, .95), .05, coat=1., emit=.25)
        # head
        nu, nv = 420, 200; self.hn = (nu, nv)
        t = np.linspace(-1, 1, nu, endpoint=False); self.th = np.pi * (0.65 * t + 0.35 * t ** 3)
        p = np.linspace(-1, 1, nv); self.ph = np.pi / 2 * (0.75 * p + 0.25 * p ** 3)
        self.TH, self.PH = np.meshgrid(self.th, self.ph, indexing="ij")
        H = self.head
        self.g_head = Grid("M_head_mesh", [(nu, nv, True, False)], self.skin_head, H, attrs=("c_col", "hole"), **K)
        self.g_cav = Grid("M_mouth_inside", [(96, 14, True, False)], plain("M_cavity", (.10, .010, .016), .6), H, **K)
        g = NT("M_teeth"); sep = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["UV"]})
        ln = g.math("MULTIPLY", g.step(g.math("ABSOLUTE", g.math("SUBTRACT", g.math("FRACT", g.math("MULTIPLY", sep.outputs[0], 9.0)), .5)), .035, .010), g.value("lines", 0.))
        tm = g.out(g.n("BsdfPrincipled", {"Base Color": g.mix(ln, (.86, .82, .72), (.25, .18, .15)), "Roughness": .25, "Coat Weight": .4, "Emission Color": (.9, .85, .75, 1), "Emission Strength": .04}).outputs[0]); self.m_teeth = tm
        self.g_teeth = Grid("M_teeth", [(48, 14, False, True)] * 2, tm, H, uv=True, **K)
        self.g_tongue = Grid("M_tongue", [(28, 19, True, False)], plain("M_tongue", srgb("#E0605C"), .35, coat=.4, sss=.2), H, **K)
        self.g_lip = Grid("M_lips", [(120, 10, True, True)], line, H, **K)
        self.g_eye, self.g_lidu, self.g_lidl, self.g_lash = {}, {}, {}, {}
        for s in "lr":
            self.g_eye[s] = Grid("M_eye_" + s, [(96, 64, True, False)], self.m_eye, H, attrs=("ang", "ir", "pr", "h1", "h2", "shade"), **K)
            self.g_lidu[s] = Grid("M_lid_up_" + s, [(56, 24, False, False)], skin, H, attrs=("c_col",), **K)
            self.g_lidl[s] = Grid("M_lid_low_" + s, [(56, 24, False, False)], skin, H, attrs=("c_col",), **K)
            self.g_lash[s] = Grid("M_lash_" + s, [(56, 10, False, True)] * 2, line, H, **K)
        self.g_brow = Grid("M_brows", [(40, 14, False, True)] * 2, brow, H, **K)
        self.g_ant = Grid("M_antennae", [(40, 12, False, True)] * 2, plain("M_ant", S["skin2"], .45), H, **K)
        self.g_bulb = Grid("M_ant_bulbs", [(24, 17, True, False)] * 2, self.m_bulb, H, **K)
        self.g_drop = Grid("M_drops", [(20, 15, True, False)] * 3, drop, H, **K)
        # body
        B = self.body
        self.g_body = Grid("M_body_mesh", [(96, 80, True, False)], self.m_belly, B, attrs=("seg", "mask"), **K)
        self.g_coat = Grid("M_coat", [(60, 50, False, False)] * 2, coat, B, solid=.022, uv=True, **K)
        self.g_trim = Grid("M_coat_trim", [(150, 8, False, True)] * 2, trim, B, **K)
        self.g_wing = Grid("M_wings", [(24, 14, False, False)] * 4, wing_mat("M_wing"), B, uv=True, **K)
        cl = S["cloth"]
        self.g_scarf = Grid("M_scarf", [(96, 20, True, True)], cloth_mat("M_cloth_ring", tuple(cl[0]), tuple(cl[1]), tuple(cl[2]), 22, 6), B, uv=True, **K)
        self.g_ends = Grid("M_scarf_ends", [(30, 16, False, False)] * 2, cloth_mat("M_cloth_ends", tuple(cl[0]), tuple(cl[1]), tuple(cl[2]), 8, 3), B, solid=.016, uv=True, **K)
        self.g_arm = Grid("M_arms", [(40, 18, False, True)] * 2, skin, B, attrs=("c_col",), **K)
        self.g_cuff = Grid("M_cuffs", [(24, 10, True, True)] * 2, trim, B, **K)
        self.g_hand = {}
        for s in "lr":
            h = Grid("M_hand_" + s, [(24, 17, True, False)] + [(18, 12, False, True)] * 5, skin, B, attrs=("c_col",), **K)
            md = h.ob.modifiers.new("remesh", "REMESH"); md.mode = "VOXEL"; md.voxel_size = .0075; md.use_smooth_shade = True
            sm = h.ob.modifiers.new("smooth", "SMOOTH"); sm.factor = .5; sm.iterations = 7
            h.me.materials.clear(); h.me.materials.append(self._flat_skin())
            self.g_hand[s] = h
        self.g_leg = Grid("M_legs", [(24, 16, False, True)] * 2, skin, self.root, attrs=("c_col",), **K)
        self.g_shoe = Grid("M_shoes", [(40, 25, True, False)] * 2, plain("M_shoe", S["shoe"], .38, coat=.4), self.root, **K)
        self.g_strim = Grid("M_shoe_trim", [(40, 8, True, True)] * 2, trim, self.root, **K)
        if self.kind == "clay":
            self.g_x = Grid("M_rim", [(72, 16, True, True), (72, 20, True, False)] + [(20, 11, False, False)] * 5, [skin], H, attrs=("c_col",), **K)
        elif self.kind == "jackal":
            self.g_x = Grid("M_ears", [(30, 22, True, False)] * 2 + [(30, 22, True, False)] * 2 + [(48, 30, True, False), (28, 19, True, False)], [skin], H, attrs=("c_col",), **K)
            self.g_tail = Grid("M_tail", [(40, 24, False, True)], skin, B, attrs=("c_col",), **K)
        d = bpy.data.lights.new("M_belly_light", "POINT"); d.shadow_soft_size = .16; self.lamp = bpy.data.objects.new("M_belly_light", d)
        coll.objects.link(self.lamp); self.lamp.parent = self.body; self.lamp.location = (0, -.62, .60); self.lamp.visible_glossy = False
        self.cast = cast                                   # how strongly the belly lights the room (watts at glow 1)
        self.P = None
        self.pose(NEUTRAL)

    def _flat_skin(self):
        if "M_skin_hand" in bpy.data.materials: return bpy.data.materials["M_skin_hand"]
        g = NT("M_skin_hand"); S = self.S
        nz = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 7.0, "Detail": 2.0}).outputs[0]
        c = g.mix(g.step(nz, .2, .8), tuple(S["skin"] * .85), tuple(S["skin"] * 1.1))
        c = g.mix(g.value("pale", 0.), c, (.45, .62, .62))
        return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .5, "Subsurface Weight": .12, "Subsurface Radius": (.10, .07, .05), "Subsurface Scale": .3,
            "Coat Weight": .12, "Coat Roughness": .35, "Sheen Weight": .25}).outputs[0])

    # ---- head surface: angles -> point (head space)
    def _hs(self, th, ph, P):
        cp = np.abs(np.cos(ph)) ** .80; sp = np.sin(ph); sp = np.sign(sp) * np.abs(sp) ** .93
        x, y, z = np.sin(th) * cp, -np.cos(th) * cp, sp
        w = 1 + .06 * np.exp(-((z + .30) / .55) ** 2) - .045 * smooth(.0, 1, z)
        X, Y = .580 * x * w, .50 * y * (1 + .05 * np.exp(-((z + .2) / .4) ** 2))
        Z = np.where(z > 0, .50 * z, .44 * z)
        front = smooth(.25, .85, -y)
        # jaw drop, cheeks, puffed cheeks
        Z = Z - (P["jaw"] * .19) * smooth(-.02, -.34, Z) * (0.35 + .65 * front)
        for s in (-1, 1):
            g = np.exp(-(((X - s * .33) / .13) ** 2 + ((Z + .10) / .10) ** 2)) * smooth(0, .4, -y)
            k = .035 * P["cheek"] + .085 * P["puff"]
            Y = Y - g * k; X = X + s * g * k * .8; Z = Z + g * .02 * P["cheek"]
        q = P["head_squash"]
        return np.stack([X * (1 - .5 * q), Y * (1 - .5 * q), Z * (1 + q)], -1)

    def _front(self, x, z, off=0.0):
        """Point of the head surface that sits at (x, z) seen from the front, pushed out by off."""
        x = np.asarray(x, float); z = np.asarray(z, float)
        x, z = np.broadcast_arrays(x, z); L, lt, lp = self._lut                # start from the nearest point of a coarse front grid
        i = np.argmin((x.ravel()[:, None] - L[None, :, 0]) ** 2 + (z.ravel()[:, None] - L[None, :, 2]) ** 2, 1); th, ph = lt[i].reshape(x.shape), lp[i].reshape(x.shape); e = 1e-3
        for _ in range(9):
            p = self._hs(th, ph, self.P); a = (self._hs(th + e, ph, self.P) - p) / e; b = (self._hs(th, ph + e, self.P) - p) / e
            rx, rz = x - p[..., 0], z - p[..., 2]
            det = a[..., 0] * b[..., 2] - b[..., 0] * a[..., 2]; det = np.where(np.abs(det) < 1e-5, 1e-5, det)
            det = np.where(np.abs(det) < .02, np.sign(det) * .02, det)
            th = np.clip(th + .9 * (rx * b[..., 2] - b[..., 0] * rz) / det, -1.5, 1.5)
            ph = np.clip(ph + .9 * (a[..., 0] * rz - rx * a[..., 2]) / det, -1.45, 1.45)
        p = self._hs(th, ph, self.P); a = self._hs(th + e, ph, self.P) - p; b = self._hs(th, ph + e, self.P) - p
        n = np.cross(a, b); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-12
        off = np.asarray(off, float)
        return p + n * (off[..., None] if off.ndim else off)

    # ---- mouth outline: t in [-1, 1] -> centre line, upper and lower edge
    def _mouth(self, t):
        P = self.P; w = P["mouth_w"]; o = max(P["mouth_open"], 0.)
        cz = -.205 + .28 * o + P["mouth_z"] + .125 * P["mouth_smile"] * w / .2 * (t * t - .45) + P["mouth_skew"] * .05 * t + P["mouth_wave"] * .02 * np.sin(t * 7.5)
        n = 2.0 + 1.2 * (1 - P["mouth_round"]); h = o * np.clip(1 - np.abs(t) ** n, 0, 1) ** (.5 + .22 * (1 - P["mouth_round"]))
        corner = -.205 + .28 * o + P["mouth_z"] + .125 * P["mouth_smile"] * w / .2 * .55
        if w > .07: cz = cz + min(0, -.140 - corner)            # corners stay below the eyes
        return P["mouth_x"] + w * t, cz + h * P["mouth_top"], cz - h * (1 - P["mouth_top"])

    def pose(self, P):
        P = self.P = {**NEUTRAL, **P}; S = self.S
        R = lambda x, y, z: Euler((math.radians(x), math.radians(y), math.radians(z)))
        self.root.location = (P["root_x"], P["root_y"], P["root_z"]); self.root.rotation_euler = R(0, 0, P["body_turn"])
        q = P["body_squash"]
        self.body.matrix_local = Matrix.Translation(HIP + [0, 0, P["body_z"]]) @ R(P["body_lean"], P["body_side"], 0).to_matrix().to_4x4() @ Matrix.Diagonal((1 - .5 * q, 1 - .5 * q, 1 + q, 1)) @ Matrix.Translation(-HIP)
        Hm = Matrix.Translation(HEAD_C + [P["head_x"], P["head_y"], P["head_z"]]) @ Matrix.Translation((0, 0, -.30)) @ R(P["head_nod"], P["head_tilt"], P["head_turn"]).to_matrix().to_4x4() @ Matrix.Translation((0, 0, .30))
        self.head.matrix_local = Hm; self.Hm = np.array(Hm)
        a, b = np.meshgrid(np.linspace(-1.45, 1.45, 90), np.linspace(-1.2, 1.3, 80)); a, b = a.ravel(), b.ravel(); self._lut = (self._hs(a, b, P), a, b)
        self._head(P, S); self._eyes(P, S); self._body(P, S); self._limbs(P, S)
        hot = np.array([P["glow_r"], P["glow_g"], P["glow_b"]]); edge = hot * hot * np.array([1, .6, .6])
        for m, k in ((self.m_belly, self.kglow * .85), (self.m_bulb, 2.2)):
            nd = m.node_tree.nodes; nd["glow"].outputs[0].default_value = P["glow"] * k; nd["glow_hot"].outputs[0].default_value = c4(hot)
            if "glow_edge" in nd: nd["glow_edge"].outputs[0].default_value = c4(edge)
        self.lamp.data.energy = self.cast * P["glow"] * (self.kind == "firefly"); self.lamp.data.color = tuple(hot); self.lamp.hide_render = self.lamp.data.energy < .01
        self.m_eye.node_tree.nodes["spark"].outputs[0].default_value = P["spark"]
        self.m_teeth.node_tree.nodes["lines"].outputs[0].default_value = P["tooth_lines"]
        bpy.data.materials["M_skin_hand"].node_tree.nodes["pale"].outputs[0].default_value = P["pale"] * .6

    def _tint(self, c):                                   # fear drains the colour
        p = self.P["pale"]; return c * (1 - .6 * p) + np.array([.45, .62, .62]) * .6 * p

    def _head(self, P, S):
        V = self._hs(self.TH, self.PH, P); X, Y, Z = V[..., 0], V[..., 1], V[..., 2]
        t = np.clip((X - P["mouth_x"]) / P["mouth_w"], -1.2, 1.2)
        _, up, lo = self._mouth(np.clip(t, -1, 1))
        hole = np.minimum(up - Z, Z - lo); hole = np.minimum(hole, (1 - np.abs(t)) * P["mouth_w"])
        hole = np.where((Y < 0) & (P["mouth_open"] > .006), hole, -1.)
        # colour: light face, deep crown and back, freckles, blush
        fz = np.exp(-((X / .42) ** 2 + ((Z + .06) / .36) ** 2) ** 1.6) * smooth(.05, .3, -Y)
        crown = np.clip(smooth(.12, .46, Z) + smooth(-.05, .30, Y), 0, 1)
        c = S["skin"] * (1 - fz[..., None]) + S["face"] * fz[..., None]
        c = c * (1 - crown[..., None]) + S["skin2"] * crown[..., None]
        for fx, fzz, r in ((-.10, .40, .020), (.02, .435, .026), (.13, .395, .018), (-.20, .36, .013), (.22, .345, .014)):
            d = np.hypot(X - fx, (Z - fzz) * 1.1); k = smooth(r, r * .6, d) * (Y < 0) * .75; c = c * (1 - k[..., None]) + S["trim"] * k[..., None]
        for fx, fzz, r in ((0, .33, .040), (-.14, .26, .031), (.14, .26, .031), (0, .18, .031), (-.25, .15, .025), (.25, .15, .025), (0, .06, .024)):   # back of the head
            d = np.hypot(X - fx, Z - fzz); k = smooth(r, r * .35, d) * (Y > 0) * .75; c = c * (1 - k[..., None]) + S["trim"] * k[..., None]
        c = self._tint(c)
        bl = sum(np.exp(-(((X - s * .375) / .085) ** 2 + ((Z + .115) / .055) ** 2)) for s in (-1, 1)) * (Y < 0) * P["blush"]
        c = c * (1 - np.clip(bl, 0, .8)[..., None]) + S["blush"] * np.clip(bl, 0, .8)[..., None]
        self.g_head.set(V, c_col=c, hole=hole)
        # lips: one dark line around the opening
        a = np.linspace(0, 2 * np.pi, 120, endpoint=False); tt = np.cos(a); x, up, lo = self._mouth(tt)
        z = np.where(np.sin(a) >= 0, up, lo)
        thick = (.0125 + .002 * (P["mouth_open"] > .01)) * (.55 + .45 * np.abs(np.sin(a)) ** .5)
        L = self._front(x, z, .002); self.g_lip.set(tube(L, thick, 10, up=(0, -1, 0), closed=True))
        # inside of the mouth
        a = np.linspace(0, 2 * np.pi, 96, endpoint=False); x, up, lo = self._mouth(np.cos(a)); z = np.where(np.sin(a) >= 0, up, lo)
        if P["mouth_open"] > .006:
            rim = self._front(x, z, -.004); mid = rim.mean(0); rings = []
            for k in np.linspace(0, 1, 14):
                sc = (1 - .42 * k) * math.sqrt(max(0, 1 - k ** 3))
                r = mid + (rim - mid) * sc; r[:, 1] = rim[:, 1] * (1 - k) + mid[1] * k + .20 * k + .004; r[:, 2] += .07 * k; rings.append(r)
            self.g_cav.set(np.stack(rings, 1))
        else: self.g_cav.set(np.zeros((96, 14, 3)) + [0, .1, 0])
        te = []
        for which in ("up", "low"):
            H = P["teeth_" + which] * .085
            if H < .004 or P["mouth_open"] < .012: te.append(np.zeros((48, 14, 3)) + [0, .1, 0]); continue
            tt = np.linspace(-.97, .97, 48); x, up, lo = self._mouth(tt)
            H = np.minimum(H, .022 + (up - lo) * .55)
            zc = up + .012 - H / 2 if which == "up" else lo - .012 + H / 2
            C = self._front(x, zc, -.034); C[:, 0] = x; C[:, 2] = zc; b = np.linspace(0, 2 * np.pi, 14, endpoint=False)
            cb, sb = np.cos(b), np.sin(b); sq = lambda v: np.sign(v) * np.abs(v) ** .6
            G = C[:, None] + np.stack([0 * cb[None] + 0 * H[:, None], .016 * sq(cb)[None] + 0 * H[:, None], (H / 2)[:, None] * sq(sb)[None]], -1)
            te.append(G)
        self.g_teeth.set(*te)
        x0, up, lo = self._mouth(np.array([0.])); o = P["mouth_open"]
        if o > .03:
            c = self._front(x0, lo + .02 + o * .10 * P["tongue"], -.10 + .10 * P["tongue_out"])[0]
            T = ball((0, 0, 0), (P["mouth_w"] * .62, .085 + .05 * P["tongue_out"], .022 + o * .20 * P["tongue"]), 28, 19)
            T[..., 2] -= .012 * np.exp(-(T[..., 0] / .02) ** 2) * (T[..., 2] > 0)
            if P["tongue_out"] > 0: T[..., 2] -= P["tongue_out"] * 1.6 * np.clip(-T[..., 1], 0, 1) ** 1.3 * .6
            self.g_tongue.set(T + c)
        else: self.g_tongue.set(np.zeros((28, 19, 3)) + [0, .1, 0])
        # brows
        br = []
        for s in (1, -1):
            t = endpts(40); skew = P["brow_skew"] * s
            x = .095 - P["brow_in"] * .05 + t * .265
            z = .340 + (P["brow_h"] + skew) * .056 + (P["brow_ang"] - .22) * .13 * (t - .45) + P["brow_curve"] * .075 * (4 * t * (1 - t) - .6)
            r = .025 * (1 - .55 * t) + .004
            br.append(tube(self._front(s * x, z, .012), r, 14, flat=.62, up=(0, -1, 0)))
        self.g_brow.set(*br)
        # antennae
        an, bu = [], []
        for s in (1, -1):
            u = P["ant_up"] + s * P["ant_skew"]; o = P["ant_out"]; cu = P["ant_curl"]
            b = self._hs(np.array(s * 2.55), np.array(1.13), P); b = b * [1, .6, .985]
            tip = b + [s * (.08 + .34 * o), -.05 - .16 * cu, .10 + .30 * u]
            p1 = b + [s * .02, .02, .17 + .08 * max(u, 0)]; p2 = tip + [-s * .10 * cu, .05, .12 * (.4 + cu) + .10 * max(0, -u)]
            path = bez(b, p1, p2, tip, 40); an.append(tube(path, np.linspace(.021, .011, 40), 12)); bu.append(ball(tip, (.050, .050, .056)))
        self.g_ant.set(*an); self.g_bulb.set(*bu)
        if self.kind != "firefly":
            self.g_wing.ob.hide_render = self.g_ant.ob.hide_render = self.g_bulb.ob.hide_render = True; self._extras(P, S)
        # drops: two tears, one sweat bead
        dr = []
        for s, on, x, z in ((1, P["tear"], .265, -.075 - .20 * P["tear_slide"]), (-1, P["tear"], .265, -.075 - .20 * ((P["tear_slide"] + .45) % 1)), (1, P["sweat"], .40, .16 - .05 * P["sweat"])):
            if on < .02: dr.append(np.zeros((20, 15, 3)) + [0, .1, 0]); continue
            c = self._front(np.array([s * x]), np.array([z]), .012)[0]; D = ball((0, 0, 0), (.026, .020, .034), 20, 15) * on
            D[..., 0] *= np.where(D[..., 2] > 0, 1 - np.clip(D[..., 2] / (.034 * on), 0, 1) ** 1.2 * .8, 1); D[..., 2] *= np.where(D[..., 2] > 0, 1.6, 1); dr.append(D + c)
        self.g_drop.set(*dr)

    def _extras(self, P, S):
        a = np.linspace(0, 2 * np.pi, 72, endpoint=False)
        if self.kind == "clay":
            ring = np.stack([np.cos(a) * .27, np.sin(a) * .25 + .02, 0 * a + .50], -1); R0 = tube(ring, .050, 16, flat=.8, closed=True)
            A, V = np.meshgrid(a, np.linspace(0, 1, 20), indexing="ij"); rr = .25 * (1 - V)
            Pit = np.stack([np.cos(A) * rr, np.sin(A) * rr * .93 + .02, .50 - .03 * (V > .05)], -1); leaves = []
            for an, L, tl in ((.2, .30, .75), (1.4, .24, .5), (2.6, .30, .7), (3.9, .22, .45), (5.3, .25, .55)):
                u = np.linspace(0, 1, 20)[:, None]; v = np.linspace(-1, 1, 11)[None, :]; w = .075 * np.sin(np.pi * u ** .8) * v
                d = np.array([math.cos(an), math.sin(an) * .7, 0]); sd = np.array([-math.sin(an), math.cos(an), 0]); h = L * np.sin(u * 1.5) * .9
                leaves.append(d * (u * L * tl)[..., None] + sd * w[..., None] + np.array([0, 0, 1]) * (h + np.abs(v) * .025 * u)[..., None] + [0, .02, .47])
            n = [R0.reshape(-1, 3), Pit.reshape(-1, 3)]; c = [np.broadcast_to(S["skin"], n[0].shape), np.broadcast_to(np.array([.03, .012, .008]), n[1].shape)] + [np.broadcast_to(srgb("#3F8F4A"), (220, 3))] * 5
            self.g_x.set(R0, Pit, *leaves, c_col=np.concatenate(c)); return
        ears, cols = [], []
        for inner in (0, 1):
            for s in (1, -1):
                b = np.array([s * .31, .06, .30]); tip = b + [s * (.10 + .10 * (1 - P["ant_up"])), .02, .46 * (.6 + .4 * P["ant_up"])]; u = np.linspace(0, 1, 22)
                aa = np.linspace(0, 2 * np.pi, 30, endpoint=False); k = .72 if inner else 1.
                w = .150 * k * (1 - u ** 1.7) ** .8 + .004; c = b + (tip - b) * (u[:, None] * (.92 if inner else 1.))
                E = c[None] + np.stack([np.cos(aa)[:, None] * w, np.sin(aa)[:, None] * w * .38 - (.034 if inner else 0), 0 * np.cos(aa)[:, None] * w], -1); ears.append(E)
                base = np.broadcast_to(S["face"] * .7 if inner else S["skin"], (30, 22, 3)).copy()
                if not inner: base = base * (1 - smooth(.55, .9, u))[None, :, None] + S["skin2"] * smooth(.55, .9, u)[None, :, None]
                cols.append(base.reshape(-1, 3))
        mz = ball(self._front(np.array([0.]), np.array([-.075]), -.02)[0], (.120, .13, .075), 48, 30); nose = ball(mz.reshape(-1, 3)[np.argmin(mz[..., 1].ravel())] + [0, .012, .042], (.055, .040, .036), 28, 19)
        cols += [np.broadcast_to(S["face"], (48 * 30, 3)), np.broadcast_to(S["line"], (28 * 19, 3))]
        self.g_x.set(*ears, mz, nose, c_col=np.concatenate(cols))
        u = endpts(40); pa = bez((0, .30, .45), (.25, .75, .25), (.75, .65, .45), (.72, .45, .95), 40)
        c = S["skin"][None] * (1 - smooth(.7, .8, u))[:, None] + S["skin2"][None] * smooth(.7, .8, u)[:, None]
        self.g_tail.set(tube(pa, .05 + .10 * np.sin(np.pi * u ** 1.3), 24), c_col=np.repeat(c, 24, 0))

    def _eyes(self, P, S):
        for s, sg in (("l", 1), ("r", -1)):
            sc = P["eye_size"]; Rr = np.array([.176, .150, .196]) * sc
            c = self._front(np.array([sg * .205]), np.array([.066]), 0.)[0] + [0, .085, 0]
            # eyeball, pole towards the viewer
            az = np.linspace(0, 2 * np.pi, 96, endpoint=False); rr = np.linspace(0, rad(125), 64); A, E = np.meshgrid(az, rr, indexing="ij")
            D = np.stack([np.sin(E) * np.cos(A), -np.cos(E), np.sin(E) * np.sin(A)], -1)
            gx, gz = rad(P["look_x"] * 32 - sg * (P["cross"] * 26 + 4)), rad(P["look_z"] * 26)
            gaze = np.array([math.sin(gx) * math.cos(gz), -math.cos(gx) * math.cos(gz), math.sin(gz)])
            ang = np.arccos(np.clip(D @ gaze, -1, 1))
            def spot(dx, dz, r):
                h = gaze * .75 + np.array([dx, -.62, dz]); h /= np.linalg.norm(h); return np.arccos(np.clip(D @ h, -1, 1))
            h1, h2 = spot(-.26, .34, 0), spot(.24, -.24, 0)
            closed = max(P["blink"], P["wink_" + s])
            up0 = P["lid_up"] * (1 - closed) - 14 * closed; lo0 = P["lid_low"] * (1 - closed) - 16 * closed
            lo0 = min(lo0, up0 - 2)
            el = np.degrees(np.arcsin(np.clip(D[..., 2], -1, 1)))
            shade = smooth(up0 - 24, up0 + 2, el)
            self.g_eye[s].set(c + D * Rr, ang=ang, ir=P["iris"] / sc ** .5, pr=P["pupil"], h1=h1, h2=h2, shade=shade)
            a = np.linspace(rad(-104), rad(104), 56)
            keep = 1 - closed * .6
            eu = up0 - sg * P["lid_tilt"] * np.sin(a) * keep + P["lid_arch"] * (np.cos(a) - .55) * keep - closed * 6 * np.cos(a)
            elw = lo0 + P["low_arch"] * (np.cos(a) - .45) * keep - closed * 6 * np.cos(a)
            elw = np.minimum(elw, eu - .5)
            skin = self._tint(S["skin"]); lidc = self._tint(S["skin"] * .72)
            def shell(edge, pole, k):
                v = np.linspace(0, 1, 24)[None, :]; e = rad(edge[:, None] * (1 - v) + pole * v); aa = a[:, None]
                return c + np.stack([np.sin(aa) * np.cos(e), -np.cos(aa) * np.cos(e), np.sin(e)], -1) * (Rr * k)
            U = shell(eu, 96, 1.055); self.g_lidu[s].set(U, c_col=np.broadcast_to(lidc, (56 * 24, 3)))
            Lw = shell(elw, -96, 1.045); self.g_lidl[s].set(Lw, c_col=np.broadcast_to(self._tint(S['face'] * .93), (56 * 24, 3)))
            edge = c + np.stack([np.sin(a) * np.cos(rad(eu)), -np.cos(a) * np.cos(rad(eu)), np.sin(rad(eu))], -1) * Rr * 1.058
            ed2 = c + np.stack([np.sin(a) * np.cos(rad(elw)), -np.cos(a) * np.cos(rad(elw)), np.sin(rad(elw))], -1) * Rr * 1.046
            self.g_lash[s].set(tube(edge, .0135 * (.35 + .65 * np.cos(a * .8)), 10), tube(ed2, .0002 + .0062 * float(smooth(-54, -38, lo0)) * (.3 + .7 * np.cos(a * .8)), 10))

    def _bodyr(self, z):
        """Half-width of the body at height z."""
        zz = np.array([.22, .27, .36, .50, .64, .78, .90, 1.02, 1.12]); rr = np.array([.0, .17, .285, .355, .360, .315, .255, .205, .17])
        return np.interp(z, zz, rr)

    def _body(self, P, S):
        zs = .22 + .90 * (np.linspace(0, 1, 80) ** 1.15); a = np.linspace(0, 2 * np.pi, 96, endpoint=False)
        k = np.ones(9) / 9; r = self._bodyr(zs); r = np.convolve(np.r_[[0] * 4, r, [r[-1]] * 4], k, "valid"); r[0] = 0
        A, Zz = np.meshgrid(a, zs, indexing="ij"); rr = np.broadcast_to(r, A.shape)
        segs = np.array([.22, .40, .54, .68, .81]); i = np.clip(np.searchsorted(segs, Zz, "right") - 1, 0, 3)
        u = np.clip((Zz - segs[i]) / (segs[np.minimum(i + 1, 4)] - segs[i]), 0, 1); seg = np.clip(4 * u * (1 - u), 0, 1) ** .55
        mask = smooth(.83, .80, Zz)
        bulge = 1 + .035 * seg * mask
        V = np.stack([np.sin(A) * rr * bulge, -np.cos(A) * rr * .92 * bulge, Zz], -1)
        self.g_body.set(V, seg=seg, mask=mask)
        # wing cases worn like an open coat
        co, tr = [], []; fl = P["coat"]
        for s in (1, -1):
            zc = np.linspace(0, 1, 50); az = np.linspace(0, 1, 60); AZ, ZC = np.meshgrid(az, zc, indexing="ij")
            front = 40 + 30 * fl + 16 * (1 - ZC) ** 1.6 - 8 * ZC ** 6
            back = 177 - 26 * fl * (1 - ZC)
            ang = rad(front + (back - front) * AZ)
            hem = .17 + .10 * np.abs(2 * AZ - 1) ** 2.5
            z = hem + (.995 - hem) * ZC
            r = np.interp(z, [.16, .30, .50, .70, .88, 1.0, 1.08], [.36, .405, .43, .405, .335, .265, .25]) + fl * .34 * (1 - ZC) ** 1.5
            G = np.stack([s * np.sin(ang) * r, -np.cos(ang) * r * .95 + .02, z], -1); co.append(G)
            b = np.concatenate([G[:, -1][::-1], G[0][::-1], G[:, 0]]); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(b, axis=0), axis=1))]
            q = np.linspace(0, d[-1], 150); path = np.stack([np.interp(q, d, b[:, j]) for j in range(3)], -1)
            tr.append(tube(path, .0135, 8))
        self.g_coat.set(*co); self.g_trim.set(*tr)
        # hind wings
        wi = []; w = P["wings"]
        for s in (1, -1):
            for j, (L, W, el) in enumerate(((.80, .20, 38), (.62, .16, 8))):
                if w < .02: wi.append(np.zeros((24, 14, 3)) + [0, .2, .7]); continue
                u = np.linspace(0, 1, 24)[:, None]; v = np.linspace(-1, 1, 14)[None, :]
                hw = W * np.sin(np.pi * np.clip(u, 0, 1) ** .75) ** .7; e = rad(el * w - 60 * (1 - w) + 22 * P["wing_beat"] * (1 if j == 0 else -.6)); yb = .30 + .22 * u
                x = u * L * w; zz = v * hw * w
                wi.append(np.stack([s * (.10 + x * math.cos(e) - zz * math.sin(e)), yb + 0 * v + .02 * v, .86 + x * math.sin(e) + zz * math.cos(e)], -1))
        self.g_wing.set(*wi)
        # gamcha
        a = np.linspace(0, 2 * np.pi, 96, endpoint=False)
        path = np.stack([np.sin(a) * (.262 + .008 * np.sin(5 * a)), -np.cos(a) * .250 - .015, 1.055 + .020 * np.cos(a * 2) - .030 * np.cos(a) + .008 * np.sin(4 * a + 1)], -1)
        self.g_scarf.set(tube(path, .070 + .008 * np.sin(3 * a + .5), 20, flat=1.05, closed=True))
        en = []
        for k, (x0, L, w, dx, lift) in enumerate(((.12, .44, .085, .07, .050), (.07, .33, .080, -.045, .024))):
            u = np.linspace(0, 1, 30)[:, None]; v = np.linspace(-1, 1, 16)[None, :]
            sw = P["scarf"] * (.35 + .65 * k)
            z = 1.035 - L * u; x = x0 + dx * u + sw * .20 * u ** 1.6 + v * w * (.48 + .52 * smooth(0, .55, u))
            rb = self._bodyr(z) + .05; y = -np.sqrt(np.clip(rb ** 2 - np.clip(np.abs(x), 0, rb * .85) ** 2, 0, None)) - lift - .035 * np.sin(np.pi * u) * (1 - k * .3) - .012 * np.sin(v * 5 + u * 3) * u - abs(sw) * .10 * u ** 2
            en.append(np.stack([x + 0 * u, y, z + .010 * v * u + abs(sw) * .08 * u ** 2], -1))
        self.g_ends.set(*en)

    def _limbs(self, P, S):
        arms, cuffs = [], []; Hm = self.Hm
        skin = self._tint(S["skin"])
        for s, sg in (("l", 1), ("r", -1)):
            g = lambda k: P[s + "h_" + k]
            sh = np.array([sg * .295, -.045, .935])
            hp = np.array([sg * g("x"), g("y"), g("z")]); f = np.array([sg * g("fx"), g("fy"), g("fz")]); p = np.array([sg * g("px"), g("py"), g("pz")])
            hh = g("head")
            if hh > 0:                                    # follow the head (hand on cheek, chin, mouth ...)
                loc = hp - HEAD_C; hp2 = (Hm @ np.r_[loc, 1])[:3]; Q = Hm[:3, :3]
                hp = hp * (1 - hh) + hp2 * hh; f = f * (1 - hh) + Q @ f * hh; p = p * (1 - hh) + Q @ p * hh
            f = f / (np.linalg.norm(f) + 1e-9); p = p - f * p.dot(f); p = p / (np.linalg.norm(p) + 1e-9)
            wrist = hp - f * .085
            d = wrist - sh; L = np.linalg.norm(d); l1 = l2 = max(.30, L / 2 * 1.02)
            pole = np.array([sg * (.75 + .5 * g("elbow")), .55, -.75 + 1.2 * g("elbow")]); dn = d / (L + 1e-9); pole = pole - dn * pole.dot(dn); pole /= np.linalg.norm(pole)
            h = math.sqrt(max(0, l1 * l1 - L * L / 4)); el = sh + d / 2 + pole * h
            t = endpts(40)[:, None]; e2 = el + (el - (sh + wrist) / 2) * .25
            path = (1 - t) ** 3 * sh + 3 * (1 - t) ** 2 * t * (sh * .30 + e2 * .70) + 3 * (1 - t) * t * t * (wrist * .30 + e2 * .70) + t ** 3 * wrist
            arms.append(tube(path, np.linspace(.066, .046, 40), 18))
            T = path[-1] - path[-8]; T /= np.linalg.norm(T); c = path[-7]; n1 = np.cross(T, [.3, .5, .8]); n1 /= np.linalg.norm(n1); n2 = np.cross(T, n1)
            a = np.linspace(0, 2 * np.pi, 24, endpoint=False)[:, None]; cuffs.append(tube(c + (np.cos(a) * n1 + np.sin(a) * n2) * .053, .013, 10, up=T, closed=True))
            # hand in its own frame: x to the thumb, y along the fingers, z out of the palm
            y, z = f, p; x = np.cross(y, z)
            if s == "l": x = -x
            M = np.stack([x, y, z], 1); HS = 1.22; bits = [ball((0, -.004, 0), (.066, .076, .040))]
            sp = g("spread")
            def finger(base, dirn, side, ln, r, curl, curls=(62, 80, 55), n=18):
                pts = [np.array(base, float)]; ang = 0.; dirn = np.array(dirn, float); dirn /= np.linalg.norm(dirn); seg = np.array(ln)
                for q, sgm in enumerate(seg):
                    ang += rad(curls[q]) * curl; pts.append(pts[-1] + (dirn * math.cos(ang) + np.array([0, 0, 1.]) * math.sin(ang)) * sgm)
                pts = np.array(pts); dd = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]; q = endpts(n) * dd[-1]
                pa = np.stack([np.interp(q, dd, pts[:, j]) for j in range(3)], -1); pa[1:-1] = (pa[:-2] + 2 * pa[1:-1] + pa[2:]) / 4
                return tube(pa, np.linspace(r * 1.05, r * .92, n), 12, up=(1, 0, 0.01))
            for bx, k, ln in ((.043, "index", (.060, .050, .040)), (.002, "mid", (.064, .054, .042)), (-.040, "pinky", (.054, .044, .036))):
                bits.append(finger((bx, .042, 0), (bx * 9 * sp, 1, 0), 0, ln, .0255, g(k)))
            bits.append(finger((.040, -.030, .004), (.95, .55 - .2 * sp, .18), 1, (.052, .045, .034), .0265, g("thumb"), (30, 48, 40)))
            bits.append(finger((0, -.075, 0), (0, 1, 0), 0, (.03, .03, .03), .044, 0.))
            self.g_hand[s].set(*[(b * HS) @ M.T + hp for b in bits], c_col=np.broadcast_to(skin, (self.g_hand[s].n, 3)))
        self.g_arm.set(*arms, c_col=np.broadcast_to(skin, (self.g_arm.n, 3))); self.g_cuff.set(*cuffs)
        legs, shoes, trims = [], [], []; Bm = np.array(self.body.matrix_local)
        for s, sg in (("l", 1), ("r", -1)):
            ft = np.array([sg * .165 + P[s + "f_x"] * sg, -.02 + P[s + "f_y"], P[s + "f_z"]]); hip = (Bm @ np.array([sg * .13, 0, .36, 1]))[:3]
            an = ft + [0, .03, .10]; mid = (hip + an) / 2 + [0, -.03 - .25 * max(0, .26 - np.linalg.norm(hip - an)), 0]
            legs.append(tube(bez(hip, mid, mid, an, 24), .062, 16))
            Q = ball((0, 0, 0), (.098, .180, .076), 40, 25); x, y, z = Q[..., 0], Q[..., 1], Q[..., 2]
            x = x * (1 - .45 * smooth(-.04, -.165, y)); toe = np.clip(-y - .07, 0, 1); z = np.where(z < -.045, -.045, z) + 7.5 * toe ** 2; y = y - .25 * toe - .035
            r = rad(sg * P["feet_turn"]); c, sn = math.cos(r), math.sin(r)
            shoes.append(np.stack([x * c - y * sn, x * sn + y * c, z + .045], -1) + ft)
            a = np.linspace(0, 2 * np.pi, 40, endpoint=False); e = np.stack([np.cos(a) * .072, np.sin(a) * .082 + .018, .078 + .012 * np.sin(a)], -1)
            trims.append(tube(np.stack([e[:, 0] * c - e[:, 1] * sn, e[:, 0] * sn + e[:, 1] * c, e[:, 2] + .012], -1) + ft, .014, 8, closed=True))
        self.g_leg.set(*legs, c_col=np.broadcast_to(skin * .8, (self.g_leg.n, 3))); self.g_shoe.set(*shoes); self.g_strim.set(*trims)
