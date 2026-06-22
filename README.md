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

## Costs (≈ ₹85/US$1, indicative)
Script <₹1 · FLUX image ₹0.25–3.4 · LoRA train ~₹130 one-time · ElevenLabs ~₹1,870/mo ·
HeyGen ~₹85/min · Kling 5s ₹30–77. Recommended managed stack ≈ **₹3,800–7,650/month** at ~30
videos across the three channels. Providers bill in USD (forex/GST apply).

## Tests
```bash
pytest      # config, SFW floor, and store/state — no paid APIs hit
```
