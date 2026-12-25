"""Named hand gestures, emotions and speech mouths for the mascot. Everything is a change from NEUTRAL."""
O = dict(thumb=0., index=0., mid=0., pinky=0.)          # open hand
F = dict(thumb=.95, index=1., mid=1., pinky=1.)         # fist
def h(x, y, z, f, p, c=None, **k):
    d = dict(x=x, y=y, z=z, fx=f[0], fy=f[1], fz=f[2], px=p[0], py=p[1], pz=p[2]); d.update(c or {}); d.update(k); return d
PT = dict(thumb=.8, index=0., mid=1., pinky=1.)
G = {
 "wave":      h(.64, -.22, 1.34, (.25, 0, 1), (0, -1, .1), O, spread=.8),
 "fist_low":  h(.52, -.16, .56, (.05, -.25, -1), (-1, 0, 0), F, elbow=.35),
 "fist_up":   h(.66, -.20, 1.50, (.1, 0, 1), (-.2, -1, 0), F),
 "fist_chest":h(.26, -.50, .92, (-.35, -.35, .9), (-.7, .6, 0), F, elbow=.3),
 "point_up":  h(.56, -.34, 1.30, (.05, -.08, 1), (-.45, -.85, 0), PT),
 "point_side":h(.86, -.24, 1.02, (1, -.15, .22), (0, -.75, -.6), PT),
 "point_you": h(.30, -.72, 1.00, (-.12, -1, .10), (-.35, 0, -1), PT),
 "stop":      h(.40, -.62, 1.10, (.04, -.12, 1), (0, -1, -.1), O, spread=.55),
 "cheek":     h(.415, -.40, 1.34, (-.12, .02, 1), (-.80, .55, 0), dict(thumb=.1, index=.12, mid=.15, pinky=.2), head=1., spread=.4),
 "chin":      h(.13, -.50, 1.145, (-.25, .05, 1), (-.45, .85, 0), dict(thumb=.1, index=.10, mid=1., pinky=1.), head=1.),
 "mouth":     h(.09, -.60, 1.33, (-.85, .02, .50), (-.05, 1, 0), dict(thumb=.3, index=.12, mid=.15, pinky=.2), head=1.),
 "face":      h(.12, -.61, 1.60, (-.40, .02, .92), (-.05, 1, 0), dict(thumb=.3, index=.1, mid=.1, pinky=.12), head=1., spread=.7),
 "hip":       h(.455, -.16, .60, (-.55, -.55, -.60), (-.65, .55, .1), F, elbow=1.),
 "shrug":     h(.74, -.34, 1.00, (.85, -.35, .28), (0, -.15, 1), O, spread=.7),
 "namaste":   h(.030, -.52, 1.00, (0, -.22, 1), (-1, 0, 0), dict(thumb=.35, index=0., mid=0., pinky=0.), spread=.05, elbow=.75),
 "fold_top":  h(-.17, -.50, .83, (-1, .12, .12), (0, 1, 0), dict(thumb=.5, index=.35, mid=.4, pinky=.45), elbow=.45),
 "fold_low":  h(-.13, -.46, .73, (-1, .15, .05), (0, 1, 0), dict(thumb=.5, index=.5, mid=.5, pinky=.5), elbow=.45),
 "thumbs_up": h(.40, -.58, 1.06, (-.30, -1, 0), (-1, .30, 0), dict(thumb=0., index=1., mid=1., pinky=1.)),
 "thumbs_down":h(.40, -.58, 1.02, (-.30, -1, 0), (1, -.30, 0), dict(thumb=0., index=1., mid=1., pinky=1.), elbow=.8),
 "shh":       h(.035, -.655, 1.215, (.01, .03, 1), (-.45, .9, 0), dict(thumb=.8, index=0., mid=1., pinky=1.), head=1.),
 "claw":      h(.52, -.52, 1.10, (-.05, -.55, .85), (0, -.85, -.55), dict(thumb=.45, index=.45, mid=.45, pinky=.45), spread=1.),
 "rub":       h(.045, -.54, .93, (-.25, -.45, .85), (-1, 0, -.2), dict(thumb=.4, index=.35, mid=.4, pinky=.45), spread=.1, elbow=.7),
 "salute":    h(.36, -.50, 1.735, (-.88, .02, .30), (-.1, .55, -.85), dict(thumb=.5, index=0., mid=0., pinky=0.), head=1., spread=.02, elbow=.7),
 "heart":     h(.05, -.49, .88, (-.90, .10, .38), (0, 1, 0), dict(thumb=.2, index=.12, mid=.15, pinky=.2), elbow=.3),
 "hold_head": h(.50, -.30, 1.72, (-.42, -.10, .9), (-.85, .35, -.3), dict(thumb=.2, index=.3, mid=.3, pinky=.3), head=1., spread=.8, elbow=.7),
 "brow_wipe": h(.10, -.60, 1.84, (-.95, .02, .15), (-.05, 1, -.25), dict(thumb=.4, index=.1, mid=.1, pinky=.1), head=1., elbow=.6),
 "look_out":  h(.13, -.62, 1.86, (-1, .05, .02), (0, .25, -1), dict(thumb=.5, index=.05, mid=.05, pinky=.05), head=1., spread=.02, elbow=.8),
 "ear":       h(.64, -.16, 1.50, (-.18, -.15, 1), (-.4, -.9, 0), dict(thumb=.2, index=.25, mid=.25, pinky=.25), head=1., spread=.05),
 "hug_top":   h(-.20, -.44, .92, (-.85, .30, .40), (-.1, 1, 0), dict(thumb=.4, index=.35, mid=.35, pinky=.4), elbow=-.1),
 "hug_low":   h(-.19, -.45, .77, (-.90, .28, .25), (-.1, 1, 0), dict(thumb=.4, index=.35, mid=.35, pinky=.4), elbow=-.1),
 "gasp":      h(.60, -.40, 1.12, (.22, -.25, 1), (0, -1, 0), O, spread=1.),
 "present":   h(.66, -.52, .98, (.65, -.65, .20), (-.05, -.10, 1), dict(thumb=.05, index=.05, mid=.1, pinky=.18), spread=.5),
 "eye_wipe":  h(.225, -.60, 1.50, (-.35, .05, .92), (-.05, 1, 0), dict(thumb=.7, index=.75, mid=.8, pinky=.8), head=1.),
 "open_low":  h(.60, -.30, .62, (.40, -.35, -.85), (-.2, -.9, .3), O, spread=.7),
 "droop":     h(.44, -.16, .44, (0, -.12, -1), (-1, .1, 0), dict(thumb=.2, index=.2, mid=.22, pinky=.25)),
 "count1":    h(.52, -.42, 1.18, (0, -.08, 1), (0, -1, 0), dict(thumb=.9, index=0., mid=1., pinky=1.)),
 "count2":    h(.52, -.42, 1.18, (0, -.08, 1), (0, -1, 0), dict(thumb=.9, index=0., mid=0., pinky=1.), spread=.9),
 "count3":    h(.52, -.42, 1.18, (0, -.08, 1), (0, -1, 0), dict(thumb=.9, index=0., mid=0., pinky=0.), spread=.8),
}
def H(l=None, r=None):
    d = {}
    for s, g in (("l", l), ("r", r)):
        if g: d.update({f"{s}h_{k}": v for k, v in G[g].items()})
    return d
