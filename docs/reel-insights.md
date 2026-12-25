# What the reference reels teach, and what this repo takes from them

Studied signed out on 25 Dec 2026. Reels are reference material only: nothing was downloaded
or copied, and no tool they mention is installed without a separate check (paid tools need a yes).

| # | Creator | Core idea |
|---|---------|-----------|
| 1 | theamirafridi | Listicle format: "9 free GitHub repos that replace paid apps" |
| 2 | corbinsylk | Five "creative director" skills for Claude |
| 3 | reporadarai | blender-skills: 94 skills behind a director that chains specialists |
| 4 | artem.novitckii | Three tools that turn Claude into a sound engineer |
| 5 | bruno.ai.made.easy | Earshot, sfxwright and the Openverse API for sound effects |
| 6 | vibemastery.io | Give Claude "eyes and ears" on a reel: frames, audio, transcript |
| 7 | eightsenses.media | Vox-style explainer animation from a pencil sketch, timed to voice |
| 8 | many.talks.biz | The story loop that keeps viewers watching |
| 9 | theharshchouksey | Paper pop-up world: image pairs animated with first/last frame |
| 10 | tiarnan.ai | "5 tools" for 3D animation with Claude and Blender (only partly seen) |
| 11 | skaleout | Animated videos drawn in code by Claude, in any style, from your own references |
| 12 | ai.withphil | A kinetic lyric music video built by Claude agents, every word on the beat |
| 13 | in.motion_harsh | Plain Claude versus Claude with one skill: a slide deck against a finished reel |
| 14 | mihail_artificial | "Reels Factory": 12 Claude agents cutting an edit on a code timeline |
| 15 | dramakadosa | A one-shot voxel lyric video in Hindi that loops |
| 16 | uzaircreatives52 | A 3D motion graphic built entirely in code by Claude Opus 5.6 |
| 17 | nextgenaihubs | A pointer to one GitHub list of agent video skills |
| 18 | quinn.tests.ai | Making a boring topic addictive: the "illusion of novelty" in four steps |
| 19 | rigmatik | "Don't tell AI to make it realistic": name the lighting techniques instead |

## 1. Split-screen listicle (theamirafridi)
**What it shows:** a top panel with the item name and a "02/09" counter, the speaker below,
a "FREE" stamp on each item, and captions that light up word by word. Each item gets one beat.
**Why it works:** the counter promises progress, so people stay to see the last item; the
split keeps a face on screen while the panel carries the facts.
**In the repo:** the `split_listicle` template (`ugc edit --template split_listicle`): counter
pill, progress squares, item headline and label, b-roll slot, word-highlight captions.
**For the agent:** the director writes one beat per item with an on-screen label, and the
reviewer checks every item beat fits on screen in under 6 seconds.

## 2. Creative director skills (corbinsylk)
**What it shows:** Claude used as a director rather than a writer: relighting footage,
breaking down a reference reel shot by shot, "viral radar" for trends, a creator operating
system. (Two of the five skills went by too fast to name.)
**Why it works:** copying the *structure* of a proven reel (pacing, hook, cut rate) is more
reliable than writing from a blank page.
**In the repo:** `ugc analyze-reel` measures a reference reel (shots, cuts per minute, longest
shot, silence, loudness, words per minute, hook text, keyframes), and `ugc direct --style-ref`
feeds that breakdown to the writer. Colour grades and LUTs cover the "relight" idea.
**For the agent:** the planner starts from the breakdown, so the plan matches a reel that
already worked.

## 3. A director that chains specialists (reporadarai)
**What it shows:** 94 Blender skills behind one "blender-director" that hands each step to a
specialist and checks the result.
**Why it works:** small focused workers are easier to check than one big prompt.
**In the repo:** the crew (`src/ugc/studio`): Opus director; Sonnet hook-and-flow planner,
writer, blind reviewers, visuals inspector and frame inspectors; measured audio checks.
**For the agent:** the director only briefs, decides and gives the final verdict; workers do
the volume, which keeps cost down.

