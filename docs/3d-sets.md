# 3D sets and the mascot

A shot can be a real 3D room with the channel's mascot acting in it. Blender renders it on your own
PC, for free. You pick plain things: where it happens, who is there, how they feel and what that
turns into, the light, the camera move and how close. The director picks all of it by itself from
the words, and you can change any of it in the app's Shots step.

![Choices for a 3D shot in the Shots step](app/stage.png)

## What you need

| | Needed for | How |
| --- | --- | --- |
| Blender 4.0 or newer | 3D sets | Windows: `winget install -e --id BlenderFoundation.Blender`. Mac: `brew install --cask blender`. Linux: `sudo snap install blender --classic`. Or the installer from blender.org. |
| The mascot pack (a zip) | the mascot in front of a picture, without Blender | Tools, **Add the pack** in the app, or `ugc stage pack FILE.zip` |

The app finds Blender by itself. If yours is somewhere unusual, put its full path in
`config/providers.yaml` under `stage3d.blender`. Without Blender the director uses the free tools it
used before, and says so. `ugc stage` tells you what is ready.

## Look first, render once

1. **Quick look**: one small picture, some seconds.
2. **Moving preview**: the whole shot, small and jumpy, to judge the timing.
3. **Render the real one**, or just make the video, which renders every shot that isn't done.

Each button shows how long it takes on this PC. That number comes from frames this PC has already
rendered, so it says "not measured yet" until the first look. You can stop at any time. Finished
frames are kept, and the next start carries on from there. A shot you didn't change is never
rendered twice.

Measured on a 4-core processor with no graphics card:

| | Size | Time |
| --- | --- | --- |
| Quick look | 360 x 640 | 5 to 10 seconds |
| Moving preview of 3 seconds | 270 x 480, 10 pictures a second | about 1 minute |
| Real render, `fast` | 540 x 960, sharpened to full size | 8 to 11 seconds a frame, so 12 to 16 minutes for 3 seconds |
| Real render, `good` | 720 x 1280, sharpened to full size | about 25 seconds a frame |

`auto` picks `good` when Blender finds a graphics card and `fast` when it doesn't. A graphics card is
much quicker, but nobody has measured one with this project yet. Big frames are rendered in pieces
so that a card with 4 GB has room, and when a card runs out of memory anyway the processor carries
on by itself.

## The mascot in front of a picture

This is the light route. The mascot's ready-made transparent pictures are lit again to match and
laid over your picture, a screen recording or an AI picture. It takes seconds and needs no Blender
once the pack is there. In the Shots step, pick a place under "Jugnu in front of the picture".

## Add a set

Add one file to `src/ugc/stage3d/scene/sets/`. It shows up in the app, the command line and the
director by itself. Copy `corridor.py` and change it:

```python
"""A railway platform at night."""
from kit import Stage, box, lamp, plaster

INFO = {
    "name": "Railway platform",                       # what the app calls it
    "about": "An empty platform with one lamp and a bench.",
    "words": ["platform", "स्टेशन"],                    # words in a script that point here
    "light": "lamp",                                  # its own light look
    "without": ["golden"],                            # looks that make no sense here
    "room": {"near": 3.0, "far": 7.0, "side": 1.4, "swing": 16.0, "high": 3.0, "lens": 36.0},
    "look_at": (0.0, 3.0, 1.9),                       # where the camera looks when nobody is there
    "tall": 4.5,
}


def build():
    wall = plaster("wall", "#5B6B62", "#3E4A45")
    box("back", (8, .2, 5), (0, 4, 2.5), wall)
    box("floor", (8, 14, .1), (0, 0, -.05), wall)
    bulb = lamp("bulb", (1.2, .5, 3.6), 300)
    return Stage(lamps=bulb)                          # also outside=... and tick=..., see kit.py
```

- The mascot stands at (0, 0, 0), about 2.3 units tall with its feelers, facing the camera at negative y.
- `room` says how far the camera may go: `near` and `far` from the mascot, `side` to each side,
  `swing` in degrees for an orbit, `high` for its highest point.
- `kit.py` has the parts: walls, cloth, lamps that dim, light in the air, dust, rain, a night window.
- Make everything from code, so there is no licence to check. Put no words in a set: Hindi and every
  other text belongs to the edit, where it stays sharp and can be changed.
- Then run `ugc stage check platform`. It tries all camera moves and says when something stands
  between the lens and the mascot. `ugc stage look --set platform` shows it.

## Change the mascot

The channel's mascot is `stage3d.mascot` in `config/providers.yaml`: `jugnu`, `mitti` or `siyar`. All
three share the same controls, so every emotion, light look and set works with each of them. For
another design, add its style to `scene/rig/mascot.py` and one line to `CHARACTERS` in `catalog.py`.

A pack belongs to one mascot. With Blender installed, missing pictures are drawn the first time they
are needed. `ugc stage make-pack` turns the big PNG zips of a new mascot into one small pack.

## How it works

`ugc.stage3d` writes a small job file and starts Blender with `scene/worker.py`. The worker builds the
set and the mascot from code and renders the frames that are missing. ffmpeg then brings them to
full size, sharpens them a little and adds glow, darker corners and grain.

| File | What it does |
| --- | --- |
| `stage3d/models.py` | One scene: the choices, checked against what exists. |
| `stage3d/catalog.py` | Everything you can pick, and the Hindi and English words that point to it. |
| `stage3d/blender.py` | Finds Blender and runs one job. |
| `stage3d/render.py` | Sizes, what is already rendered, how long the rest takes. |
| `stage3d/cutout.py` | The mascot pack and the mascot over a picture. |
| `stage3d/scene/` | What runs inside Blender: sets, camera, light, the mascot. |
| `director/stage_pick.py` | How the director picks a scene for a beat. |
| `app/stage.py` | The choices, looks and previews in the Shots step. |

Finished clips are in `content/stage3d/`. The oldest go when they pass 4 GB. The whole folder can be
deleted; everything in it can be made again.
