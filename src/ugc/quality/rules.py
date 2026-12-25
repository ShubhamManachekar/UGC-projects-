"""The house rule list, its report models, and the text given to agents and docs."""
from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

SAFE_TOP_PX = 200
SAFE_BOTTOM_PX = 350
TARGET_LUFS = -14.0


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    kind: str          # measured | judged
    stage: str         # script | timeline | style | render | rights
    check: str         # what passes, in one plain sentence


RULES: list[Rule] = [
    Rule("Q1", "Hook lands fast", "measured", "script",
         "The hook is 12 spoken words or fewer and is said within 3.5 seconds."),
    Rule("Q2", "On-screen text is short", "measured", "script",
         "Every headline or card has 6 words or fewer."),
    Rule("Q3", "One call to action, at the end", "measured", "script",
         "There is exactly one CTA beat and it is the last beat."),
    Rule("Q4", "An open question pulls to the end", "judged", "script",
         "The first 3 seconds open a question or promise that is only paid off near the end."),
    Rule("Q5", "Scenes change fast", "measured", "timeline",
         "Scenes average 4 seconds or less and none holds longer than 6 seconds."),
    Rule("Q6", "Cuts land on the beat", "measured", "timeline",
         "When the music has a beat, at least 80% of cuts are within 50 ms of a beat."),
    Rule("Q7", "Every cut has a sound", "measured", "timeline",
         "At least 70% of scene changes carry a sound effect (whoosh, pop, hit, tick)."),
    Rule("Q8", "One locked palette", "measured", "style",
         "No more than 3 accent colours besides the background and text colours."),
    Rule("Q9", "Text is readable", "measured", "style",
         "Each text colour has a contrast ratio of at least 4.5:1 against its background."),
    Rule("Q10", "Text stays in the safe zone", "measured", "style",
         f"No key text in the top {SAFE_TOP_PX}px or bottom {SAFE_BOTTOM_PX}px of a 1080x1920 frame."),
    Rule("Q11", "Captions are bite-sized", "measured", "timeline",
         "Captions show 3 words or fewer at a time, with the spoken word highlighted."),
    Rule("Q12", "Two type styles at most", "judged", "style",
         "One bold headline face and one small accent style (for example italic serif); no third."),
    Rule("Q13", "Everything moves with easing", "judged", "style",
         "Elements enter with eased motion (overshoot or ease-out); nothing pops in linearly or sits dead."),
    Rule("Q14", "Each frame has one focal point", "judged", "render",
         "In every frame the eye goes to one thing first; nothing overlaps or is cut off."),
    Rule("Q15", "Clean picture", "measured", "render",
         "1080x1920 at 30 fps or more, no black frames over 0.2 s, no frozen picture over 1 s."),
    Rule("Q16", "Loudness for phones", "measured", "render",
         f"Integrated loudness {TARGET_LUFS:.0f} LUFS within 1.5 LU, true peak at or below -1 dBTP."),
    Rule("Q17", "Music we may use", "measured", "rights",
         "Music is your own, CC0, public domain or CC BY / BY-SA with a credit line; nothing else."),
    Rule("Q18", "No real person's likeness", "judged", "rights",
         "No real person's face, voice or name stands in as a character unless they gave permission."),
    Rule("Q19", "Loops cleanly", "judged", "render",
         "When a reel is meant to replay, its last moment leads straight back into its first."),
    Rule("Q20", "Words in the audience's own language and script", "judged", "script",
         "Lyrics and on-screen text use the song's or viewer's own language and script "
         "(for example Devanagari for Hindi), spelled correctly."),
    Rule("Q21", "Frame 0 is already moving", "measured", "render",
         "The first frame is not black or empty and the picture has changed by 0.5 seconds."),
    Rule("Q22", "First word within half a second", "measured", "timeline",
         "The first spoken word starts within 0.5 seconds; no silent lead-in."),
    Rule("Q23", "Every visual proves a claim", "measured", "script",
         "Each beat with a screen, slide, photo or clip names the claim it proves and what the viewer sees."),
    Rule("Q24", "AI visuals are rare", "measured", "script",
         "At most one AI picture or clip per five beats; face, screen and slide come first."),
    Rule("Q25", "Sounds like a person", "measured", "script",
         "Spoken lines and the caption have no stock AI phrases, staged openers, not-X-but-Y lines or dash chains."),
    Rule("Q26", "No made-up numbers", "judged", "script",
         "Every number on screen comes from the brief or a named source; otherwise it is cut."),
    Rule("Q27", "Fills the vertical frame", "measured", "render",
         "Picture fills 1080x1920 with no letterbox bars; a 16:9 piece is re-composed, not boxed."),
    Rule("Q28", "Small details move too", "judged", "render",
         "Secondary motion sells it: debris, falling letters, pieces settling after the main move."),
    Rule("Q29", "Delivered as asked", "measured", "render",
         "The file plays, has a picture, is 1080x1920 and is within half a second of the length asked."),
    Rule("Q30", "A look of its own", "judged", "style",
         "The director names the look before building; centred white type on a dark gradient is the "
         "default every tool makes, so a reel that looks like it gets a redesign."),
    Rule("Q31", "Old topic, new angle", "judged", "script",
         "Open on what the viewer believes and show it is wrong, then contrast belief with fact, give "
         "the number and end on the proof. A boring topic becomes news when the first line is a reveal."),
    Rule("Q32", "Proof names its source", "measured", "script",
         "Every proof beat and every beat with a number on screen names its source (a study, a "
         "page, a report), and the source is shown on screen."),
    Rule("Q33", "Show the road ahead", "judged", "render",
         "A progress bar or step counter shows how far along the video is and flags what is still "
         "to come (the number, the proof); each flag fills in when the video delivers it."),
    Rule("Q34", "Say what was rebuilt or written by AI", "judged", "render",
         "When a page is rebuilt, a quote re-typeset or lines written by AI, a small on-screen note "
         "says so, e.g. 'Quotes from irs.gov, page rebuilt'."),
    Rule("Q35", "Name the look, not the adjective", "measured", "script",
         "B-roll notes and picture prompts name techniques (what glows, what reflects, where the "
         "light comes from) instead of 'realistic', 'cinematic' or 'high quality'."),
    Rule("Q36", "Name the technique on screen", "measured", "timeline",
         "In explainers and technique videos, every shot carries its technique's precise name and "
         "one plain line on what it does ('Gerstner waves: turn a blue sheet into an ocean'), "
         "never a vague word. Stories and music videos show no such labels."),
    Rule("Q37", "The camera keeps moving, and differently", "measured", "timeline",
         "No camera move repeats on three shots in a row, and at most a third of shots are "
         "locked off; every move eases in and out."),
]
BY_ID = {r.id: r for r in RULES}


