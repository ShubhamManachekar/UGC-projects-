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
copy anyone's footage or words.

## Costs (≈ ₹85/US$1, indicative)
Script <₹1 · FLUX image ₹0.25–3.4 · LoRA train ~₹130 one-time · ElevenLabs ~₹1,870/mo ·
HeyGen ~₹85/min · Kling 5s ₹30–77. Recommended managed stack ≈ **₹3,800–7,650/month** at ~30
videos across the three channels. Providers bill in USD (forex/GST apply).

## Tests
```bash
pytest      # config, SFW floor, store, director, editor (real ffmpeg renders) — no paid APIs hit
```
