"""Director's review: rule-based checks for retention, pacing and clarity. Free, no API calls.

Each rule comes from how high-performing short-form reels are built: the hook lands in under
~2 seconds, something on screen changes at least every few seconds, list items are numbered,
and the video ends on one clear call to action.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from .models import DEFAULT_WPM, BeatKind, DirectedScript, Template, word_count

# Openers that waste the first second.
WEAK_OPENERS = (
    "hey guys", "hi guys", "hello everyone", "welcome back", "in this video", "today i'm going to",
    "today we are going to", "so,", "um", "uh", "before we start",
)
FILLER = (" basically ", " literally ", " actually ", " you know ", " kind of ", " sort of ")
HOOK_MAX_SEC = 3.5           # hooks are delivered faster than the body
HOOK_WPM = 190
BEAT_MAX_SEC = 6.0           # longest a single on-screen state should hold
HOOK_MAX_WORDS = 12


class Issue(BaseModel):
    severity: str            # "error" | "warn" | "tip"
    beat: int | None = None  # index into script.beats
    message: str


class Review(BaseModel):
    score: int               # 0-100
    est_duration_sec: float
    issues: list[Issue] = Field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)

    def summary(self) -> str:
        head = f"Score {self.score}/100, about {self.est_duration_sec:.0f}s, " + (
            "ready to shoot." if self.passed else "fix the errors first."
        )
        rows = [f"- [{i.severity}] " + (f"beat {i.beat + 1}: " if i.beat is not None else "")
                + i.message for i in self.issues]
        return "\n".join([head, *rows])


def review_script(
    script: DirectedScript, *, max_duration_sec: int = 60, wpm: int = DEFAULT_WPM
) -> Review:
    issues: list[Issue] = []
    beats = script.beats
    if not beats:
        return Review(score=0, est_duration_sec=0, issues=[Issue(severity="error", message="No beats.")])

    # Hook.
    hook = beats[0]
    low = " " + hook.vo.lower().strip()
    if hook.kind != BeatKind.HOOK:
        issues.append(Issue(severity="warn", beat=0, message="First beat is not marked as the hook."))
    if any(low.strip().startswith(w) for w in WEAK_OPENERS):
        issues.append(Issue(severity="error", beat=0,
                            message="Hook opens with a greeting or filler. Start on the payoff or the tension."))
    hw = word_count(hook.vo)
    hook_sec = hook.duration_sec or round(hw / HOOK_WPM * 60, 1)
    if hw > HOOK_MAX_WORDS or hook_sec > HOOK_MAX_SEC:
        issues.append(Issue(severity="warn", beat=0,
                            message=f"Hook is {hw} words (~{hook_sec:.1f}s). Keep it to "
                                    f"{HOOK_MAX_WORDS} words or fewer so it lands in about 3 seconds."))
    if not hook.on_screen:
        issues.append(Issue(severity="warn", beat=0,
                            message="Hook has no on-screen text. Most viewers start muted."))

    # Length.
    total = script.est_duration(wpm)
    if total > max_duration_sec:
        issues.append(Issue(severity="error",
                            message=f"Runs ~{total:.0f}s, over the {max_duration_sec}s limit."))
    elif total < 7:
        issues.append(Issue(severity="warn", message=f"Only ~{total:.0f}s; too short to build a payoff."))

    # Pacing: long static beats.
    for i, b in enumerate(beats):
        d = b.est_duration(wpm)
        if d > BEAT_MAX_SEC and not b.broll:
            issues.append(Issue(severity="warn", beat=i,
                                message=f"~{d:.0f}s with no visual change. Split it or add b-roll."))
        if not b.shot:
            issues.append(Issue(severity="tip", beat=i, message="No camera direction for this beat."))
        padded = f" {b.vo.lower()} "
        fillers = [f.strip() for f in FILLER if f in padded]
        if fillers:
            issues.append(Issue(severity="tip", beat=i, message=f"Filler words: {', '.join(fillers)}."))

    # Listicle structure.
    items = script.items
    if script.template == Template.SPLIT_LISTICLE:
        if len(items) < 2:
            issues.append(Issue(severity="error",
                                message="Split listicle needs at least 2 numbered items."))
        for i, b in enumerate(beats):
            if b.kind == BeatKind.ITEM and not b.on_screen:
                issues.append(Issue(severity="warn", beat=i, message="List item has no panel headline."))

    # Call to action.
    if beats[-1].kind != BeatKind.CTA:
        issues.append(Issue(severity="warn", message="Last beat is not a call to action."))
    ctas = [b for b in beats if b.kind == BeatKind.CTA]
    if len(ctas) > 1:
        issues.append(Issue(severity="warn", message="More than one CTA; keep one clear ask."))
    if script.comment_keyword and ctas and script.comment_keyword.lower() not in ctas[-1].vo.lower():
        issues.append(Issue(severity="warn", beat=beats.index(ctas[-1]),
                            message=f'CTA does not say the comment keyword "{script.comment_keyword}".'))

    if not script.caption:
        issues.append(Issue(severity="tip", message="No post caption."))

    penalty = {"error": 25, "warn": 8, "tip": 2}
    score = max(0, 100 - sum(penalty[i.severity] for i in issues))
    return Review(score=score, est_duration_sec=total, issues=issues)
