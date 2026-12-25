# How the code is laid out

The repo has two ways to make a reel. They share config, safety, the provider registry and the
quality rules.

**Trend pipeline** (`ugc run`): finds a trend, writes a short script, generates a persona image,
voice and clips through paid providers, assembles them and publishes or exports.

```
trends/ ─▶ scripts/ ─▶ assets/{images,tts,video} ─▶ assembly/ ─▶ publish/
                 (pipeline.py runs the stages; store.py keeps each item's state)
```

**Director pipeline** (`ugc direct`, `ugc edit`, `ugc crew`, `ugc lyric-video`): studies reference
reels, writes and reviews a directed script, edits your own footage locally with ffmpeg, adds
pictures, sound and captions, checks the result against the house rules and exports an OpenFilm
project.

```
direction/ ─▶ studio/ (Opus director, Sonnet workers, inspectors)
     │              │
     ▼              ▼
visuals/ (+ motion/) ─▶ editor/ ─▶ out/<name>/final.mp4 + openfilm/ + caption files
                     │
                 quality/  (rules every agent reads; checks code can measure)
```

## Packages

| Path | What lives there |
| --- | --- |
| `cli.py` | Every `ugc` command. Thin: each command calls into a package below. |
| `app/` | The app in your browser and the plain commands (`ugc app`, `new`, `next`, `videos`, `status`). It keeps each video in a folder, runs the other packages one step at a time in a child process, and holds no video logic of its own. See `docs/app.md`. |
| `config.py`, `config/` | Channels, persona, policies and provider settings (YAML). |
| `safety.py` | SFW policy checks on prompts, scripts and publishing. Run before anything is made. |
| `registry.py` | Name → provider lookup; provider modules register themselves on import. |
| `auth.py` | Sign-in for each provider: API keys by default, OAuth only where the provider allows it. |
| `utils.py` | Download, polling, per-item folders, JSON out of a model reply. |
| `models.py`, `store.py` | Trend-pipeline items and their saved state. |
| `trends/` | Trend sources (YouTube, Google Trends). |
| `scripts/` | The trend pipeline's short script writer. |
| `assets/` | Paid generators: images (Gemini, OpenAI, Flux), voice (ElevenLabs), video (Gemini Omni, Kling, HeyGen). |
| `assembly/` | The trend pipeline's ffmpeg assembler. |
| `publish/` | Instagram Graph, YouTube Data API and file export. |
| `direction/` | Directed-script models, reference-reel breakdown, writer, reviewer, script gate (`validate.py`), AI-tell check (`humanize.py`). |
| `studio/` | The crew: Claude client (`llm.py`), role prompts (`roles.py`), frame and audio inspectors (`inspect.py`), the director loop (`crew.py`). |
| `visuals/` | Pictures and clips for an edit: free local cards, or Gemini and OpenAI when configured. |
| `motion/` | Scenes drawn in code: `three.py` + `js/three_scene.mjs` (Three.js 3D, no browser), `manim_scenes.py` (numbers, charts, step diagrams). A beat with `visual: motion` gets one in b-roll. |
| `stage3d/` | 3D sets with the mascot, rendered by Blender in its own process, and the mascot laid over a picture. `scene/` runs inside Blender and imports nothing else from here. See `docs/3d-sets.md`. |
| `editor/` | Local editing: `media.py` (ffmpeg and ffprobe helpers), `layout.py` (frame size, panel geometry, colours), `fonts.py` (finding a font), `timeline.py`, `captions.py`, `overlays.py` (panel, titles and progress bar drawn over the video), `render.py` (jump cuts and the final ffmpeg command), `sfx.py`, `beats.py`, `lyric_video.py`, `openfilm_export.py`, `package.py` (post files). `edit()` in `__init__.py` ties them together. |
| `director/` | The shot plan (`plan.py`, JSON, docs/shot-plan.md), the tool list with availability and fallbacks (`tools.py`), camera moves as ffmpeg filters (`camera.py`), the rule-based director (`planner.py`), beat snapping (`beatsync.py`), the renderer with layers, technique cards and transitions (`render.py`), the crew on sign-ins (`crew.py`) and the lead's pass (`lead.py`). |
| `quality/` | `rules.py` holds the rule list and the text given to agents and docs; `checks.py` measures the measured rules. `docs/quality-rules.md` is generated from it. |

## Conventions

- Anything paid is off until configured in `config/providers.yaml` and signed in.
- ffmpeg runs through `editor/media.run_ffmpeg` so failures show the end of ffmpeg's own error.
- A path inside an ffmpeg filter breaks on Windows (the drive colon): copy the file into the work
  folder, use its bare name and pass `cwd=`.
- JSON from a model reply goes through `utils.parse_json`.
- Provider modules register on import; importing `ugc.assets` or `ugc.publish` is enough.
- Tests run offline: `pytest -q`. Tests that need ffmpeg skip without it.