AMBER, WHITE, RED, BLUE, GREEN, PINK, VIOLET = ((1, .50, .05), (1, .80, .42), (1, .13, .02), (.16, .42, 1), (.42, 1, .10), (1, .25, .30), (.62, .20, 1))
def glow(k, c=AMBER): return dict(glow=k, glow_r=c[0], glow_g=c[1], glow_b=c[2])

# name: (Hindi, group, idle move, controls)
E = {}
def e(name, hindi, group, idle, l=None, r=None, g=(1, AMBER), **k): E[name] = (hindi, group, idle, {**H(l, r), **glow(*g), **k})

SM = dict(cheek=.9, lid_low=-34, low_arch=16)            # smiling eyes
# --- warm
e("neutral", "सामान्य", "warm", "breathe")
e("happy", "खुश", "warm", "breathe", mouth_w=.18, mouth_open=.075, mouth_smile=.9, mouth_top=.10, teeth_up=.55, brow_h=.4, ant_up=.95, blush=.45, g=(1.15, AMBER), **SM)
e("welcome", "स्वागत", "warm", "wave", r="wave", mouth_w=.18, mouth_open=.10, mouth_smile=.85, mouth_top=.10, teeth_up=.6, jaw=.25, brow_h=.6, head_tilt=-6, ant_up=1., g=(1.15, AMBER), **SM)
e("namaste", "नमस्ते", "warm", "breathe", l="namaste", r="namaste", mouth_w=.16, mouth_smile=.85, blink=.0, lid_up=14, lid_arch=26, head_nod=10, brow_h=.3, cheek=.7, blush=.4)
e("laugh", "हँसी", "warm", "laugh", l="open_low", mouth_w=.21, mouth_open=.20, mouth_smile=.85, mouth_top=.08, teeth_up=.75, jaw=.75, lid_up=-2, lid_arch=40, lid_low=-3, low_arch=40, cheek=1., brow_h=.55, head_nod=-12, head_tilt=5, body_lean=-5, ant_up=1., coat=.3, blush=.5, g=(1.35, AMBER))
e("giggle", "खिलखिलाहट", "warm", "laugh", r="mouth", mouth_w=.15, mouth_smile=.9, lid_up=-2, lid_arch=40, lid_low=-3, low_arch=40, cheek=1., brow_h=.5, head_tilt=9, blush=.8, ant_out=.7, body_side=3, g=(1.2, AMBER))
e("excited", "उत्साहित", "warm", "bounce", l="fist_up", r="fist_up", mouth_w=.20, mouth_open=.17, mouth_smile=.75, mouth_top=.10, teeth_up=.7, jaw=.6, brow_h=1., eye_size=1.06, lid_up=62, cheek=.7, ant_up=1.15, wings=1., coat=.75, root_z=.0, blush=.45, g=(1.6, WHITE))
e("love", "प्यार", "warm", "sway", l="heart", r="heart", mouth_w=.15, mouth_smile=1., pupil=.42, iris=.70, spark=1.4, brow_h=.6, brow_ang=-.35, head_tilt=10, blush=1., cheek=.8, lid_low=-42, low_arch=6, ant_out=.35, ant_curl=.8, g=(1.3, PINK))
e("proud", "गर्व", "warm", "breathe", l="hip", r="hip", mouth_w=.17, mouth_smile=.95, lid_up=22, lid_arch=22, head_nod=-12, body_lean=-6, brow_h=.5, cheek=.7, ant_up=1.1, coat=.45, g=(1.3, AMBER))
e("relieved", "राहत", "warm", "breathe", r="brow_wipe", mouth_w=.12, mouth_open=.05, mouth_round=.8, mouth_smile=.35, lid_up=8, lid_arch=26, brow_ang=-.7, brow_h=.4, sweat=1., head_tilt=-7, ant_up=.35)
e("grateful", "आभारी", "warm", "breathe", r="heart", mouth_w=.16, mouth_smile=.85, lid_up=26, lid_arch=30, brow_ang=-.6, brow_h=.4, head_nod=8, head_tilt=6, blush=.6, cheek=.6)
e("thumbs_up", "बढ़िया", "warm", "breathe", r="thumbs_up", mouth_w=.18, mouth_open=.07, mouth_smile=.9, mouth_top=.10, teeth_up=.55, wink_l=1., brow_h=.3, brow_skew=-.6, head_tilt=-6, cheek=.8, ant_up=1.)
e("wink", "आँख मारना", "warm", "breathe", r="point_you", mouth_w=.17, mouth_smile=.75, mouth_skew=.9, wink_l=1., brow_skew=-.8, head_tilt=8, cheek=.6)
# --- thinking and storytelling
e("thinking", "सोच में", "story", "sway", r="chin", l="fold_low", mouth_w=.10, mouth_smile=-.2, mouth_skew=.8, mouth_x=.03, look_x=.65, look_z=.75, brow_h=.3, brow_skew=.7, brow_ang=.2, head_tilt=-8, head_turn=8, ant_curl=.8, lid_low=-44, g=(.8, AMBER))
e("curious", "जिज्ञासु", "story", "sway", mouth_w=.09, mouth_open=.03, mouth_round=1., mouth_smile=.2, eye_size=1.07, pupil=.33, brow_h=.8, brow_skew=.45, head_tilt=14, head_y=-.06, body_lean=6, ant_up=1.1, ant_curl=.75, ant_out=.35, lid_up=62)
e("idea", "सूझा!", "story", "bounce_small", r="point_up", mouth_w=.17, mouth_open=.12, mouth_smile=.7, mouth_top=.12, teeth_up=.6, jaw=.35, brow_h=1.1, eye_size=1.10, lid_up=66, ant_up=1.25, ant_out=.3, coat=.35, head_nod=-6, g=(2.0, WHITE))
e("explaining", "समझाना", "story", "talk", l="present", mouth_w=.15, mouth_open=.07, mouth_smile=.5, mouth_top=.2, teeth_up=.45, jaw=.2, brow_h=.4, brow_skew=.2, head_turn=6, head_tilt=4)
e("presenting", "पेश करना", "story", "talk", l="present", r="present", mouth_w=.17, mouth_open=.09, mouth_smile=.7, mouth_top=.15, teeth_up=.55, jaw=.3, brow_h=.6, coat=.35, g=(1.2, AMBER))
e("pointing_side", "उधर देखो", "story", "talk", l="point_side", look_x=.95, mouth_w=.13, mouth_open=.05, mouth_round=.5, mouth_smile=.35, brow_h=.6, head_turn=16, head_tilt=4)
e("pointing_you", "आप!", "story", "breathe", r="point_you", l="hip", mouth_w=.14, mouth_smile=.55, mouth_skew=.5, brow_ang=.45, brow_h=.05, lid_up=38, head_nod=4, body_lean=5)
e("listening", "सुनना", "story", "breathe", l="ear", mouth_w=.09, mouth_open=.02, mouth_round=.8, mouth_smile=.1, look_x=.8, brow_h=.5, brow_skew=.5, head_tilt=12, head_turn=-10, ant_up=1.2, ant_skew=.2, ant_curl=.7)
e("searching", "खोज", "story", "scan", r="look_out", mouth_w=.10, mouth_smile=-.05, lid_up=30, lid_low=-34, low_arch=0, brow_ang=.35, brow_h=-.1, body_lean=8, look_x=.3, ant_up=1.1, ant_out=.35)
e("confused", "उलझन", "story", "sway", r="hold_head", mouth_w=.12, mouth_smile=-.2, mouth_wave=1., brow_skew=1., brow_h=.3, brow_ang=-.2, head_tilt=-12, look_x=-.3, look_z=.5, ant_skew=.45, ant_curl=1., g=(.8, AMBER))
e("shrug", "पता नहीं", "story", "breathe", l="shrug", r="shrug", mouth_w=.13, mouth_smile=-.6, mouth_skew=.3, brow_h=.9, brow_ang=-.3, lid_up=36, head_tilt=10, head_z=-.03, coat=.3, ant_out=.9, ant_up=.6)
e("doubtful", "शक", "story", "breathe", l="fold_top", r="fold_low", mouth_w=.12, mouth_smile=-.35, mouth_skew=.8, lid_up=20, lid_arch=8, lid_low=-28, low_arch=4, brow_skew=1.1, brow_ang=.35, brow_h=-.1, head_turn=-10, look_x=.6, head_nod=3, ant_up=.6, g=(.75, AMBER))
e("determined", "पक्का इरादा", "story", "breathe", r="fist_chest", mouth_w=.13, mouth_smile=.15, brow_ang=.85, brow_h=-.15, lid_up=34, lid_tilt=-12, lid_low=-42, low_arch=-6, head_nod=5, body_lean=3, ant_up=1., g=(1.4, AMBER))
e("whisper", "राज़ की बात", "story", "scan", r="mouth", mouth_w=.09, mouth_open=.04, mouth_round=.8, mouth_smile=.1, look_x=.9, lid_up=28, lid_low=-36, low_arch=0, brow_h=.35, body_lean=8, head_turn=-14, head_tilt=-8, coat=0., g=(.5, AMBER))
e("shh", "चुप!", "story", "breathe", r="shh", mouth_w=.055, mouth_open=.022, mouth_round=1., mouth_smile=0., brow_ang=.35, brow_h=.1, lid_up=40, eye_size=1.04, body_lean=5, head_nod=4, g=(.4, AMBER))
e("warning", "सावधान", "story", "breathe", r="stop", mouth_w=.13, mouth_open=.09, mouth_smile=-.35, mouth_top=.35, teeth_up=.5, jaw=.3, brow_ang=.6, brow_h=.15, lid_up=54, head_nod=3, body_lean=-2, g=(1.5, RED))
e("salute", "सलाम", "story", "breathe", r="salute", mouth_w=.13, mouth_smile=.35, brow_ang=.3, brow_h=.1, head_nod=-4, body_lean=-3, ant_up=1.1)
e("one", "एक", "story", "talk", r="count1", mouth_w=.13, mouth_open=.05, mouth_smile=.5, mouth_top=.2, teeth_up=.4, brow_h=.4, head_tilt=-4)
e("two", "दो", "story", "talk", r="count2", mouth_w=.13, mouth_open=.05, mouth_smile=.5, mouth_top=.2, teeth_up=.4, brow_h=.4, head_tilt=-4)
e("three", "तीन", "story", "talk", r="count3", mouth_w=.13, mouth_open=.05, mouth_smile=.5, mouth_top=.2, teeth_up=.4, brow_h=.4, head_tilt=-4)
# --- surprise and fear
e("surprised", "हैरान", "fear", "breathe", l="gasp", mouth_w=.085, mouth_open=.13, mouth_round=1., mouth_smile=0., mouth_top=.4, jaw=.5, brow_h=1.2, eye_size=1.14, lid_up=70, lid_low=-68, iris=.56, pupil=.22, ant_up=1.25, coat=.4, head_nod=-5, g=(1.5, WHITE))
e("shocked", "सदमा", "fear", "tremble", l="cheek", r="cheek", mouth_w=.105, mouth_open=.21, mouth_round=1., mouth_smile=0., mouth_top=.35, jaw=1., brow_h=1.35, brow_ang=-.4, eye_size=1.20, lid_up=74, lid_low=-72, iris=.46, pupil=.15, ant_up=1.3, ant_out=.8, pale=.45, coat=.6, blush=0., g=(1.9, WHITE))
e("awe", "विस्मय", "fear", "breathe", mouth_w=.10, mouth_open=.10, mouth_round=.9, mouth_smile=.35, mouth_top=.3, jaw=.4, look_z=.8, brow_h=1.1, brow_ang=-.3, eye_size=1.14, pupil=.38, iris=.66, spark=1.5, lid_up=70, head_nod=-14, ant_up=.8, wings=.6, g=(1.3, WHITE))
e("nervous", "घबराहट", "fear", "tremble", l="rub", r="rub", mouth_w=.17, mouth_open=.075, mouth_smile=.1, mouth_top=.5, mouth_wave=.4, teeth_up=.6, teeth_low=.6, tooth_lines=.7, look_x=.75, brow_ang=-.9, brow_h=.4, sweat=1., pupil=.20, iris=.54, head_z=-.03, ant_out=.85, ant_up=.45, pale=.2, g=(.7, AMBER))
e("worried", "चिंता", "fear", "sway", l="rub", r="rub", mouth_w=.12, mouth_smile=-.6, brow_ang=-1., brow_h=.45, lid_tilt=10, lid_up=46, head_nod=5, head_tilt=-5, ant_up=.35, blush=.1, g=(.65, AMBER))
e("scared", "डर", "fear", "tremble", l="hug_top", r="hug_low", mouth_w=.15, mouth_open=.09, mouth_smile=-.5, mouth_top=.45, mouth_wave=.6, teeth_up=.7, teeth_low=.6, tooth_lines=.8, eye_size=1.16, iris=.46, pupil=.14, lid_up=70, lid_low=-62, brow_ang=-1.1, brow_h=.9, pale=.6, sweat=1., head_z=-.05, coat=-.05, ant_up=.1, ant_out=.35, ant_curl=.9, blush=0., look_x=-.6, g=(.55, BLUE))
e("terrified", "दहशत", "fear", "tremble_hard", l="hold_head", r="hold_head", mouth_w=.15, mouth_open=.23, mouth_round=.7, mouth_smile=-.4, mouth_top=.4, teeth_up=.6, jaw=1., eye_size=1.24, iris=.36, pupil=.10, lid_up=78, lid_low=-76, brow_ang=-1.2, brow_h=1.3, pale=.9, sweat=1., ant_up=1.35, ant_out=1., wings=.8, coat=.8, blush=0., head_nod=-8, body_lean=-8, g=(.35, BLUE))
e("creeped", "सिहरन", "fear", "tremble", l="hug_top", r="hug_low", mouth_w=.12, mouth_smile=-.5, mouth_wave=.9, look_x=.95, lid_up=56, iris=.50, pupil=.17, brow_ang=-.8, brow_skew=.5, brow_h=.6, head_turn=-12, head_z=-.04, pale=.4, ant_curl=1.2, ant_up=.9, blush=0., g=(.45, BLUE))
e("hiding", "छिपना", "fear", "tremble", l="face", r="mouth", mouth_w=.10, mouth_smile=-.4, eye_size=1.1, iris=.48, pupil=.16, brow_ang=-1., brow_h=.8, head_nod=8, head_z=-.06, body_z=-.05, body_squash=-.08, ant_up=-.1, ant_out=.6, pale=.5, coat=-.05, blush=0., g=(.2, BLUE))
# --- sad and tired
e("sad", "उदास", "sad", "breathe", l="droop", r="droop", mouth_w=.13, mouth_smile=-.9, brow_ang=-1.1, brow_h=.3, lid_up=28, lid_tilt=16, lid_arch=20, look_z=-.5, head_nod=10, head_tilt=5, ant_up=-.25, ant_out=.75, body_lean=4, blush=.1, g=(.35, BLUE))
e("crying", "रोना", "sad", "sob", l="eye_wipe", mouth_w=.17, mouth_open=.13, mouth_smile=-.9, mouth_top=.45, teeth_up=.4, jaw=.4, brow_ang=-1.3, brow_h=.5, lid_up=0, lid_arch=30, lid_tilt=10, lid_low=-12, low_arch=22, tear=1.25, head_nod=4, ant_up=-.5, ant_out=.8, blush=.6, g=(.35, BLUE))
e("heartbroken", "टूटा दिल", "sad", "sob", l="heart", r="heart", mouth_w=.12, mouth_smile=-1.1, mouth_wave=.6, brow_ang=-1.3, brow_h=.5, lid_up=30, lid_tilt=18, pupil=.36, spark=1.5, tear=.9, head_nod=8, head_tilt=-9, ant_up=-.5, ant_out=.6, g=(.25, BLUE))
e("disappointed", "निराश", "sad", "breathe", l="droop", r="droop", mouth_w=.13, mouth_smile=-.55, mouth_skew=-.4, brow_ang=-.6, brow_h=-.1, lid_up=16, lid_arch=14, look_x=-.6, look_z=-.5, head_turn=-10, head_nod=8, ant_up=.0, ant_out=.8, body_lean=3, g=(.5, AMBER))
e("tired", "थका", "sad", "breathe", l="droop", r="droop", mouth_w=.10, mouth_open=.03, mouth_round=.7, mouth_smile=-.35, brow_ang=-.5, brow_h=-.15, lid_up=4, lid_arch=14, lid_low=-44, head_nod=12, head_tilt=8, body_lean=6, ant_up=-.3, ant_out=.9, body_squash=-.04, blush=.05, g=(.4, AMBER))
e("sleeping", "नींद", "sad", "sleep", l="droop", r="droop", mouth_w=.055, mouth_open=.035, mouth_round=1., mouth_smile=0., blink=1., brow_ang=-.4, brow_h=.05, head_nod=16, head_tilt=12, ant_up=-.55, ant_out=.75, body_lean=4, g=(.22, AMBER))
e("bored", "बोर", "sad", "breathe", r="cheek", mouth_w=.12, mouth_smile=-.25, mouth_skew=-.5, lid_up=6, lid_arch=6, brow_h=-.2, brow_ang=-.1, brow_curve=.1, look_x=.6, look_z=.2, head_tilt=-12, ant_up=.15, ant_out=.9, g=(.55, AMBER))
e("pain", "दर्द", "sad", "tremble", l="hold_head", r="heart", mouth_w=.16, mouth_open=.07, mouth_smile=-.35, mouth_top=.5, teeth_up=.8, teeth_low=.8, tooth_lines=1., lid_up=2, lid_arch=12, lid_tilt=-14, lid_low=-12, low_arch=8, brow_ang=.9, brow_h=-.25, brow_in=.6, head_tilt=9, sweat=1., ant_curl=1.3, ant_up=.3, g=(.6, RED))
e("dizzy", "चक्कर", "sad", "dizzy", l="open_low", r="hold_head", mouth_w=.12, mouth_open=.05, mouth_wave=1., mouth_smile=-.1, cross=.8, pupil=.16, iris=.52, lid_up=36, brow_ang=-.5, brow_skew=.6, head_tilt=12, body_side=5, ant_out=1., ant_curl=1.4, ant_skew=.4, g=(.7, GREEN))
# --- anger, mischief and the uncanny
e("annoyed", "चिढ़", "dark", "breathe", l="fold_top", r="fold_low", mouth_w=.12, mouth_smile=-.45, mouth_skew=-.5, lid_up=14, lid_arch=2, lid_tilt=-8, brow_ang=.7, brow_h=-.3, brow_in=.3, head_turn=8, look_x=-.5, ant_up=.5, g=(.9, RED))
e("angry", "गुस्सा", "dark", "tremble_soft", l="fist_low", r="fist_low", mouth_w=.17, mouth_open=.07, mouth_smile=-.55, mouth_top=.5, teeth_up=.8, teeth_low=.8, tooth_lines=1., brow_ang=1.25, brow_h=-.35, brow_in=.7, lid_up=26, lid_arch=8, lid_tilt=-20, lid_low=-36, low_arch=0, pupil=.20, head_nod=7, body_lean=4, ant_up=1., ant_curl=-.2, ant_out=.8, blush=.55, g=(1.5, RED))
e("furious", "आग-बबूला", "dark", "tremble_hard", l="fist_up", r="fist_up", mouth_w=.20, mouth_open=.20, mouth_smile=-.45, mouth_top=.4, teeth_up=.9, teeth_low=.7, tooth_lines=.7, jaw=.8, brow_ang=1.5, brow_h=-.2, brow_in=1., lid_up=34, lid_arch=6, lid_tilt=-24, lid_low=-44, eye_size=1.08, iris=.50, pupil=.14, head_nod=-3, body_lean=5, ant_up=1.2, ant_curl=-.4, ant_out=1.1, wings=1., coat=.9, blush=1., g=(2.3, RED))
e("disgusted", "घिन", "dark", "breathe", r="stop", mouth_w=.14, mouth_open=.05, mouth_smile=-.7, mouth_skew=.9, mouth_top=.6, teeth_up=.5, tongue=1., tongue_out=.5, lid_up=16, lid_arch=8, lid_low=-22, low_arch=8, brow_ang=.5, brow_skew=.7, brow_h=-.1, head_turn=14, head_nod=-5, look_x=-.8, ant_up=.3, ant_out=1., g=(.8, GREEN))
e("embarrassed", "शर्म", "dark", "sway", r="face", mouth_w=.13, mouth_smile=.25, mouth_wave=.7, lid_up=10, lid_arch=24, look_x=.6, look_z=-.5, brow_ang=-.8, brow_h=.3, blush=1.2, head_nod=9, head_tilt=-7, ant_up=.1, ant_curl=1., g=(.9, PINK))
e("facepalm", "माथा पीटना", "dark", "breathe", r="face", l="hip", mouth_w=.13, mouth_smile=-.55, blink=1., brow_ang=.2, brow_h=-.2, head_nod=13, ant_up=.0, ant_out=.9, g=(.6, AMBER))
e("smug", "होशियारी", "dark", "breathe", l="fold_top", r="fold_low", mouth_w=.15, mouth_smile=.6, mouth_skew=1.1, lid_up=12, lid_arch=8, lid_low=-34, low_arch=0, brow_skew=.9, brow_h=.05, brow_ang=.2, head_nod=-7, head_tilt=5, cheek=.4, ant_up=.9)
e("sneaky", "चालाकी", "dark", "scan", l="rub", r="rub", mouth_w=.18, mouth_open=.035, mouth_smile=.95, mouth_top=.4, teeth_up=.7, tooth_lines=.5, lid_up=14, lid_arch=4, lid_tilt=-14, lid_low=-28, low_arch=4, brow_ang=.95, brow_h=-.1, head_nod=9, body_lean=6, look_x=.7, ant_curl=1., g=(.6, GREEN))
e("evil_grin", "शैतानी हँसी", "dark", "laugh", l="claw", r="claw", mouth_w=.23, mouth_open=.12, mouth_smile=1.05, mouth_top=.25, teeth_up=.9, teeth_low=.7, tooth_lines=1., jaw=.35, lid_up=22, lid_arch=2, lid_tilt=-22, lid_low=-34, low_arch=2, pupil=.12, iris=.48, brow_ang=1.4, brow_h=.05, brow_in=.7, head_nod=11, ant_curl=-.5, ant_out=1.1, coat=.7, g=(1.7, RED))
e("possessed", "भूत सवार", "dark", "float", l="claw", r="claw", mouth_w=.10, mouth_open=.17, mouth_round=1., mouth_smile=-.2, mouth_top=.35, jaw=.9, look_z=1.9, pupil=.05, iris=.40, spark=0., lid_up=66, brow_h=.7, brow_ang=-.5, head_tilt=17, head_nod=-6, pale=1., root_z=.08, wings=.9, coat=.9, ant_up=1.2, ant_out=.95, blush=0., g=(1.9, VIOLET))
e("ghost_story", "डरावनी कहानी", "dark", "sway", l="claw", r="claw", mouth_w=.13, mouth_open=.08, mouth_smile=.25, mouth_top=.25, teeth_up=.4, jaw=.3, lid_up=40, lid_tilt=-8, eye_size=1.08, iris=.52, pupil=.18, brow_ang=.6, brow_h=.4, brow_skew=.5, head_nod=8, body_lean=9, ant_curl=.9, coat=.4, g=(1.3, AMBER))

