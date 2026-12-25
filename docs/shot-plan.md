# Shot plan format (version 1)

The director writes one shot plan per video as JSON (`ugc plan-shots script.yaml --out plan.json`).
It says, for every shot, which tool makes the picture, what is layered on top, how the camera moves
and when, how the shot hands over to the next one, which technique it shows, who in the crew made
it and why. `ugc render-shots plan.json` renders it. Anything that reads or edits plans (the browser
interface, another agent, you by hand) can rely on this page and on
[`shot-plan.schema.json`](shot-plan.schema.json), which the tests keep in step with the code.

## Top level
| field | type | meaning |
|---|---|---|
| `version` | string | `"1"` |
| `title` | string | the video's title |
| `genre` | `explainer`, `technique`, `story`, `music` | explainers and technique videos show technique and step cards (rule Q36); stories and music videos never do |
| `width`, `height`, `fps` | int | output size, 1080 x 1920 at 30 by default |
| `music` | path or null | your own or free-licensed track (rule Q17) |
| `bpm`, `beats` | number, list of seconds | the beat grid the cuts snap to (rule Q6) |
| `shots` | list | the shots in order; each starts where the last one ends |
| `notes` | list of strings | fallbacks and other things the director wants you to know |

## A shot
| field | type | meaning |
|---|---|---|
| `index` | int | 0-based position |
| `beat` | int or null | which beat of the directed script it shows |
| `start`, `end` | seconds | where it sits on the timeline |
| `layers` | list | exactly one `base` layer, then any `overlay` / `foreground` layers |
| `camera` | object | the move, see below |
| `transition` | `cut`, `wipe`, `light_sweep`, `whip`, `fade` | how it hands over to the next shot |
| `transition_sec` | seconds | length of that transition; it is centred on the cut |
| `technique`, `technique_note` | strings | the precise name and one plain line, shown on a card (rule Q36) |
| `step` | `"02/05"` or `""` | a step card with a segmented bar (reel 22) |
| `worker` | string | crew member that made the asset: `opus`, `sonnet`, `haiku`, `gemini`, `chatgpt` |
| `reason` | string | why the director chose this tool and move |
| `fallback_from` | string | the tool it asked for when that one can't run on this machine |

## A layer
| field | type | meaning |
|---|---|---|
| `tool` | string | one of the tools below |
| `role` | `base`, `overlay`, `foreground` | the base fills the frame; the others sit on top |
| `text` | string | words for a card, or the subject of a picture |
| `prompt` | string | picture or clip prompt, with named looks (rule Q35) |
| `source` | path | a file used as is: footage, a screen recording, your picture |
| `motion` | object | a Three.js or Manim scene (see the README's motion section) |
| `stage` | object | a 3D set or the mascot: `set`, `character` ("" for nobody), `emotion`, `emotion_to`, `light`, `light_to`, `change_at` (0 to 1, when both change), `camera`, `framing`, `amount`, `turn`, `place`. See [3d-sets.md](3d-sets.md) |
| `box` | [x, y, width] | where an overlay sits, as shares of the frame |
| `key_background` | bool | drop a motion scene's flat background so it sits on the picture |
| `depth` | number | parallax: how much faster than the base the layer travels |

## Camera
| field | values | meaning |
|---|---|---|
| `move` | `static`, `push_in`, `pull_out`, `pan_left`, `pan_right`, `tilt_up`, `tilt_down`, `orbit`, `parallax`, `handheld` | the move |
| `strength` | 0 to 0.6 | zoom or travel as a share of the frame |
| `ease` | `linear`, `ease_in`, `ease_out`, `ease_in_out` | the speed curve |
| `start`, `end` | 0 to 1 | when in the shot the move starts and settles |
| `shake_px` | 0 to 40 | handheld amplitude, in pixels at 1080 wide |

Every move renders: ffmpeg zooms and crops each frame along the eased curve (`director/camera.py`).
Three.js scenes also move their own 3D camera, so the director adds only a gentle push on top.
Parallax moves the base slowly and the overlays faster, so a flat picture gets depth. Picture layers
in front (`role: foreground`) get the same move, stronger by their `depth`, so they travel and grow
faster than the layer behind. Words and keyed numbers over a picture sit on a dark plate.

In a `blender` layer the set's own camera does the move (`stage.camera`, which also has `snap_zoom`,
`vertigo` and `rise`), so ffmpeg adds none. `camera.move` holds the nearest move from the table.

## Tools
| tool | what it makes | cost | needs |
|---|---|---|---|
| `card` | a designed title card | free | ffmpeg |
| `three` | a 3D scene drawn in code | free | Node.js + `npm install` in `src/ugc/motion/js` |
| `blender` | a 3D room with the mascot acting in it | free | Blender 4.0 or newer |
| `mascot` | the mascot in front of a picture; only as an `overlay` | free | the mascot pack or Blender |
| `manim` | numbers, charts, step diagrams | free | `pip install -e '.[motion]'` |
| `picture` | your own picture, or a folder of pictures used as layers back to front | free | a file or folder |
| `speaker`, `screen` | your footage, cut at the shot's time | free | a file |
| `gemini_image` | a Gemini picture | paid | `GEMINI_API_KEY` or Google sign-in |
| `openai_image` | an OpenAI picture | paid | `OPENAI_API_KEY` |
| `omni_clip` | a generated clip (Gemini Omni Flash) | paid | `GEMINI_API_KEY` or Google sign-in |
| `antigravity_image` | a Gemini picture through your Google sign-in (Antigravity, no key) | your plan's limits | Gemini connected (Tools in the app) |
| `codex_image` | a picture through your ChatGPT sign-in (Codex, no key) | your plan's Codex limits | ChatGPT connected (Tools in the app) |

A tool that can't run here is swapped for the next one in its fallback chain, ending at `card`, and
the swap is written to `notes` and `fallback_from`. `ugc crew-status` lists what is ready.
