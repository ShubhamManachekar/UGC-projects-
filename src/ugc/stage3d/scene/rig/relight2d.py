"""Relight the ready-made PNG frames without Blender, for flat (2D) videos.

    from relight2d import relight, load
    rgba = relight("frames/scared/hold_01.png", look="moonlight", t=0.4)      # numpy uint8, height x width x 4
Each colour frame has a normals picture (which way every pixel faces), so light can come from any side."""
import math, os
import numpy as np
from PIL import Image

# look: (ambient colour and level, [(direction x right, y up, z to viewer), colour, strength, rim only], glow strength)
W, WARM, MOON, RED, GRN, VIO = (1,.97,.92), (1,.72,.42), (.36,.54,1), (1,.14,.08), (.50,1,.58), (.60,.28,1)
LOOKS = {
 "studio":    ((1,1,1), 1.0, [], 1.0),
 "lamp":      ((.55,.60,.80), .42, [((-.6,.55,.55), WARM, 1.05, 0), ((.9,.3,-.3), MOON, .9, 1)], 1.15),
 "moonlight": ((.34,.46,.86), .34, [((-.7,.6,-.1), MOON, 1.3, 1), ((.3,.7,.5), MOON, .40, 0)], 1.35),
 "rim":       ((.35,.42,.60), .12, [((-.9,.35,-.2), (.65,.82,1), 1.9, 1), ((.9,.35,-.2), WARM, 1.9, 1)], 1.3),
 "torch":     ((.30,.36,.60), .14, [((.0,-.85,.55), WARM, 1.45, 0)], 1.2),
 "ghost":     ((.30,.26,.60), .16, [((.0,-.85,.50), GRN, 1.25, 0), ((-.9,.4,-.2), VIO, 1.5, 1)], 1.3),
 "alert":     ((.55,.25,.35), .30, [((-.5,.4,.7), RED, 1.0, 0), ((.9,.4,-.2), RED, 1.4, 1)], 1.2),
 "golden":    ((.80,.66,.62), .50, [((-.8,.35,.3), (1,.62,.30), 1.15, 0), ((-.9,.3,-.3), (1,.6,.25), 1.3, 1)], 1.0),
}
def load(path):
    c = np.asarray(Image.open(path).convert("RGBA"), np.float32)/255
    p = path.replace(os.sep, "/"); i = p.rfind("frames/"); np_ = p[:i]+"normals/"+p[i+7:]
    n = Image.open(np_).convert("RGB").resize((c.shape[1], c.shape[0]), Image.BILINEAR); n = np.asarray(n, np.float32)/255*2-1
    n[..., 2] = np.abs(n[..., 2]); return c, n/(np.linalg.norm(n, axis=-1, keepdims=True)+1e-6)
def level(kind, t):
    if kind == "flicker":
        k = math.sin(t*41)+math.sin(t*67.3+1)+math.sin(t*23.7+2); return .15 if k > 1.15 else 1-.10*max(0, math.sin(t*90))
    if kind == "pulse": return .35+.65*(.5+.5*math.cos(t*2*math.pi*1.25))**1.5
    return 1.
def relight(frame, look="lamp", t=0., effect=None, flash=0., gain=1.):
    """frame: a path, or the (colour, normals) pair from load(). effect: None, "flicker" or "pulse". flash: 0 to 1 for lightning."""
    c, n = load(frame) if isinstance(frame, str) else frame
    if look == "studio" and not flash and not effect: return (c*255+.5).astype(np.uint8)
    amb, ak, lights, gk = LOOKS[look]; rgb = np.where(c[..., :3] <= .04045, c[..., :3]/12.92, ((c[..., :3]+.055)/1.055)**2.4); k = level(effect, t)*gain
    L = np.ones_like(rgb)*np.array(amb, np.float32)*ak*(1 if not lights else (.5+.5*k))
    ls = [(d, col, s*k, r) for d, col, s, r in lights]+([((-.6,.75,.1), (.80,.88,1), 2.6*flash, 1), ((.3,.6,.7), (.80,.88,1), 1.1*flash, 0)] if flash else [])
    fres = (1-np.clip(n[..., 2], 0, 1))**2.2
    for d, col, s, rim in ls:
        d = np.array(d, np.float32); d /= np.linalg.norm(d); lam = np.clip(n[..., 0]*d[0]+n[..., 1]*d[1]+(0 if rim else n[..., 2]*d[2]), 0, 1)
        L += (lam*(fres*1.8 if rim else 1))[..., None]*np.array(col, np.float32)*s
    lum = rgb.max(-1); sat = lum-rgb.min(-1); own = np.clip((lum-.62)/.30, 0, 1)*np.clip(((rgb[..., 0]-rgb[..., 2])*1.6), 0, 1)       # belly and antenna tips keep their own light
    out = rgb*(L*(1-own[..., None])+gk*own[..., None]); out = out*(1+out/4)/(1+out); out = out/ (1*(1+.25)/(2))*1.0
    out = np.clip(out, 0, 1); out = np.where(out <= .0031308, out*12.92, 1.055*out**(1/2.4)-.055)
    return (np.dstack([out, c[..., 3]])*255+.5).astype(np.uint8)