## 4. Claude as a sound engineer (artem.novitckii)
**What it shows:** Openverse (open-licensed audio search), Earshot (sound design written as
code, so Claude can "listen" and change it) and a real sound-effects library.
**Why it works:** sound is half the feel of a reel, and most AI pipelines skip it.
**In the repo (planned):** a sound designer stage that makes whooshes, pops and dings from code
with ffmpeg, free and offline, and an optional Openverse search.
**For the agent:** an audio inspector already measures loudness, peaks, clipping, silence at
the start and dead air, and the director can ask for a fix.

## 5. Sound effects placed on sync points (bruno.ai.made.easy)
**What it shows:** Earshot's 900+ sound designs, sfxwright (turns a shot list into a sound list,
places each sound on a sync point, then checks it landed) and the Openverse API filtered to
Freesound, preferring CC0 and crediting CC BY.
**Why it works:** a sound that hits exactly on a cut or a counter change feels edited by a pro.
**In the repo (planned):** the beat timeline already knows every cut, counter change and the CTA;
the sound designer places effects on those times and checks the landing against the render.
Licence rule: CC0 first, CC BY only with a credit line written into the caption.
**For the agent:** "sound list from shot list" becomes one more worker step after the script.

## 6. Eyes and ears on a reel (vibemastery.io)
**What it shows:** download a reel, pull frames and audio with ffmpeg, transcribe with Whisper,
then ask Claude why it went viral: the hook, the cuts, the call to action.
**Why it works:** Claude can only judge what it can see and hear.
**In the repo:** `analyze-reel` does the frames, audio and transcript steps locally. The repo
does not download other people's reels; you give it a file you have the right to use.
**For the agent:** a reel analyst step (planned) sends the keyframes and transcript to Claude
so the planner gets "why it works", not just numbers.

## 7. Explainer animation from a sketch (eightsenses.media)
**What it shows:** Vox-style motion graphics built from a pencil sketch and timed to the
voiceover. The skill itself is paid.
**Why it works:** moving visuals timed to the words hold attention better than a static face.
**In the repo:** not copied (paid). The same idea in a free form: b-roll pictures get a slow
zoom timed to their beat, and the OpenFilm export lets you animate panels as HTML pages.
**For the agent:** the frame inspector checks each beat's picture matches what is being said.

## 8. The story loop (many.talks.biz)
**What it shows:** set the stakes, open a big question, fake the viewer out, then re-hook before
attention drops.
**Why it works:** an open question is the strongest reason to keep watching.
**In the repo (planned):** these four moves join the writing rules, and the blind reviewers
score "loops" (is a question open at every point until the payoff?).
**For the agent:** the hook-and-flow planner must name the open question and where it closes.

## 9. Paper pop-up world (theharshchouksey)
**What it shows:** Claude writes the prompts; two images per scene (flat and finished) made in
ChatGPT; Google Flow with Omni Flash animates from the first to the last frame "like a pop-up book".
**Why it works:** two keyframes give the video model a clear start and end, so motion stays on style.
**In the repo:** Gemini and OpenAI image providers for b-roll and tiles, and a Gemini Omni Flash
clip provider that animates from a first frame. All paid, so off unless you add a key.
Note: the first-and-last-frame control is shown in Google Flow; the public API documents only a
starting image, so the repo uses that.
**For the agent:** the director can ask for a picture or clip per beat; without keys it falls
back to a free designed card.

## 10. 3D animation tools (tiarnan.ai) — only partly seen
**What it shows:** "5 tools" for 3D animation with Claude and Blender. The caption names none
of them and the part I saw didn't either, so nothing was taken from it.
**In the repo:** nothing yet. Reel 3's Blender director covers the same ground if you want 3D later.

## 11. Code-drawn animation from your references (skaleout)
**What it shows:** find a style you love (a koi pond in watercolour, a whale in ukiyo-e), save 3
references, open Claude Code on Opus with high effort, load them with the skill, and ask "animate a
whale in this style". The skill does shots, sound and frame checks and exports an MP4.
**Why it works:** references pin the look, so the model copies a style rather than inventing one.
**In the repo:** the reference-first flow is already how `analyze-reel` and `--style-ref` work for
pacing; the crew's inspectors do the frame checks. Planned: a `--style-refs` folder of pictures sent
to the director and the image providers.

