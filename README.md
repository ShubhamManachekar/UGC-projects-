# UGC Content Automation (SFW)

Automates **trend finding → script writing → realistic persona video → publishing** for three
channels, all running real provider integrations (no mocks):

| Channel | Output | Publisher |
|---|---|---|
| `instagram` | Reels/Stories (dance, comedy, trend) | Instagram Graph API |
| `youtube_shorts` | Shorts (+ auto title/description/tags) | YouTube Data API v3 |
| `ig_membership` | Exclusive SFW cuts for subscribers | Export + posting calendar (manual) |

A consistent, photorealistic **synthetic persona** drives every video — generated with FLUX (+
character LoRA) or Nano Banana, voiced with ElevenLabs, lip-synced with HeyGen, or animated with
Kling/Seedance, then assembled to 1080×1920 with burned-in captions via ffmpeg.

## Safety (non-negotiable)
- **SFW only.** A non-removable floor (`config/policies/_base_sfw.yaml`) blocks explicit
  generation **before any paid API call** and again before publish. Channel policy *profiles* are
  swappable for per-platform strictness, but **none can disable the floor** — there is no NSFW
  switch.
- **Synthetic personas only.** A persona must declare `synthetic_owned: true`; the tool will not
  clone a real person's face/voice.

## Setup
```bash
pip install -e .                 # core
pip install -e '.[captions]'     # + auto-captions (faster-whisper)
cp .env.example .env             # then fill in the keys you have
ffmpeg -version                  # required for assembly (install if missing)
```

## The app: make a video without the commands
**On Windows, without Python or a terminal:** there is an installer. See [docs/windows-app.md](docs/windows-app.md).

```bash
ugc app                          # opens in your browser; on Windows, double-click "UGC studio.bat"
```
It takes a video from idea to finished file in six steps: idea, script, shots, pictures, preview,
finish. It shows what's running, explains what failed, and asks before any step that costs money.
It runs on this computer only. Press **Connect** under Tools to use your own Gemini, ChatGPT or
Claude plan, with no key. On Windows, double-click "Update UGC studio.bat" to get the newest
version and open the app; it stops if you have changes that aren't saved in git. The same steps in a terminal:

```bash
ugc new "3 free tools that replace paid apps"   # start a video (--script words.txt for your own words)
ugc next                                        # do the next step; asks before it spends
ugc videos                                      # your videos and what each one needs
ugc status                                      # what's signed in and installed
```
How it works and what it checks: [docs/app.md](docs/app.md).

## Usage
```bash
ugc doctor                       # which API keys are present
ugc channels                     # list channels
ugc policy instagram             # show resolved SFW policy (floor + profile)
ugc trends instagram             # real trend pull
ugc run instagram --video-mode lipsync     # full pipeline -> content/<id>/final.mp4
ugc run instagram --video-mode motion      # dance/trend animation instead of talking head
ugc review                       # list items pending review
ugc approve <id> --publish       # approve + publish
```

Each stage runs only when its key is set; a missing key raises a clear error (no fake output).
See `config/providers.yaml` to swap providers (e.g. `image: nano_banana`, `motion: seedance`).

## Creative director + video editor (free, local)
Ideas taken from three reference reels: split-screen listicles with a `01/05` counter and
word-highlighted captions, "break down a reel you love" before writing, and a director that
chains specialist steps (script → shots → edit). Everything below runs on your machine with
ffmpeg; only `ugc direct --brief` calls Claude (your existing `ANTHROPIC_API_KEY`).

```bash
ugc analyze-reel ref.mp4 --transcribe        # shots, cuts/min, dead air, LUFS, hook, keyframes
ugc direct instagram --brief "3 free tools that replace paid video apps" \
    --style-ref ref_breakdown/breakdown.json  # beats + shots + on-screen text, self-reviewed
ugc direct instagram --outline examples/free_tools_listicle.yaml   # hand-written, no API call
ugc review-script examples/free_tools_listicle.yaml                # hook / pacing / CTA score
ugc edit raw.mp4 --script examples/free_tools_listicle.yaml --grade golden_hour --music bed.mp3
```