# --- speech mouths (Hindi and English sounds), laid over any emotion
V = {
 "rest": dict(mouth_open=0., jaw=0.),
 "A_आ":  dict(mouth_open=.16, mouth_w=.135, mouth_top=.22, mouth_round=.6, jaw=.7, teeth_up=.4),
 "a_अ":  dict(mouth_open=.09, mouth_w=.125, mouth_top=.25, mouth_round=.5, jaw=.4, teeth_up=.4),
 "i_ई":  dict(mouth_open=.055, mouth_w=.18, mouth_top=.35, mouth_round=0., jaw=.12, teeth_up=.7, teeth_low=.5),
 "e_ए":  dict(mouth_open=.085, mouth_w=.165, mouth_top=.25, mouth_round=.2, jaw=.28, teeth_up=.6),
 "u_ऊ":  dict(mouth_open=.05, mouth_w=.055, mouth_top=.5, mouth_round=1., jaw=.18, teeth_up=0.),
 "o_ओ":  dict(mouth_open=.10, mouth_w=.080, mouth_top=.42, mouth_round=1., jaw=.42, teeth_up=0.),
 "m_प_ब_म": dict(mouth_open=0., mouth_w=.115, mouth_smile=.12, jaw=0.),
 "f_फ_व": dict(mouth_open=.035, mouth_w=.125, mouth_top=.15, jaw=.08, teeth_up=.75, tongue=.2),
 "l_ल_न_त": dict(mouth_open=.075, mouth_w=.125, mouth_top=.3, jaw=.22, teeth_up=.45, tongue=1.25),
 "s_स_ज": dict(mouth_open=.045, mouth_w=.145, mouth_top=.45, jaw=.05, teeth_up=.8, teeth_low=.7, tooth_lines=.35),
 "ch_च_श": dict(mouth_open=.06, mouth_w=.095, mouth_top=.5, mouth_round=.7, jaw=.12, teeth_up=.7, teeth_low=.6, tooth_lines=.35),
 "r_र_ड़": dict(mouth_open=.065, mouth_w=.105, mouth_top=.35, mouth_round=.6, jaw=.2, teeth_up=.3, tongue=.9),
 "k_क_ग_ह": dict(mouth_open=.075, mouth_w=.135, mouth_top=.3, mouth_round=.3, jaw=.25, teeth_up=.45, tongue=.7),
}
