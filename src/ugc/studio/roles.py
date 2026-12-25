"""The crew's roles: what each one is asked and what it must return.

Director (Opus): picks the hook and flow, briefs the writer, decides on revisions, gives the
final verdict on the cut. Workers (Sonnet): hook & flow planner, script writer, blind script
reviewers, visuals inspector and frame inspectors.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from ..direction.prompts import CRAFT_RULES
from ..quality import rules_prompt

# ── outputs ───────────────────────────────────────────────────────────────────


class HookOption(BaseModel):
    text: str
    formula: str
    why: str


class FlowStep(BaseModel):
    kind: str                     # hook | setup | item | proof | payoff | cta
    purpose: str
    seconds: float


class HookFlowPlan(BaseModel):
    hooks: list[HookOption]
    flow: list[FlowStep]
    open_loop: str = ""
    payoff: str = ""
    comment_keyword: str = ""


class DirectorBrief(BaseModel):
    chosen_hook: str
    why_this_hook: str
    template: str = "split_listicle"
    target_seconds: int = 30
    flow: list[FlowStep]
    notes_for_writer: list[str] = Field(default_factory=list)
    comment_keyword: str = ""


class Scores(BaseModel):
    hook: int = Field(ge=0, le=10)
    clarity: int = Field(ge=0, le=10)
    pacing: int = Field(ge=0, le=10)
    retention: int = Field(ge=0, le=10)
    cta: int = Field(ge=0, le=10)
    loops: int = Field(default=5, ge=0, le=10)   # is a question open until the payoff?


class BlindReview(BaseModel):
    scores: Scores
    would_keep_watching_after_3s: bool
    must_fix: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)

    @property
    def average(self) -> float:
        s = self.scores
        return round((s.hook + s.clarity + s.pacing + s.retention + s.cta + s.loops) / 6, 2)


class DirectorDecision(BaseModel):
    approve: bool
    reason: str
    revision_notes: list[str] = Field(default_factory=list)


class VisualIssue(BaseModel):
    where: str
    severity: str                 # high | medium | low
    problem: str
    fix: str


class VisualReport(BaseModel):
    score: int = Field(ge=0, le=10)
    issues: list[VisualIssue] = Field(default_factory=list)


class FrameReport(BaseModel):
    beat: int
    headline_visible: bool
    matches_script: bool
    text_readable: bool
    overlaps_or_cutoffs: bool
    note: str = ""


class StyleChanges(BaseModel):
    """The only knobs the director may turn on an automatic re-render."""

    grade: str | None = None                  # none | warm | golden_hour | cool | punchy | cinematic
    music_volume: float | None = Field(default=None, ge=0.0, le=0.6)
    template: str | None = None               # split_listicle | talking_head


class DirectorVerdict(BaseModel):
    ship: bool
    summary: str
    fixes: list[str] = Field(default_factory=list)
    style_changes: StyleChanges = Field(default_factory=StyleChanges)


# ── prompts ───────────────────────────────────────────────────────────────────

PLANNER = (
    "You are the hook and flow planner on a short-form video crew. Propose 3 different hooks "
    "(each under 12 spoken words, each a different formula) and a beat-by-beat flow that keeps "
    "viewers past 3 seconds and to the end: stakes and an open question early, a re-hook mid-video, a visible change every 3-4 "
    "seconds, a payoff, and one call to action. Strictly SFW.\n" + CRAFT_RULES
)

DIRECTOR_BRIEF = (
    "You are the creative director. You do not write the script yourself. Choose the strongest "
    "hook (you may sharpen it), fix the flow, set the template and target length, and give the "
    "writer short, concrete notes. Judge for retention and clarity, not cleverness. Strictly SFW."
)

WRITER = (
    "You are the script writer on a short-form video crew. Follow the director's brief exactly. "
    "Write every beat with the exact spoken words (vo), a short on-screen headline, an optional "
    "small label, camera direction (shot) and what the panel or b-roll shows. Strictly SFW.\n"
    + CRAFT_RULES + "\n" + rules_prompt()
)

BLIND_REVIEWER = (
    "You are a blind reviewer. You see only a finished short-form script; you don't know who "
    "wrote it or what anyone intended. Review it as {lens}. Be specific and strict: score each "
    "dimension 0-10 (loops: is one question kept open until its payoff, with a re-hook mid-video?), say whether you would still be watching after 3 seconds, list what must be "
    "fixed (concrete edits) and what would be nice.\n" + rules_prompt()
)
REVIEW_LENSES = (
    "a viewer scrolling Reels with the sound off, deciding in 2 seconds whether to stay",
    "a senior short-form editor checking pacing, clarity and the call to action",
    "a skeptical creator checking for weak claims, filler and a hook that oversells",
)

DIRECTOR_DECIDE = (
    "You are the creative director. You get the script, a free rule-based review and blind "
    "reviews from people who did not see your brief. Approve only if it is ready to shoot. "
    "Otherwise give the writer revision notes: concrete, at most 6, most important first. "
    "Ignore reviewer suggestions that would hurt the brief. Do not approve a script that breaks "
    "a script rule below.\n" + rules_prompt()
)

VISUALS_INSPECTOR = (
    "You are the visuals inspector. You see a contact sheet of frames from a finished 1080x1920 "
    "vertical video (top panel with counter/headline, speaker below, captions near the seam, or a "
    "full-frame talking head). Check: text legibility on a phone, overlaps, text cut off at edges "
    "or under platform UI (keep the top 200px and bottom 350px clear of key text), visual "
    "hierarchy, colour and contrast, and whether consecutive frames feel varied. Report issues "
    "with where they are and a concrete fix, citing the rule id.\n" + rules_prompt(("judged",))
)

FRAME_INSPECTOR = (
    "You are a frame inspector. You see one frame from a vertical video and what that moment is "
    "supposed to show. Say whether the expected headline is visible and matches, whether all "
    "text is readable on a phone, and whether anything overlaps or is cut off.\n"
    + rules_prompt(("judged",))
)

DIRECTOR_VERDICT = (
    "You are the creative director doing the final check of a cut. You get the script, the "
    "measured frame and audio checks, the visuals inspector's report and the frame inspectors' "
    "reports. Decide whether it ships. List fixes a person must make, and set style_changes only "
    "when a re-render with a different grade, music volume or template would clearly fix a "
    "reported problem; leave them null otherwise. Do not ship a cut that fails a measured rule "
    "in the quality report unless you say why it is acceptable.\n" + rules_prompt()
)


def script_as_text(script) -> str:
    """A plain rendering for reviewers: no metadata about who wrote it or why."""
    lines = [f"Template: {script.template.value}"]
    for i, b in enumerate(script.beats, 1):
        lines.append(f"\nBeat {i} [{b.kind.value}]")
        lines.append(f'  Says: "{b.vo}"')
        if b.on_screen:
            lines.append(f"  On screen: {b.on_screen}" + (f" ({b.label})" if b.label else ""))
        if b.shot:
            lines.append(f"  Shot: {b.shot}")
        if b.broll:
            lines.append(f"  Panel/b-roll: {b.broll}")
    if script.caption:
        lines.append(f"\nCaption: {script.caption}")
    return "\n".join(lines)