`ugc edit` turns raw talking footage into a 1080×1920 video:
- **Jump cuts:** pauses removed (silencedetect), with padding so words aren't clipped.
- **Templates:** `split_listicle` (top panel: counter, progress squares, headline, label, b-roll
  image/video per beat; speaker below) or `talking_head` (boxed titles over full-frame speaker).
- **Pattern interrupts:** framing alternates with a punch-in on every beat.
- **Captions:** 3 words at a time with the spoken word highlighted. Timed by faster-whisper
  (`pip install -e '.[captions]'`), or from the script when it isn't installed.
- **Look and sound:** grade presets `warm | golden_hour | cool | punchy | cinematic` or any
  `.cube` LUT (speaker only); music ducked under the voice; per-beat sfx files; loudness -14 LUFS.
- **OpenFilm project:** `<out>/openfilm/` holds `film.html` (OpenFilm Protocol 0.1), the panel as
  a page and a word-timed caption track. Jump cuts stay editable as `#t=in,out` clips. Open it in
  OpenFilm Studio (MIT, needs Node 22+ and ffmpeg) to change anything by hand or with a coding
  agent, then render there:
  `npx -y openfilm@latest open <out>/openfilm`

Director mode in the pipeline: set `script.director: true` in `config/providers.yaml` and
`ugc run` saves a reviewed `directed_script.json` next to each item.

Use reference reels you have the right to study; the breakdown measures structure, it doesn't
copy anyone's footage or words. What each of the ten reference reels taught, and where it landed
in the code: [docs/reel-insights.md](docs/reel-insights.md).

## Crew: Opus director, Sonnet workers, blind reviews and inspectors
```bash
ugc crew instagram --brief "3 quick fixes that keep people watching your reels" \
    --footage raw.mp4 --style-ref ref_breakdown/breakdown.json --music bed.mp3
```
1. **Hook and flow planner** (Sonnet): three hooks with different formulas, a beat plan, the open question.
2. **Director's brief** (Opus): picks and sharpens the hook, fixes the flow and length, notes for the writer.
3. **Script writer** (Sonnet), then the free **rule review** and **blind reviewers** (Sonnet, 2-3
   lenses: muted scroller, senior editor, skeptical creator). Reviewers see only the script, never
   the brief or the director's notes, and score hook, clarity, pacing, retention, CTA and loops.
4. **Director decision** (Opus): approve, or send back up to 2 times with concrete notes.
5. **Edit** (free, local), then **measured checks** (size, black/frozen frames, LUFS, true peak,
   clipping, dead air), the **visuals inspector** (contact sheet), one **frame inspector** per
   beat, and the **director's verdict**. One automatic re-render if the director asks for a
   different grade, music volume or template.

Everything lands in `crew_report.json`, including tokens per model and the run's cost. Rough
cost per video at list prices: **about $0.40-0.80** (≈ ₹35-70) with one script revision and one
inspection; a run prints the exact figure. Models, effort and reviewer count are in
`config/providers.yaml -> crew`. Claude Opus 5.6 needs 30-day data retention on your
Anthropic org; under zero data retention set `director_model: claude-opus-5-5`.

## Pictures, clips and sound
- `ugc visuals script.json` (or `ugc edit --broll`) makes one b-roll picture per list beat.
  Provider `auto`: Gemini if signed in, else OpenAI, else a free designed card drawn by ffmpeg.
  Gemini images (`gemini-nano-banana-2.1`) ≈ $0.034 per 1K image; OpenAI GPT Image is token priced.
  Neither has a free tier.
- `ugc visuals --clips` animates each picture with **Gemini Omni Flash** (`gemini-omni-1.1-flash`,
  ≈ $0.10/s at 720p). Google retired the Veo 3.1 previews on Oct 22, 2026. OpenAI shut down its
  Sora video API on Sep 24, 2026, so there is no OpenAI clip option.
