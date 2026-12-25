"""Demo set: an old study at night. Arched window with rain, city lights and moon, books, desk, globe, hanging lamp, polished stone floor."""
import bpy, bmesh, math, random
import numpy as np
from mascot import NT, Grid, tube, ball, plain, srgb, c4
import studio as st

def box(name, size, loc, mat, bevel=.01, rot=(0,0,0), coll=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size)*.45), segments=2, affect="EDGES", profile=.6)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    if bevel: me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.location = loc; o.rotation_euler = [math.radians(a) for a in rot]
    me.materials.append(mat)
    if bevel: w = o.modifiers.new("wn", "WEIGHTED_NORMAL"); w.keep_sharp = True
    return o

def lathe(name, prof, loc, mat, n=40, solid=0.):
    prof = np.array(prof, float); a = np.linspace(0, 2*np.pi, n, endpoint=False)
    G = Grid(name, [(n, len(prof), True, False)], mat, solid=solid)
    G.set(np.stack([np.cos(a)[:, None]*prof[None, :, 0], np.sin(a)[:, None]*prof[None, :, 0], np.broadcast_to(prof[None, :, 1], (n, len(prof)))], -1)); G.ob.location = loc; return G.ob

def rod(name, pts, r, mat, n=12):
    p = np.array(pts, float); G = Grid(name, [(len(p), n, False, True)], mat); G.set(tube(p, r, n)); return G.ob

def wood(name, a, b, scale=(1.2, 14, 14), rough=.42):
    g = NT(name); tc = g.n("TexCoord").outputs["Object"]; mp = g.n("Mapping", {"Vector": tc, "Scale": scale}).outputs[0]
    n1 = g.n("TexNoise", {"Vector": mp, "Scale": 2.2, "Detail": 6.0, "Distortion": 1.2}).outputs[0]
    c = g.mix(g.step(n1, .30, .70), a, b)
    bp = g.n("Bump", {"Height": n1, "Strength": .22, "Distance": .01}).outputs[0]
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": g.math("MULTIPLY_ADD", n1, .25, rough-.1), "Coat Weight": .25, "Coat Roughness": .3, "Normal": bp}).outputs[0])

def wall_mat():
    g = NT("wall"); tc = g.n("TexCoord").outputs["Object"]
    n1 = g.n("TexNoise", {"Vector": tc, "Scale": 1.1, "Detail": 7.0}).outputs[0]; n2 = g.n("TexNoise", {"Vector": tc, "Scale": 16.0, "Detail": 4.0}).outputs[0]
    c = g.mix(g.step(n1, .35, .68), tuple(srgb("#2F6660")), tuple(srgb("#1F4A4C")))
    c = g.mix(g.math("MULTIPLY", g.step(n1, .62, .74), .55), c, tuple(srgb("#A98B63")))            # peeled lime plaster
    h = g.math("ADD", g.math("MULTIPLY", n2, .35), g.math("MULTIPLY", g.step(n1, .62, .66), -.8))
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .82, "Normal": g.n("Bump", {"Height": h, "Strength": .5, "Distance": .02}).outputs[0]}).outputs[0])

def floor_mat():
    g = NT("floor"); tc = g.n("TexCoord").outputs["Object"]
    ck = g.n("TexChecker", {"Vector": g.n("Mapping", {"Vector": tc, "Rotation": (0, 0, math.radians(45)), "Location": (.31, .17, .003)}).outputs[0], "Scale": 1.55}).outputs["Fac"]
    n1 = g.n("TexNoise", {"Vector": tc, "Scale": 3.0, "Detail": 8.0, "Distortion": 1.6}).outputs[0]
    a = g.mix(g.step(n1, .35, .7), tuple(srgb("#22303A")), tuple(srgb("#141D26"))); b = g.mix(g.step(n1, .35, .75), tuple(srgb("#B9A88A")), tuple(srgb("#8A7758")))
    br = g.n("TexBrick", {"Vector": g.n("Mapping", {"Vector": tc, "Rotation": (0, 0, math.radians(45)), "Location": (.31, .17, 0)}).outputs[0], "Scale": 1.55, "Mortar Size": .008, "Brick Width": 1.0, "Row Height": 1.0}, offset=0.).outputs["Fac"]
    c = g.mix(br, g.mix(ck, a, b), (.02, .02, .02))
    ro = g.math("ADD", g.step(n1, .40, .72), 0.); ro = g.math("MULTIPLY_ADD", ro, .24, .10)
    return g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": ro, "Coat Weight": .3, "Coat Roughness": .08, "Normal": g.n("Bump", {"Height": g.math("SUBTRACT", g.math("MULTIPLY", n1, .15), br), "Strength": .25, "Distance": .01}).outputs[0]}).outputs[0])

