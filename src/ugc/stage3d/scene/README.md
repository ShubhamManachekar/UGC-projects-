# What runs inside Blender

Blender's own Python runs `worker.py` with one job file. Nothing here imports the rest of the
project, so these files need only what Blender ships with (`bpy`, `numpy`).

- `worker.py`: reads the job, builds the scene, renders the frames that are missing.
- `camera.py`: the camera moves.
- `kit.py`: what a set is made with. Start here to add one, see `docs/3d-sets.md`.
- `sets/`: one file for each set. A new file here shows up in the app by itself.
- `rig/`: the mascot, its emotions and the light looks, copied from the channel's mascot folder.
  Own design, made from code: no outside models, pictures or fonts.