## 12. Kinetic lyric music video (ai.withphil)
**What it shows:** 30 seconds, every word lands on the beat, the camera never stops moving (fisheye
grid, a spinning 3D cylinder of words, a pen that writes live, a title that bursts into shapes). A
team of agents built scenes in parallel and an "art director" agent critiqued each one. The song is a
commercial track.
**In the repo:** `ugc lyric-video`: beats are found in the track, one word pops in per beat over a
drifting, rotating grid that pulses on the beat, each lyric line gets its own colour scene. It only
takes music you own or free-licensed music (CC0, public domain, CC BY / BY-SA with a credit that is
burned in and printed for the caption). A commercial song like the one in the reel is refused.
**For the agent:** the measured quality rules (cuts on the beat, contrast, loudness) run on every
lyric video, like an art director that never gets tired.

## 13. Claude versus Claude with a skill (in.motion_harsh)
**What it shows:** the same ask, "make me a reel about why a matchstick catches fire": plain Claude
gives flat explainer slides; Claude with one skill gives a cinematic macro reel with script, voice,
3D, captions and music, "a reel people finish".
**Why it works:** the gap between a slide and a reel is the production checklist, not the facts.
**In the repo:** that checklist is the crew plus the quality rules: script (writer and reviewers),
voice and captions (editor), pictures and clips (Gemini/OpenAI), music and sound (editor), checked
against `docs/quality-rules.md`.

## 14. Reels Factory (mihail_artificial)
**Is it OpenFilm?** No. The screen shows "reels factory studio", with scenes written as React code
(`reel.tsx`, `useBeat(128.6)`, `<CutIn>`, `<Sound cues>`), which is not OpenFilm's `film.html`
format. Same idea though: an edit written as code, on a timeline, by agents.
**What makes it look expensive:** cut on the beat at 128.6 BPM, 17 scenes in about 39 seconds (a
new scene every 2.3 seconds), one locked palette (one green on paper), a small italic serif paired
with one huge bold word, a cut-out subject on a textured background, named easing curves on every
move, and a sound cue (pop, hit, whoosh, tick, riser, drop) on every change. Agents split the work by
lane: scenes, type, motion, voice, colour, cut-out, cuts, sound, camera, rhythm, review.
**Not taken:** the edit uses a real film star's photo as its subject. The repo's rules forbid a real
person's likeness without permission (Q18).
**In the repo:** these became the written quality rules in `docs/quality-rules.md` (Q5-Q13), which the
writer, director, blind reviewers and inspectors all receive and which code measures on every run.