- `ugc edit --sound` adds whoosh, pop, ding, impact or tick, synthesized by ffmpeg (free, no
  licences), on each beat's start; a beat's `sfx` can name a sound, a file, or `none`.
- Text and the counter stay below the top 200px, where Instagram and TikTok draw their own bar.

## Lyric music videos
```bash
ugc lyric-video my_track.mp3 --lyrics examples/lyrics_on_the_beat.txt --license own --title "On the beat"
ugc lyric-video cc_track.mp3 --lyrics song.lrc --license cc-by --credit "Song by Artist, CC BY 4.0, link"
```
Beats are found in the track (or pass `--bpm`); each word pops in on a beat over a moving grid that
pulses with the music, and each lyric line gets its own colour. Lyrics are plain lines or LRC
(`[mm:ss.xx] words`). Hindi and other Indian scripts get a font that can draw them. Only music you own,
CC0, public domain or CC BY / BY-SA (with a credit) is accepted; anything else is refused.

## Named looks for pictures
Models do little with "realistic" or "cinematic". Set `visuals.look` in `config/providers.yaml`
(`neon_night`, `golden_hour`, `studio_product`, `paper_craft`, `documentary`) and paid picture and
clip prompts drop those words and name the lighting instead: what glows, what reflects, where the
light comes from. Rule Q35 flags b-roll notes that still use the empty words.

## Progress bar and sourced claims
`ugc edit --progress` adds a bar that fills as the video plays, with flags for the beats the video
promised (a proof beat, a number on screen). Each flag shows "?" until the video reaches it, then
fills in. In a script, give each proof beat and each number a `source` ("IRS.gov", "Neuron, 2006");
the editor shows it as "Source: ..." and rule Q32 fails any proof or figure without one.

## Motion scenes drawn in code (Three.js and Manim)
Free, local scenes the director can put in a beat (`visual: motion`), or you can render one:

```
ugc motion --renderer manim --kind counter --title "Saved this month" --values 1240 --labels rupees
ugc motion --renderer three --kind windows --title "Too many tabs" --out out/tabs.mp4
```

- **Three.js** (`three`): `windows` (pop-ups piling up), `debris` (bits flying off a card), `bars`
  (3D bars with an orbiting camera). Drawn without a browser: three's Projector flattens the scene,
  each frame is written as SVG and ffmpeg (librsvg) makes the video. Needs Node.js and, once,
  `npm install` in `src/ugc/motion/js`.
- **Manim** (`manim`): `counter` (a number counting up), `bars` (a growing bar chart), `steps` (boxes
  joined by arrows). `pip install -e ".[motion]"`; on Linux the Pango headers are needed to build
  (`apt install libpango1.0-dev`). Text uses Pango, so no LaTeX is needed.

In a script, a motion beat carries its scene:
`motion: {renderer: manim, kind: bars, title: "Views by day", values: [3, 5, 2, 8, 6]}`.
`ugc validate-script` checks the renderer has that scene; `ugc doctor` shows which renderers are ready.
In b-roll the scene renders at 1280x720 for the panel; if a renderer isn't installed the beat gets a
free card instead.

## 3D sets with a mascot (Blender)
Free, on your own PC: a shot can be a 3D room (study, corridor, hotel room, train or an empty stage)
with the channel's mascot in it, with 62 emotions, 12 light looks and 13 camera moves. The
director picks from the words, you can change it in the app's Shots step, and renders can be
stopped and carried on. Needs Blender 4.0 or newer; without it the other free tools are used.

```
ugc stage                        # is Blender here, and how to install it
ugc stage list                   # sets, emotions, light looks, camera moves
ugc stage look --set train --emotion scared --light flicker --out look.jpg
ugc stage render --set train --emotion scared --emotion-to laugh --camera orbit --out shot.mp4
```
Times, how to add a set and how to change the mascot: [docs/3d-sets.md](docs/3d-sets.md).

