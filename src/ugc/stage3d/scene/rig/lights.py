"""Lighting looks that follow the mascot into any 3D set.

    rig = lights.LightRig()
    rig.apply("lamp", t)                      # t in seconds, flicker and lightning need it
    rig.apply("lamp", t, to="moonlight", mix=.4)
Every look is a small table: light -> (colour, power), plus world level, exposure and a flicker kind."""
import math, bpy
import numpy as np
import studio as st

WARM, AMB, COOL, MOON, RED, VIO, GRN, WHT = (1,.72,.42),(1,.52,.18),(.62,.80,1),(.32,.50,1),(1,.10,.05),(.55,.22,1),(.35,1,.45),(1,.96,.90)
# lights: key (front left), fill (front right), rim_l, rim_r (behind), under (below the chin), top (straight down), practical (lamps in the set)
LOOKS = {
 "studio":    dict(key=(WHT,170), fill=(COOL,40), rim_r=(COOL,190), world=((.30,.36,.46),.35), practical=.6),
 "lamp":      dict(key=(WARM,95), fill=(MOON,10), rim_r=(MOON,70), rim_l=(AMB,40), world=((.10,.14,.26),.16), practical=1.),
 "moonlight": dict(key=(MOON,16), fill=(MOON,5), rim_l=(MOON,150), rim_r=(COOL,60), world=((.06,.11,.26),.20), practical=0.),
 "rim":       dict(rim_l=(COOL,230), rim_r=(AMB,210), world=((.04,.06,.12),.10), practical=.05),
 "torch":     dict(under=(WARM,38), rim_r=(MOON,45), world=((.04,.06,.13),.10), practical=0.),
 "ghost":     dict(under=((.55,1,.60),30), rim_l=(VIO,120), rim_r=(MOON,80), world=((.05,.04,.12),.14), practical=.08, flicker="slow"),
 "alert":     dict(key=(RED,55), rim_r=(RED,170), rim_l=(MOON,50), world=((.14,.03,.05),.16), practical=.15, flicker="pulse"),
 "flicker":   dict(key=(WARM,95), fill=(MOON,10), rim_r=(MOON,70), world=((.08,.11,.22),.14), practical=1., flicker="bad_bulb"),
 "lightning": dict(key=(MOON,14), rim_l=(MOON,110), rim_r=(COOL,60), world=((.06,.11,.26),.18), practical=0., flicker="storm"),
 "daylight":  dict(key=((1,.93,.82),230), fill=((.70,.84,1),80), rim_r=(WHT,120), world=((.55,.70,.95),.75), practical=.2),
 "golden":    dict(key=((1,.62,.28),190), fill=((.55,.60,1),25), rim_l=((1,.55,.2),260), world=((.42,.30,.34),.35), practical=.5),
 "idea":      dict(key=(WHT,120), fill=(WARM,45), rim_r=(WARM,170), rim_l=(WARM,120), world=((.32,.26,.20),.30), practical=1.2),
}
PLACE = dict(key=((-2.4,-3.0,3.3),1.3), fill=((2.8,-2.8,1.7),1.8), rim_l=((-2.1,1.9,2.9),.8), rim_r=((2.0,2.0,2.7),.8), under=((.15,-1.25,.18),.25), top=((0,-.1,4.2),.6))

def wobble(kind, t):
    """Brightness factors (lights, practicals) and extra flash at time t."""
    if kind == "bad_bulb":
        k = math.sin(t*41)+math.sin(t*67.3+1)+math.sin(t*23.7+2); on = .12 if k > 1.15 else 1. - .10*max(0,math.sin(t*90))
        return on, on, 0.
    if kind == "slow": v = .82+.18*math.sin(t*5.1)*math.sin(t*2.3+1); return v, v, 0.
    if kind == "pulse": v = .35+.65*(.5+.5*math.cos(t*2*math.pi*1.25))**1.5; return v, v, 0.
    if kind == "storm": return 1., 1., flash(t % 4.)
    return 1., 1., 0.

def flash(t):
    """One lightning strike: double hit, then a fading glow. t = seconds since the strike."""
    if t < 0 or t > 1.1: return 0.
    return max(math.exp(-t*26), .75*math.exp(-abs(t-.17)*20)*(t > .10), .28*math.exp(-(t-.2)*5)*(t > .2))

class LightRig:
    def __init__(self, scale=1., practicals=()):
        """practicals: list of functions f(level) that dim the lamps standing in the set."""
        self.L = {k: st.light("rig_"+k, "AREA", p, (0,-.1,1.35), 0, WHT, s*scale) for k,(p,s) in PLACE.items()}
        self.home = {k: np.array(p) for k,(p,s) in PLACE.items()}; self.practicals = list(practicals)
        for k in ("fill","under"): self.L[k].visible_glossy = False
        for o in self.L.values(): o.visible_camera = False
    def follow(self, x=0., y=0., z=0., turn=0.):
        """Move the rig with the mascot; turn (degrees) swings it, so a key can stay on the camera's side."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        for k, o in self.L.items():
            p = self.home[k]; o.location = (x+p[0]*c-p[1]*s, y+p[0]*s+p[1]*c, z+p[2]); st.aim(o, (x, y-.1, z+1.35))
    def _get(self, look, t):
        d = LOOKS[look]; a, b, f = wobble(d.get("flicker"), t); v = {}
        for k in PLACE:
            c, w = d.get(k, (WHT, 0.)); v[k] = np.array(c, float)*w*a
        v["rim_l"] = v["rim_l"] + np.array([.75,.86,1])*f*900; v["key"] = v["key"] + np.array([.75,.86,1])*f*160
        wc, ws = d["world"]; v["world"] = np.array(wc)*ws + np.array([.5,.65,1])*f*.7; v["practical"] = d.get("practical", 0.)*b; v["flash"] = f
        return v
    def apply(self, look, t=0., to=None, mix=0., gain=1., extra_flash=0.):
        v = self._get(look, t)
        if to: w = self._get(to, t); v = {k: v[k]*(1-mix)+w[k]*mix for k in v}
        if extra_flash:
            f = extra_flash; v["rim_l"] = v["rim_l"]+np.array([.75,.86,1])*f*900; v["key"] = v["key"]+np.array([.75,.86,1])*f*160
            v["world"] = v["world"]+np.array([.5,.65,1])*f*.7; v["flash"] = max(v["flash"], f)
        for k, o in self.L.items():
            e = float(max(v[k])); o.data.energy = e*gain; o.data.color = tuple(v[k]/e) if e > 0 else (1,1,1); o.hide_render = e <= .01
        m = float(max(v["world"].max(), 1e-6)); st.world(bpy.context.scene, tuple(v["world"]/m), m)
        for f in self.practicals: f(v["practical"])
        return v