## 15. One-shot voxel lyric loop (dramakadosa)
**What it shows:** a Blender voxel world at sunset, one continuous camera move, the Hindi lyrics
built from blocks in Devanagari inside the scene, a small story (she is leaving, he ties the sun with
a kite string), and an ending that flows back into the start so it replays. The song is a classic
commercial track.
**Why it works:** one unbroken shot feels crafted, the loop earns replays, and lyrics in the song's own
script feel native to its audience.
**In the repo:** lyric videos now pick a font that can draw the lyrics' script (Devanagari, Gujarati,
Bengali, Gurmukhi, Tamil, Telugu, Arabic/Urdu), and two quality rules were added: Q19 (loops
cleanly) and Q20 (the audience's own language and script). Commercial songs stay refused.

## 16. 3D motion graphic built in code (uzaircreatives52)
**What it shows:** a short history-of-computing piece (a 1977 punch card, a green terminal, pop-up
windows piling up) where every visual is code; voice and music came from ElevenLabs. The premium
feel is in the small details: paper bits flying off the punch card, SYNTAX ERROR letters tumbling
onto the keys, each era labelled with its year. A commenter points out the piece is 16:9 boxed into
a vertical frame and still needed After Effects polish.
**In the repo:** two rules: Q27 (fills the vertical frame; code measures letterbox bars) and Q28
(small details move too, judged by the inspectors). The OpenFilm panel page is where such
code-drawn scenes go.

## 17. One list of agent video skills (nextgenaihubs)
**What it shows:** a voxel presenter points to zhuyansen/awesome-claude-video-skills, a list of
several hundred open-source skills and toolkits that let coding agents make video, sorted into ten
kinds (promo, explainers, editing, shorts, motion graphics, avatars, music videos and more), each
security-graded by the list's owner. The list itself is CC0; every listed project has its own licence.
**What the list taught:** its owners made 16 of these skills produce the same 15-second film. All
16 passed four checks (plays, right length and size, every line readable, picture moves), and so did
Claude Code with no skill at all. What differed was time, sound and whether the film had a look of
its own: 6 of 16 came out looking like the no-skill default. A skill earns its place with a look, a
workflow or footage to edit, not with "it renders".
**In the repo:** Q29 (delivered as asked; measured: plays, 1080x1920, length within half a second)
and Q30 (a look of its own; the director names the look first and redesigns anything that looks like
the default). No skill from the list was installed: each would need its own licence check and a
SkillSpector scan first.

## 18. The illusion of novelty (quinn.tests.ai)
**What it shows:** a 52-second explainer on making boring topics gripping. Novelty itself is the
hook (it cites a 2006 brain-imaging study in the journal Neuron on novelty and dopamine), so an old
topic is re-told in four steps: a **new reveal** ("the tax penalty that hurts most isn't for paying
late"), a **contrast** between what people believe and what is true (drawn as a see-saw), the
**number**, and the **proof** (the official page quoted on screen, with its address). Along the bottom a progress bar
fills as the video plays, with flags for "NUMBER?" and "PROOF?" that turn into ticks when each is
delivered, and a "STEPS 2/4" counter in the corner. Every claim carries a small source chip, and
small notes say what was rebuilt ("Quotes from irs.gov, page rebuilt") or written by AI. One
palette (dark green grid, mint accent), one recurring mascot, highlighted key words.
**In the repo:** Q31 (old topic, new angle: reveal, contrast, number, proof; judged), Q32 (proof
and numbers name their source; measured from the script's new `source` field, which the editor shows
as "Source: ..." when a beat has no label), Q33 (show the road ahead; judged), Q34 (say what was
rebuilt or AI-written; judged). New `ugc edit --progress`: a bar that fills over the video with
flags for the number and proof beats, white with a "?" until the video reaches them.

## 19. Name the look, not the adjective (rigmatik)
**What it shows:** a stylised 3D night street (umbrella, rain, a neon fish sign, a phone box)
split down the middle into Before and After. The "after" side comes from naming techniques one by
one instead of asking for "realistic": each tip is a titled card (for example "Emissive bloom: neon
spills onto what's around it") with a pointer line to where it shows in the frame, and a segmented
bar along the top counts the tips. (I watched the opening and one tip card; the browser stopped
playback after that, so the full list of tips isn't recorded here.)
**In the repo:** `ugc.visuals.look` with named looks (`neon_night`, `golden_hour`,
`studio_product`, `paper_craft`, `documentary`), each a list of concrete lighting and lens terms.
Set `visuals.look` in `config/providers.yaml` and every paid picture or clip prompt has its empty
adjectives removed and the look's techniques added (off by default). Rule Q35 (measured) fails a
script whose b-roll notes say "realistic", "cinematic", "4K" and the like, and the writer is told
to describe what glows, what reflects and where the light comes from.

## 20. Name each upgrade and wipe between before and after (ali.builds.things)
**What it shows:** a ship race on a toy ocean that gets better one named technique at a time:
"Gerstner Waves: turn a blue sheet into an ocean", "Cloth Simulation: fills the sails", "Voronoi
Fracture: breaks a ship into planks". A bright vertical line sweeps across the frame, with the old
version on one side and the new on the other, and the race position and speed stay on screen as a
small running readout. (I watched about 30 seconds across five moments: three named techniques, the
wipe line and the storm scene. The caption promises twelve such words; I didn't see all twelve.)
**In the repo:** every shot in a shot plan carries a `technique` name and a one-line
`technique_note`, drawn as a small card in the safe zone. A `wipe` transition draws the bright line
and reveals the next shot behind it; the director puts it before the payoff, where a before and
after belongs. Rule Q36 (measured) fails a plan whose shots have no precise technique name, or a
vague one like "cinematic".

## 21. Cut on the beat that librosa finds (itsreggiejr_)
**What it shows:** a beat-detection timeline: `librosa beat_track + onset_detect` finds the beats
(120 BPM, kick, snare and hat marked), the strongest sections are picked ("the hook, 0:00 to 0:03",
"No. 8") and every picture change lands on a found beat. Captions appear a word at a time.
(I watched about 15 seconds: the opening and the timeline sections.)
**In the repo:** `ugc.director.beatsync` uses librosa when installed (`pip install -e '.[beats]'`,
ISC licence, free) and the built-in tracker otherwise; the director snaps every cut to the nearest
beat within 0.35 s while keeping cuts at least 0.6 s apart. Rule Q6 is now measured on the shot plan
as well as on the edit.

## 22. One scene improves step by step (twentyai.xyz)
**What it shows:** a temple on a cliff that starts as smooth lumps and gets one technique per step:
"STEP 01/09 Signed distance fields: smooth lumps become rocky cliffs", then more detail, then
"STEP 04/09 World dressing: lamps, flags and people". Each step has a dark rounded card with the
step number, a segmented bar, the technique's name and one plain line; a diagonal band of light
sweeps across to bring in the next step while the camera keeps a slow move on the same subject.
(I watched about 15 seconds: steps 1 to 4 of 9.)
**In the repo:** list items get a `step` card (STEP 02/05 with a segmented bar) above the technique
name, and consecutive steps join with a `light_sweep` transition, a diagonal light band. The camera
never sits still on a step (rule Q37).

## Two repositories studied (both MIT)
**aslanzubairaev/reels-factory:** a desktop studio plus Claude Code agents that take an idea to a
recorded reel: trend → script as JSON parts (90 s cap) validated by a script → backgrounds (HTML
slides, screen capture, Gemini photos) → you record with a teleprompter → segments joined →
subtitles placed in the calmest part of the frame → cover, caption, first comment, hashtags.
Taken (own code, credited in the files): a script gate (`ugc validate-script`: length cap, beat
lengths add up, unknown visuals), "visual = proof" (`claim` and `visual_proof` on each beat), the
cheapest-reliable-visual order face > screen > slide > photo > clip with AI visuals rationed, caption
placement by measuring how busy each band of the frame is (skips captions when all are busy), and the
post package (`caption.txt`, `hashtags.txt`, `first_comment.txt`). Left out: the Electron studio and
recorder, Gemini covers (paid), its Russian-language agent prompts.

**Ootto-AI/claude-content-skills:** about 50 prompt-only Claude skills (reel analyzer, hook writer,
reel builder, humanizer, content factory and more), rendering with Remotion plus optional Runway
Seedance clips. Taken (own code and wording): the 8-point hook checklist as measured rules (Q21 frame 0
already moving, Q22 first word within 0.5 s) and judged ones (Q26 no made-up numbers), and an AI-tell
check for scripts and captions (Q25, `ugc.direction.humanize`). Left out: Remotion (free only for companies of up to
3 people, a paid company licence above that; ffmpeg and OpenFilm cover the same ground here), Runway
Seedance (paid, ~$6-12 a reel, and its API wasn't verified here), the reel downloader and the
auto-DM comment responder (other people's videos, and messages sent without review).
No skill from either repo was installed into any agent setup, so no SkillSpector scan was needed;
if you want one installed, it gets scanned first.

## Summary of what changed in the project
- Formats: split listicle and talking head (reel 1).
- Reference breakdown and style matching (reels 2, 6).
- Multi-agent crew with a director, blind reviews and inspectors (reel 3).
- Audio checks now, sound design next (reels 4, 5).
- Story loop rules and a loops score (reel 8).
- Paid picture and clip providers with a free fallback (reel 9).
- Lyric music videos on the beat, own or free music only, Indian scripts supported (reels 12, 15).
- Written quality rules checked by every agent and by code (reels 13, 14, 15, 16).
- Script gate, visual = proof, hook checklist, AI-tell lint, caption zones, post files (two repos).
- Reveal, contrast, number, proof; sourced claims; progress bar with flags (reel 18).
- Named looks instead of "realistic" in picture prompts and b-roll notes (reel 19).
- A director that picks the tool, layers, camera move and transition for every shot, from what
  runs on the machine; named techniques, wipe and light-sweep transitions, step cards, cuts on the
  beat with librosa, and a crew of Opus with Sonnet, Haiku, Gemini and ChatGPT workers (reels 20 to 22).
