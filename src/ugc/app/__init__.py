"""The local app: a browser interface and a plain command line over the existing `ugc` packages.

Nothing here writes scripts, draws pictures or renders video by itself. `worker.py` calls the
same functions the other commands call; the rest of this package keeps track of each video,
says what a step costs before it runs, and turns results and errors into plain words.

    ugc app        open it in your browser (this computer only, 127.0.0.1)

See docs/app.md.
"""