class RuleResult(BaseModel):
    id: str
    title: str
    status: str        # pass | fail | skip
    detail: str = ""


class QualityReport(BaseModel):
    results: list[RuleResult] = []

    @property
    def failed(self) -> list[RuleResult]:
        return [r for r in self.results if r.status == "fail"]

    @property
    def score(self) -> int:
        checked = [r for r in self.results if r.status != "skip"]
        return round(100 * sum(r.status == "pass" for r in checked) / len(checked)) if checked else 100

    def summary(self) -> str:
        head = f"Quality {self.score}/100"
        if not self.failed:
            return head + ", every measured rule passes."
        return head + ". " + " ".join(f"{r.id} {r.title}: {r.detail}" for r in self.failed)


def rules_prompt(kinds: tuple[str, ...] = ("measured", "judged")) -> str:
    """The rules as the models see them."""
    lines = [f"{r.id}. {r.title}: {r.check}" for r in RULES if r.kind in kinds]
    return "House quality rules (cite the rule id when something breaks one):\n" + "\n".join(lines)


def rules_markdown() -> str:
    out = ["# Quality rules", "",
           ("Generated from `src/ugc/quality.py`; edit the rules there. The writer, director, "
           "blind reviewers and inspectors all get this list. Measured rules are checked in code "
           "on every `ugc crew` run and lyric video; judged rules are scored by the model "
           "reviewers and inspectors."), "",
           "| Id | Rule | How it is checked | Passes when |", "|---|---|---|---|"]
    for r in RULES:
        out.append(f"| {r.id} | {r.title} | {r.kind} ({r.stage}) | {r.check} |")
    out += ["", ("Where they come from: the split listicle (counter, short cards), the story-loop "
            "reel (open question), the lyric video (cuts on the beat, moving camera), the Reels "
            "Factory edit (one palette, a sound on every cut, 2-second scenes, eased motion, "
            "type pairing), the voxel lyric reel (one continuous shot, a seamless loop, lyrics in "
            "Devanagari), Ootto's hook checklist (frame 0 moving, first word fast, no made-up numbers, "
            "sounds human), the code-built 3D reel (secondary motion, native vertical), "
            "the awesome-claude-video-skills bake-off (delivery checks, a look of its own), "
            "the illusion-of-novelty reel (reveal, contrast, number, proof; sources; a progress bar), "
            "the named-lighting reel (techniques, not 'realistic'), "
            "reels-factory's script gate (visual = proof, AI visuals rare) and Instagram's own interface (safe zones). See "
            "docs/reel-insights.md."), ""]
    return "\n".join(out)
