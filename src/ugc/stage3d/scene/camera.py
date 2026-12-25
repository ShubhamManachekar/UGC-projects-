"""Camera moves inside a set. Each one is a path for the camera, a point to look at and a lens.

`frame(move, u, t, ...)` answers for one moment: u runs 0 to 1 over the shot, t is in seconds.
The room of the set (`near`, `far`, `side`, `low`, `high`) keeps the camera inside its walls.
"""
import math

import numpy as np
import studio as st

# framing -> (how much height the frame shows, what height it looks at, where the turn is seen best)
FRAMING = {"wide": (4.7, 1.25), "medium": (2.65, 1.52), "close": (1.75, 1.62)}
ROOM = {"near": 3.0, "far": 7.4, "side": 2.2, "swing": 30.0, "low": .35, "high": 2.6, "lens": 40.0}
SENSOR = 24.0


def smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def snap(u, at, dur):
    """0 to 1 in a fast hit with a small overshoot."""
    x = min(max((u - at) / dur, 0.0), 1.0)
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def path(move, u, tall, aim, room, amount=1.0):
    """(degrees around the subject, camera height, sideways travel, frame height, aim height, aim sideways,
    distance or None). None means: the distance that fits the lens."""
    k = smooth(u)
    deg, high, side, look, look_side, dist = 0.0, 1.55, 0.0, aim, 0.0, None
    a = amount
    if move == "push_in":
        tall *= 1 + .42 * a * (1 - k)
        deg = -5 * a * (1 - k)
    elif move == "pull_out":
        tall *= 1 + .50 * a * k
        deg = 5 * a * k
    elif move in ("pan_left", "pan_right"):
        way = -1 if move == "pan_left" else 1
        side = way * .42 * a * tall * (k - .5)
        look_side = side * .55
    elif move == "tilt_up":
        look = aim - .75 * a * (1 - k)
    elif move == "tilt_down":
        look = aim + .95 * a * (1 - k)
    elif move == "orbit":
        deg = room["swing"] * min(a, 1.3) * (2 * k - 1)
    elif move == "parallax":
        side = .75 * a * (k - .5) * tall
    elif move == "snap_zoom":
        tall *= 1.5 - .5 * snap(u, .32, .10)
    elif move == "vertigo":
        dist = room["near"] + (room["far"] - room["near"]) * k
    elif move == "rise":
        high = room["low"] + (min(room["high"], 2.1) - room["low"]) * k
        look = aim - .30 * (1 - k)
    return deg, high, side, tall, look, look_side, dist


def frame(move, u, t, *, framing="wide", room=None, at=(0.0, 0.0, 0.0), amount=1.0, tall=None, aim=None):
    """(camera position, look-at point, lens in mm)"""
    room = {**ROOM, **(room or {})}
    base_tall, base_aim = FRAMING[framing]
    deg, high, side, show, look, look_side, dist = path(
        move, u, tall or base_tall, base_aim if aim is None else aim, room, amount)
    if dist is None:
        dist = room["lens"] * show / SENSOR
    dist = min(max(dist, room["near"]), room["far"])
    lens = SENSOR * dist / show
    a = math.radians(min(max(deg, -room["swing"]), room["swing"]))
    side = min(max(side, -room["side"]), room["side"])
    loc = np.array([at[0] + dist * math.sin(a) + side, at[1] - dist * math.cos(a),
                    at[2] + min(max(high, room["low"]), room["high"])])
    target = np.array([at[0] + look_side, at[1], at[2] + look])
    jitter = {"handheld": 1.5, "static": .12}.get(move, .3)
    n = [math.sin(t * p) + .6 * math.sin(t * q + 1.3) for p, q in ((2.1, 5.3), (2.7, 6.1), (1.7, 4.1), (2.3, 5.7))]
    loc += np.array([n[0], 0, n[1]]) * .010 * jitter * amount
    target += np.array([n[2], 0, n[3]]) * .012 * jitter * amount
    return loc, target, lens


def put(cam, loc, target, lens, *, focus, fstop):
    cam.location = tuple(loc)
    st.aim(cam, tuple(target))
    cam.data.lens = lens
    cam.data.dof.use_dof = fstop > 0
    if fstop > 0:
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.focus_distance = float(focus)
