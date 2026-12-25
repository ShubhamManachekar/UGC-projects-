# What the ten reference reels teach, and what this repo takes from them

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

## Summary of what changed in the project
- Formats: split listicle and talking head (reel 1).
- Reference breakdown and style matching (reels 2, 6).
- Multi-agent crew with a director, blind reviews and inspectors (reel 3).
- Audio checks now, sound design next (reels 4, 5).
- Story loop rules and a loops score (reel 8).
- Paid picture and clip providers with a free fallback (reel 9).