## Director: tools, camera moves and the crew
The director picks, for every shot, the tool that makes it (title card, Three.js, Manim, your
footage or picture, or a paid picture or clip when one is set up), what is layered on top (a Manim
counter over a picture), the camera move with its timing and easing (push in, pull out, pan, tilt,
orbit, parallax, handheld), the transition (cut, wipe, light sweep, whip, fade) and the named
technique shown on a small card. It only picks tools that run on this machine; anything else falls
back along a chain that ends at a free card, and the plan says so.

```
ugc plan-shots examples/director_demo.yaml --music my_beat.wav --render out/preview.mp4
ugc render-shots content/shot_plan.json --out out/video.mp4
ugc crew-status
```

With `--genre story` (or `music`) no technique or step cards are drawn, so a story keeps its
spell; explainers and technique videos name each technique on screen. With `--music` the cuts snap to the beat (librosa when installed: `pip install -e '.[beats]'`).
A beat's `broll` can be a folder of pictures (`0_back.png`, `1_mid.png`, `2_front.png`): they become
layers that move at different speeds. `python examples/make_demo_art.py` draws two such sets for the
demo, and Three.js has a lit set (`kind: stage`) with a glowing core that lights the stone around it.
The plan is plain JSON, described in [docs/shot-plan.md](docs/shot-plan.md). With `--crew`, Opus
rewrites the plan and Sonnet, Haiku, Gemini and ChatGPT fill in the parts that suit them, through
your own sign-ins on your PC: see [docs/crew-signin.md](docs/crew-signin.md).

## Script gate and post files
`ugc validate-script script.json --brief "..."` checks a directed script before anything is made:
90-second cap, beat lengths, every visual (`screen`, `slide`, `photo`, `clip`) names the `claim` it
proves and the `visual_proof` the viewer sees, AI pictures and clips stay rare, on-screen numbers
must appear in the brief, and lines that sound machine-written are flagged. `ugc edit` writes
`caption.txt`, `hashtags.txt` and `first_comment.txt` next to the video, and in the talking-head
layout puts captions in the calmest band of the frame (or leaves them off if every band is busy).

## Quality rules
`docs/quality-rules.md` (also `ugc quality-rules`) lists 35 house rules. The writer, director, blind
reviewers and inspectors get them in their prompts; code measures the measurable ones (hook length,
scene pace, cuts on the beat, sound on cuts, palette and contrast, safe zones, caption size, picture,
loudness, music licence) on every `ugc edit`, `ugc crew` and `ugc lyric-video` run and prints the score.

## Signing in to each provider
| Service | API key | Sign-in (OAuth) |
|---|---|---|
| Claude | `ANTHROPIC_API_KEY` | `ant auth login` (Claude Console). Claude.ai subscription logins are not allowed for third-party apps. |
| Gemini | `GEMINI_API_KEY` | Google OAuth via Application Default Credentials (`pip install -e '.[google]'`, then `gcloud auth application-default login --client-id-file=client_secret.json --scopes=...`, see `.env.example`). |
| OpenAI | `OPENAI_API_KEY` | None for the API. "Sign in with ChatGPT" covers Codex only. |
| Crew and pictures on your PC | as above | Claude Code, Codex and Antigravity with your own plans; Gemini pictures through Antigravity with no key ([docs/crew-signin.md](docs/crew-signin.md)); used once you press Connect in the app. |

`ugc doctor` shows which one each service is using. Keys go in `.env`, tokens stay in each
tool's own store; nothing is written to the repo.

## Costs (≈ ₹85/US$1, indicative)
Script <₹1 · FLUX image ₹0.25–3.4 · LoRA train ~₹130 one-time · ElevenLabs ~₹1,870/mo ·
HeyGen ~₹85/min · Kling 5s ₹30–77. Recommended managed stack ≈ **₹3,800–7,650/month** at ~30
videos across the three channels. Providers bill in USD (forex/GST apply).

## Code layout
See `docs/architecture.md` for the two pipelines and what each package holds.

## Tests
```bash
pytest      # config, SFW floor, store, director, editor (real ffmpeg renders) — no paid APIs hit
```