def glow_mat(name, col, strength):
    g = NT(name); return g.out(g.n("Emission", {"Color": c4(col), "Strength": g.value("k", strength)}).outputs[0])

def cone_mat(name, col, strength):
    """Fake light in the air: brightest at the lamp, gone at the floor, soft at the edge."""
    g = NT(name); uv = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["UV"]}); v = uv.outputs[1]
    f = g.n("LayerWeight", {"Blend": .5}).outputs["Facing"]; edge = g.step(f, 1.0, .25)
    nz = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 1.4, "Detail": 3.0}).outputs[0]
    k = g.math("MULTIPLY", g.math("MULTIPLY", edge, g.math("POWER", g.math("SUBTRACT", 1.0, v), 1.6)), g.math("MULTIPLY", g.value("k", strength), g.math("MULTIPLY_ADD", nz, .8, .5)))
    e = g.n("Emission", {"Color": c4(col), "Strength": k}).outputs[0]; return g.out(g.n("AddShader", {0: e, 1: g.n("BsdfTransparent").outputs[0]}).outputs[0])

class Study:
    def __init__(self):
        rnd = random.Random(7); self.emit = []
        W, D, Hh = 3.6, 2.6, 5.2                                     # half width, back wall y, height
        teak = wood("teak", (.055, .022, .010), (.16, .068, .030)); teak2 = wood("teak_dark", (.030, .012, .007), (.085, .036, .018))
        brass = plain("brass", srgb("#C2913F"), .25, metal=1.); iron = plain("iron", (.02, .02, .022), .45, metal=.6)
        wm = wall_mat(); lime = plain("lime", srgb("#C9B48C"), .8)
        box("floor", (14, 14, .1), (0, -2, -.05), floor_mat(), 0)
        box("ceiling", (9, 9, .1), (0, -1, Hh), plain("ceil", srgb("#1D2C30"), .9), 0)
        for i in range(5): box(f"beam{i}", (.16, 9, .22), (-3+i*1.5, -1, Hh-.14), teak2, .015)
        for s in (-1, 1): box(f"side{s}", (.1, 9, Hh), (s*W, -1.4, Hh/2), wm, 0)
        # back wall with an arched window
        cx, hw, sill, spring = .75, .85, 1.15, 2.75
        cu = bpy.data.curves.new("backwall", "CURVE"); cu.dimensions = "2D"; cu.fill_mode = "BOTH"; cu.extrude = .14
        def poly(pts):
            s = cu.splines.new("POLY"); s.points.add(len(pts)-1)
            for q, (x, z) in zip(s.points, pts): q.co = (x, z, 0, 1)
            s.use_cyclic_u = True
        arch = [(cx-hw, sill), (cx+hw, sill)]; th = np.linspace(0, 1, 15)
        right = [(cx+hw*math.cos(a*math.pi/2)**.9 if a < 1 else cx, spring+hw*1.15*math.sin(a*math.pi/2)**1.0) for a in th]
        right = [(cx+hw*(1-t**2.1)**.75, spring+hw*1.15*t) for t in th]; left = [(2*cx-x, z) for x, z in right[::-1][1:]]
        arch = [(cx-hw, sill), (cx+hw, sill)]+right+left
        poly([(-W, 0), (W, 0), (W, Hh), (-W, Hh)]); poly(arch)
        bw = bpy.data.objects.new("backwall", cu); bpy.context.scene.collection.objects.link(bw); bw.rotation_euler = (math.pi/2, 0, 0); bw.location = (0, D+.14, 0); cu.materials.append(wm)
        P = np.array(arch); fr = np.stack([P[:, 0], np.full(len(P), D-.02), P[:, 1]], -1); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(np.vstack([fr, fr[:1]]), axis=0), axis=1))]
        q = np.linspace(0, d[-1], 200, endpoint=False); fr2 = np.stack([np.interp(q, d, np.r_[fr[:, j], fr[0, j]]) for j in range(3)], -1)
        G = Grid("arch_frame", [(200, 12, True, True)], teak); G.set(tube(fr2, .070, 12, up=(0, 1, 0), closed=True))
        G = Grid("arch_moulding", [(200, 12, True, True)], lime); c = np.array([cx, D, 2.4]); G.set(tube(c+(fr2-c)*[1.12, 1, 1.085], .045, 12, up=(0, 1, 0), closed=True))
        box("sill", (2.1, .34, .09), (cx, D-.10, sill-.05), teak, .02)
        for x in (-.42, 0, .42): rod(f"bar{x}", [(cx+x, D+.08, z) for z in np.linspace(sill, spring+(.95 if x == 0 else .78), 12)], .018, iron)
        for z in (1.9, 2.75): rod(f"hbar{z}", [(x, D+.08, z) for x in np.linspace(cx-hw, cx+hw, 12)], .018, iron)
        # outside: sky, moon, skyline
        g = NT("sky"); uv = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["Generated"]}); nz = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": .35, "Detail": 5.0}).outputs[0]
        sk = g.mix(g.step(uv.outputs[1], .30, .75), (.050, .085, .17), (.008, .018, .055)); sk = g.mix(g.math("MULTIPLY", g.step(nz, .45, .75), .6), sk, (.075, .10, .17))
        self.sky = g.out(g.n("Emission", {"Color": sk, "Strength": g.value("k", 1.)}).outputs[0]); s = box("sky", (30, .1, 20), (0, 14, 6), self.sky, 0)
        moon = glow_mat("moon", (.85, .92, 1), 5.); mo = lathe("moon", [(0, 0), (.62, 0)], (3.05, 13.5, 6.9), moon, 48); mo.rotation_euler = (math.pi/2, 0, 0)
        dark = plain("skyline", (.010, .016, .035), .9); lit = glow_mat("win_lit", (1, .62, .25), 1.6); lit2 = glow_mat("win_lit2", (.55, .80, 1), .9)
        for i in range(16):
            w = rnd.uniform(.6, 1.15); hgt = rnd.uniform(.9, 3.9); x = -6+i*.85; y = 9+rnd.random()*3; box(f"bld{i}", (w, .6, hgt), (x, y, hgt/2-.6), dark, 0)
            for r in range(int(hgt/.34)):
                for k in range(int(w/.24)):
                    if rnd.random() < .30: box(f"w{i}_{r}_{k}", (.09, .02, .13), (x-w/2+.17+k*.24, y-.32, r*.34-.35), lit if rnd.random() < .75 else lit2, 0)
        far = plain("skyline_far", (.035, .055, .105), .9, emit=.35); far_lit = glow_mat("win_far", (1, .70, .38), .55)
        for i in range(22):
            w = rnd.uniform(.45, 1.0); hgt = rnd.uniform(2.6, 6.2); x = -5.5+i*.62; box(f"far{i}", (w, .3, hgt), (x, 12.6, hgt/2-.6), far, 0)
            for q in range(int(hgt*4)):
                if rnd.random() < .5: box(f"fw{i}_{q}", (.05, .02, .08), (x+rnd.uniform(-w/2+.08, w/2-.08), 12.43, rnd.uniform(0, hgt-.8)), far_lit, 0)
        # rain
        N = 260; self.rain_p = np.random.RandomState(3).rand(N, 4); g = NT("rain"); rm = g.out(g.n("AddShader", {0: g.n("Emission", {"Color": (.6, .75, 1, 1), "Strength": .16}).outputs[0], 1: g.n("BsdfTransparent").outputs[0]}).outputs[0])
        self.rain = Grid("rain", [(2, 2, False, False)]*N, rm); self.rain_at(0.)
        # bookshelf on the left
        shelf_x = -2.35
        for x in (-3.45, -1.30): box(f"case{x}", (.09, .52, 4.1), (x, D-.27, 2.05), teak, .012)
        for z in np.linspace(.12, 4.05, 6): box(f"shelf{z}", (2.2, .50, .07), (-2.375, D-.27, z), teak, .010)
        box("caseback", (2.2, .04, 4.1), (-2.375, D-.03, 2.05), teak2, 0)
        cols = ["#7A2E26", "#1F4E57", "#B7822F", "#3C5A3A", "#8C6B45", "#2B3658", "#A6502F", "#CDB98F", "#5C2338"]; mats = []
        for i, c in enumerate(cols):
            g = NT(f"book{i}"); sp = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["Generated"]}); z = sp.outputs[2]
            band = g.math("MAXIMUM", g.step(g.math("ABSOLUTE", g.math("SUBTRACT", z, .80)), .035, .025), g.step(g.math("ABSOLUTE", g.math("SUBTRACT", z, .22)), .03, .02))
            mats.append(g.out(g.n("BsdfPrincipled", {"Base Color": g.mix(band, tuple(srgb(c)), tuple(srgb("#D9A441"))), "Roughness": .55, "Metallic": g.math("MULTIPLY", band, .6)}).outputs[0]))
        self.bookmats = mats; zs = np.linspace(.12, 4.05, 6)
        for r in range(5):
            x = -3.36
            while x < -1.48:
                if rnd.random() < .07: x += rnd.uniform(.12, .30); continue
                t = rnd.uniform(.05, .115); hgt = rnd.uniform(.44, .64); dp = rnd.uniform(.28, .38); tilt = rnd.choice([0]*7+[5, -4, 8])
                box("bk", (t, dp, hgt), (x+t/2, D-.26-rnd.uniform(0, .05), zs[r]+.04+hgt/2), rnd.choice(mats), .010, (0, tilt, 0)); x += t+.006+abs(tilt)*.007
        # desk on the right with lamp, globe, books, tea
        dx, dy = 2.35, 1.35; box("desktop", (2.1, 1.15, .09), (dx, dy, 1.06), teak, .02)
        for x in (-.85, .85):
            box(f"ped{x}", (.36, .95, .98), (dx+x, dy, .50), teak, .015)
            for z in (.24, .54, .84): box(f"dr{x}{z}", (.30, .03, .24), (dx+x, dy-.485, z), teak2, .012); lathe(f"kn{x}{z}", [(0, 0), (.025, .005), (.03, .02), (0, .04)], (dx+x, dy-.50, z), brass).rotation_euler = (math.pi/2, 0, 0)
        lx, ly = dx-.55, dy+.10
        lathe("lampbase", [(0, 0), (.17, 0), (.17, .025), (.05, .05), (.028, .10), (.022, .40), (.03, .42), (0, .43)], (lx, ly, 1.105), brass)
        self.shade = NT("shade"); g = self.shade; em = g.value("k", 1.); self.shade_m = g.out(g.n("BsdfPrincipled", {"Base Color": c4(srgb("#D8A55A")), "Roughness": .7, "Transmission Weight": .0, "Emission Color": (1, .50, .16, 1), "Emission Strength": g.math("MULTIPLY", em, 1.5)}).outputs[0])
        lathe("lampshade", [(.30, 0), (.27, .10), (.19, .30), (.16, .34)], (lx, ly, 1.42), self.shade_m, solid=.012)
        self.bulb = glow_mat("bulb", (1, .72, .36), 1.); lathe("deskbulb", [(0, 0), (.05, .02), (.06, .07), (.03, .12), (0, .13)], (lx, ly, 1.46), self.bulb)
        self.p_desk = st.light("desk_lamp", "POINT", (lx, ly, 1.50), (0, 0, 0), 0, (1, .62, .28), .10)
        g = NT("globe"); n1 = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 4.2, "Detail": 6.0}).outputs[0]
        gm = g.out(g.n("BsdfPrincipled", {"Base Color": g.mix(g.step(n1, .50, .53), tuple(srgb("#1C5568")), tuple(srgb("#C49A4E"))), "Roughness": .3, "Coat Weight": .6}).outputs[0])
        G = Grid("globe", [(48, 33, True, False)], gm); G.set(ball((0, 0, 0), (.27, .27, .27), 48, 33)); G.ob.location = (dx+.40, dy-.05, 1.52)
        a = np.linspace(-.55, math.pi+.55, 40); rod("meridian", np.stack([dx+.40+.31*np.sin(a-.2), 0*a+dy-.05, 1.52-.31*np.cos(a-.2)], -1), .012, brass); lathe("globefoot", [(0, 0), (.16, 0), (.15, .03), (.03, .06), (.025, .14), (0, .15)], (dx+.40, dy-.05, 1.105), brass)
        for i, (sx, c, r) in enumerate(((.46, 0, 6), (.42, 2, -9), (.38, 1, 14))): box(f"stack{i}", (sx, .32, .075), (dx-.05, dy-.28, 1.145+i*.078), mats[c], .012, (0, 0, r))
        gl = NT("glass"); glm = gl.out(gl.n("BsdfPrincipled", {"Base Color": (1, 1, 1, 1), "Roughness": .05, "Alpha": .28, "Coat Weight": 1.}).outputs[0])
        lathe("chai_glass", [(.050, 0), (.055, .06), (.066, .16)], (dx-.62, dy-.36, 1.105), glm, solid=.004); lathe("chai", [(0, .010), (.044, .010), (.054, .11), (0, .11)], (dx-.62, dy-.36, 1.107), plain("chai", srgb("#B5672B"), .2))
        # hanging lamp over the mascot's right shoulder, with visible light in the air
        hx, hy, hz = -.95, .55, 3.55; rod("cord", [(hx, hy, z) for z in np.linspace(hz+.2, Hh, 8)], .010, iron)
        lathe("hangshade", [(.05, .24), (.09, .20), (.30, .04), (.34, 0)], (hx, hy, hz), plain("enamel", srgb("#14404A"), .3, coat=.6), solid=.014); lathe("hangbulb", [(0, -.05), (.05, -.03), (.065, .03), (.03, .10), (0, .11)], (hx, hy, hz+.02), self.bulb)
        self.p_hang = st.light("hang_lamp", "SPOT", (hx, hy, hz-.02), (hx+.05, hy-.05, 0), 0, (1, .66, .32), .06, 82, .55)
        self.cone = cone_mat("cone", (1, .60, .26), .1); G = Grid("lightcone", [(64, 12, True, False)], self.cone, uv=True); aa = np.linspace(0, 2*np.pi, 64, endpoint=False)[:, None]; v = np.linspace(0, 1, 12)[None, :]; rr = .30+1.55*v
        G.set(np.stack([hx+np.cos(aa)*rr, hy+np.sin(aa)*rr, hz-.02-3.4*v+0*aa], -1)); self._quiet(G.ob)
        # moon beam through the window: real spot, plus a faint visible shaft
        self.beam = st.light("moonbeam", "SPOT", (3.0, 9.5, 7.8), (-.35, -.9, 0), 0, (.42, .60, 1), .18, 16, .3)
        self.shaft = cone_mat("shaft", (.35, .55, 1), .05); G = Grid("moonshaft", [(4, 14, True, False)], self.shaft, uv=True); top = np.array([[cx-hw*.8, D, sill+.1], [cx+hw*.8, D, sill+.1], [cx+hw*.8, D, 3.3], [cx-hw*.8, D, 3.3]]); dirv = np.array([-1.35, -3.4, -2.6]); v = np.linspace(0, 1, 14)[None, :, None]
        G.set(top[:, None]*(1-v)+(top[:, None]+dirv*[1, 1, 1]+(top[:, None]-top.mean(0))*.12)*v); self._quiet(G.ob)
        # rug, wall clock, portrait frames, trunk, near objects
        g = NT("rug"); uv = g.n("SeparateXYZ", {"Vector": g.n("TexCoord").outputs["Generated"]}); r = g.math("SQRT", g.math("ADD", g.math("POWER", g.math("SUBTRACT", uv.outputs[0], .5), 2.0), g.math("POWER", g.math("SUBTRACT", uv.outputs[1], .5), 2.0)))
        an = g.math("ARCTAN2", g.math("SUBTRACT", uv.outputs[1], .5), g.math("SUBTRACT", uv.outputs[0], .5)); pet = g.math("MULTIPLY", g.math("ABSOLUTE", g.math("SINE", g.math("MULTIPLY", an, 8.0))), .055)
        b1 = g.step(g.math("ABSOLUTE", g.math("SUBTRACT", r, .455)), .018, .012); b2 = g.step(g.math("ABSOLUTE", g.math("SUBTRACT", r, g.math("ADD", .30, pet))), .012, .007); b3 = g.step(r, g.math("ADD", .10, pet) if False else .13, .12)
        c = g.mix(g.math("MAXIMUM", b1, g.math("MAXIMUM", b2, b3)), tuple(srgb("#6E1F22")), tuple(srgb("#D0A050"))); wv = g.n("TexNoise", {"Vector": g.n("TexCoord").outputs["Object"], "Scale": 90.0}).outputs[0]
        rm = g.out(g.n("BsdfPrincipled", {"Base Color": c, "Roughness": .95, "Sheen Weight": .06, "Normal": g.n("Bump", {"Height": wv, "Strength": .6, "Distance": .01}).outputs[0]}).outputs[0])
        lathe("rug", [(0, .022), (1.40, .022), (1.44, .012), (1.45, 0)], (0, -.05, 0), rm, 96)
        lathe("clock", [(0, .02), (.24, .02)], (-.62, D-.03, 3.35), plain("dial", srgb("#EADBB8"), .5)).rotation_euler = (math.pi/2, 0, 0); a = np.linspace(0, 2*np.pi, 64, endpoint=False)
        G = Grid("clockrim", [(64, 10, True, True)], brass); G.set(tube(np.stack([-.62+.25*np.cos(a), 0*a+D-.05, 3.35+.25*np.sin(a)], -1), .030, 10, up=(0, 1, 0), closed=True))
        for i in range(12): b = i*math.pi/6; box(f"tick{i}", (.012, .01, .04), (-.62+.20*math.sin(b), D-.065, 3.35+.20*math.cos(b)), iron, 0, (0, math.degrees(b), 0))
        self.hands = [box("hr", (.022, .01, .13), (-.62, D-.07, 3.35), iron, 0), box("mn", (.014, .01, .19), (-.62, D-.075, 3.35), iron, 0)]
        for h, ang, L in zip(self.hands, (100, 20), (.05, .08)): h.rotation_euler = (0, math.radians(ang), 0); h.location = (-.62+L*math.sin(math.radians(ang)), D-.07, 3.35+L*math.cos(math.radians(ang)))
        box("trunk", (1.0, .6, .52), (-2.75, 1.30, .27), wood("trunkw", (.05, .028, .016), (.13, .075, .040)), .03, (0, 0, 8)); [box(f"strap{x}", (.07, .63, .55), (-2.75+x, 1.30+x*.14, .272), brass, .012, (0, 0, 8)) for x in (-.3, .3)]
        for i, (sx, c, r) in enumerate(((.60, 3, 12), (.52, 6, -6), (.50, 5, 20), (.42, 7, 4))): box(f"trk{i}", (sx, .38, .09), (-2.75, 1.25, .58+i*.093), mats[c], .012, (0, 0, r))
        for i, (sx, c, r) in enumerate(((.62, 0, 24), (.55, 4, 10), (.50, 1, 33), (.44, 2, 18), (.40, 8, 40))): box(f"near{i}", (sx, .42, .10), (-1.42, -2.35, .05+i*.102), mats[c], .012, (0, 0, r))
        # dust in the light
        R = np.random.RandomState(5); self.dust_p = R.rand(120, 4); g = NT("dust"); dm = g.out(g.n("AddShader", {0: g.n("Emission", {"Color": (1, .8, .55, 1), "Strength": g.value("k", .6)}).outputs[0], 1: g.n("BsdfTransparent").outputs[0]}).outputs[0]); self.dust_m = dm
        self.dust = Grid("dust", [(6, 5, True, False)]*120, dm); self.dust_at(0.); self._quiet(self.dust.ob)
    def _quiet(self, o):
        for a in ("visible_diffuse", "visible_glossy", "visible_shadow", "visible_transmission", "visible_volume_scatter"): setattr(o, a, False)
    def rain_at(self, t):
        p = self.rain_p; z = 7-((p[:, 2]*9+t*(9+3*p[:, 3])) % 9); x = -4.5+11*p[:, 0]+(7-z)*-.05; y = 3.4+4*p[:, 1]; L = .30+.2*p[:, 3]; w = .006
        self.rain.set(np.stack([np.stack([np.stack([x-w, y, z], -1), np.stack([x-w+L*.05, y, z+L], -1)], 1), np.stack([np.stack([x+w, y, z], -1), np.stack([x+w+L*.05, y, z+L], -1)], 1)], 1))
    def dust_at(self, t):
        p = self.dust_p; x = -2.6+4.4*p[:, 0]+.10*np.sin(t*.7+p[:, 3]*9); y = -1.9+3.6*p[:, 1]+.08*np.cos(t*.5+p[:, 2]*8); z = .3+3.0*((p[:, 2]+t*.012*(p[:, 3]-.3)) % 1)
        b = ball((0, 0, 0), (1, 1, 1), 6, 5); r = .0022+.0032*p[:, 3]; self.dust.set(b[None]*r[:, None, None, None]+np.stack([x, y, z], -1)[:, None, None])
    def practical(self, k):
        """All lamps of the room; k 0 = off, 1 = on."""
        for m, v in ((self.shade_m, 1.), (self.bulb, 14.), (self.cone, .13)): m.node_tree.nodes["k"].outputs[0].default_value = k*v
        self.p_desk.data.energy = 30*k; self.p_hang.data.energy = 210*k; self.dust_m.node_tree.nodes["k"].outputs[0].default_value = .10+.55*k
    def moon(self, k, flash=0.):
        self.beam.data.energy = 5200*k+42000*flash; self.shaft.node_tree.nodes["k"].outputs[0].default_value = .035*k+.35*flash; self.sky.node_tree.nodes["k"].outputs[0].default_value = 1+16*flash
