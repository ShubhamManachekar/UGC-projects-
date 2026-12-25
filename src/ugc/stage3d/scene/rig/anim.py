"""Turns emotion names into smooth motion. Pure numbers: no Blender needed here."""
import math
from mascot_controls import NEUTRAL
from emotions import E, V

FACE = [k for k in NEUTRAL if k[:3] not in ("lh_", "rh_")]
HANDS = [k for k in NEUTRAL if k[:3] in ("lh_", "rh_")]

def target(name): return {**NEUTRAL, **E[name][3]}

def blend(a, b, face, hands=None):
    """Pose between a and b. face and hands run 0 to 1 (a little over 1 overshoots). Hands travel on an arc in front of the body."""
    hands = face if hands is None else hands
    p = {k: a[k] + (b[k] - a[k]) * face for k in FACE}
    p.update({k: a[k] + (b[k] - a[k]) * hands for k in HANDS})
    bow = max(0., math.sin(math.pi * min(max(hands, 0), 1)))
    for s in ("lh_", "rh_"):
        d = math.dist([a[s + c] for c in "xyz"], [b[s + c] for c in "xyz"])
        p[s + "y"] -= .22 * d * bow; p[s + "x"] += .16 * d * bow
        p[s + "head"] = min(max(p[s + "head"], 0), 1)
    return p

def ease(t):
    """Small wind-up, fast move, soft overshoot, settle."""
    if t <= 0: return 0.
    if t >= 1: return 1.
    if t < .22: return -.07 * math.sin(math.pi * t / .22)
    u = (t - .22) / .78; c = 1.35
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2

def level(name, k):
    """Still at a given strength: 0.4 is a hint, 0.7 clear, 1 full. Hands join from 0.6 up."""
    return blend(NEUTRAL, target(name), k, 1. if k >= .6 else 0.)

def move(a, b, t):
    """Transition from pose a to pose b, t from 0 to 1, with a blink in the middle and lagging antennae."""
    f = ease(t); p = blend(a, b, f, ease(max(0., t * 1.12 - .12)))
    lag = ease(max(0., t * 1.25 - .25)); over = math.sin(math.pi * 2.2 * t) * (1 - t) * .22 * (t > .22)
    for k in ("ant_up", "ant_out", "ant_curl"): p[k] = a[k] + (b[k] - a[k]) * lag + over
    p["blink"] = max(p["blink"], math.exp(-((t - .30) / .13) ** 2) * .95)
    p["head_squash"] += .05 * math.sin(math.pi * min(t / .3, 1)) * -1 * (t < .3) + .045 * math.exp(-((t - .55) / .12) ** 2)
    p["scarf"] += over * 1.6; p["body_z"] += -.02 * math.sin(math.pi * min(t / .3, 1)) * (t < .3)
    return p

def idle(p, kind, t):
    """Keeps a held pose alive. t runs 0 to 1 and loops."""
    p = dict(p); w = 2 * math.pi * t; s, c = math.sin(w), math.cos(w); s2, s3 = math.sin(2 * w), math.sin(3 * w)
    def add(**k):
        for a, b in k.items(): p[a] += b
    add(body_squash=.010 * s, head_z=.006 * s, ant_curl=.06 * c, ant_up=.03 * s, scarf=.10 * s, glow=p["glow"] * .06 * s)
    if kind == "wave": add(rh_x=.05 * s2, rh_fx=.38 * s2, head_tilt=1.5 * s)
    elif kind == "laugh": add(body_z=.018 * abs(s2), head_nod=2.5 * s2, mouth_open=.022 * s2, head_z=.012 * s2, ant_up=.12 * s2, body_squash=.02 * s2)
    elif kind == "bounce": add(root_z=.16 * max(0, s), body_squash=-.07 * max(0, -s) + .04 * max(0, s), wing_beat=s3, lh_z=.05 * s, rh_z=.05 * s, ant_up=-.18 * s, scarf=.5 * s2, coat=.12 * max(0, s))
    elif kind == "bounce_small": add(root_z=.05 * max(0, s), rh_z=.03 * s, ant_up=.08 * s, glow=.5 * s)
    elif kind == "sway": add(head_tilt=3.5 * s, body_side=1.4 * s, ant_curl=.12 * c, scarf=.25 * s)
    elif kind == "talk": add(head_nod=2.5 * s2, head_turn=2.5 * s, lh_z=.03 * s2, rh_z=.03 * s2, mouth_open=.028 * s2, brow_h=.15 * s)
    elif kind == "scan": add(look_x=-(p["look_x"]) * (1 - c), head_turn=-9 * s, body_side=1.5 * s, ant_skew=.15 * s)
    elif kind in ("tremble", "tremble_soft", "tremble_hard"):
        a = dict(tremble=1., tremble_soft=.45, tremble_hard=1.7)[kind]; q = s3
        add(root_x=.006 * a * q, head_tilt=1.1 * a * math.sin(3 * w + 1), head_x=.005 * a * q, lh_x=.007 * a * q, rh_x=-.007 * a * q, mouth_wave=.25 * a * s2, ant_curl=.12 * a * math.sin(3 * w + 2), glow=-p["glow"] * .30 * a * max(0, s3) * (kind != "tremble_soft"), wing_beat=.8 * q)
    elif kind == "sob": add(body_z=-.018 * abs(s2), head_nod=2.6 * s2, mouth_wave=.35 * s, tear_slide=((p["tear_slide"] + t) % 1) - p["tear_slide"], ant_up=.06 * s2)
    elif kind == "sleep": add(head_nod=3.2 * s, body_squash=.02 * s, mouth_open=.014 * s, glow=p["glow"] * .35 * s, ant_up=.05 * s)
    elif kind == "dizzy": add(head_tilt=9 * s, head_nod=5 * c, look_x=.55 * c, look_z=.55 * s, body_side=3 * c, ant_skew=.35 * s)
    elif kind == "float": add(root_z=.05 * s, head_tilt=4 * c, wing_beat=s3, lh_z=.035 * c, rh_z=-.035 * c, glow=.45 * s2, scarf=.5 * c, coat=.08 * s)
    return p

def speak(p, sound, k=1.):
    """Lay a speech mouth over any pose. Keeps half of the emotion's smile or frown."""
    v = {**{x: NEUTRAL[x] for x in ("teeth_low", "tooth_lines", "tongue", "tongue_out", "mouth_wave")}, **V[sound]}; p = dict(p)
    p["mouth_smile"] *= .6 * (1 - .8 * V[sound].get("mouth_round", 0) * k); p["mouth_skew"] *= .4
    for a, b in v.items(): p[a] = p[a] + (b - p[a]) * k
    return p
