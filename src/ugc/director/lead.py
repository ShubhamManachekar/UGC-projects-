"""The lead director's pass: Opus rewrites the rule-based shot plan, workers fill in picture
prompts and card words, and everything is checked against what runs on this machine."""
from __future__ import annotations

from ..direction.models import DirectedScript
from ..utils import parse_json
from . import stage_pick
from .crew import Crew, json_check
from .plan import CAMERA_MOVES, TRANSITIONS, ShotPlan
from .planner import enforce, plan_shots
from .tools import TOOLS, tool_status

PICTURE_TOOLS = ("gemini_image", "openai_image", "omni_clip", "codex_image", "antigravity_image")


def shot_plan_brief(script: DirectedScript, draft: ShotPlan, status: dict[str, str | None]) -> str:
    ready = [f"- {n}: {t.label} ({t.cost}); good for {', '.join(t.good_for)}"
             for n, t in TOOLS.items() if status.get(n) is None]
    off = [f"- {n}: {why}" for n, why in status.items() if why]
    return (
        "You direct a vertical short video. Improve this shot plan: for each shot choose the "
        "tool (or two layered tools), the camera move and its timing, and the transition.\n"
        "Rules: use only the READY tools; vary camera moves (no move on three shots in a row, "
        "at most a third of shots static); name each shot's technique precisely (what moves, "
        "what glows, what the viewer sees), never 'cinematic' or 'realistic'; keep every cut on "
        "the beat grid when one is given; keep start/end times contiguous and the total length; "
        "say in 'reason' why you chose it.\n"
        f"Camera moves: {', '.join(CAMERA_MOVES)}. Transitions: {', '.join(TRANSITIONS)}.\n"
        "READY tools:\n" + "\n".join(ready) + "\nNOT available here:\n" + ("\n".join(off) or "-")
        + stage_pick.brief(status)
        + f"\n\nScript:\n{script.model_dump_json(indent=1)}\n\nDraft plan:\n"
        f"{draft.model_dump_json(indent=1)}\n\nReturn the full improved plan as JSON.")


def timeline_problem(plan: ShotPlan, draft: ShotPlan, tol: float = 0.05) -> str | None:
    """Why the lead's plan can't replace the draft's timeline, or None. Shots must start at 0,
    follow each other without gaps or overlaps, add up to the draft's length, and keep every cut
    on the beat grid when there is one."""
    if not plan.shots:
        return "the plan has no shots"
    if abs(plan.shots[0].start) > tol:
        return "the first shot must start at 0"
    for a, b in zip(plan.shots, plan.shots[1:], strict=False):
        if abs(b.start - a.end) > tol:
            return f"shot {b.index + 1} starts at {b.start}, not where shot {a.index + 1} ends ({a.end})"
    if abs(plan.duration - draft.duration) > tol:
        return f"the plan runs {plan.duration} s; it must run {draft.duration} s like the script"
    if draft.beats:
        off = [c for c in plan.cuts() if min(abs(c - b) for b in draft.beats) > tol]
        if off:
            return f"cuts at {', '.join(f'{c:.2f}' for c in off[:3])} s are not on the beat grid"
    return None


def direct(script: DirectedScript, crew: Crew, *, status: dict[str, str | None] | None = None,
           **plan_kwargs) -> tuple[ShotPlan, list[str]]:
    status = status if status is not None else tool_status()
    draft = plan_shots(script, status=status, **plan_kwargs)
    log: list[str] = []
    shape = json_check(ShotPlan)

    def check(text: str) -> str | None:
        problem = shape(text)
        if problem:
            return problem
        return timeline_problem(ShotPlan.model_validate(parse_json(text)), draft)

    res = crew.dispatch("shot_plan", shot_plan_brief(script, draft, status), check=check,
                        review=False)
    log += res.log
    plan = draft
    if not res.ok:
        log.append("Kept the rule-based plan: the lead's plan didn't fit the timeline.")
    if res.ok:
        lead_plan = ShotPlan.model_validate(parse_json(res.text))
        # The lead may not move the music or the beat grid.
        plan = lead_plan.model_copy(update={"genre": draft.genre, "music": draft.music,
                                            "bpm": draft.bpm,
                                            "beats": draft.beats, "width": draft.width,
                                            "height": draft.height, "fps": draft.fps})
        for s in plan.shots:
            s.worker = s.worker or "opus"
            before = next((d.base.stage for d in draft.shots if d.index == s.index), None)
            stage_pick.follow_set(s, before)
    plan = enforce(plan, status)
    for shot in plan.shots:
        base = shot.base
        if base.tool in PICTURE_TOOLS:
            r = crew.dispatch("picture_prompt", (
                "Write one picture prompt for a 9:16 video frame. Name the look precisely "
                "(where the light comes from, what glows, what reflects, the lens), no vague "
                "words like realistic or cinematic, no real people, no text in the image. "
                f"Subject: {base.text}. Claim it must show: "
                f"{script.beats[shot.beat].claim if shot.beat is not None else ''}. "
                "Reply with the prompt only."))
            log += r.log
            if r.ok:
                base.prompt, shot.worker = r.text.strip(), r.worker
        if base.tool == "card" and len(base.text.split()) > 6:
            r = crew.dispatch("card_text", (
                "Shorten this on-screen line to 6 words or fewer, same meaning, plain words, "
                f"no dash. Reply with the line only.\n{base.text}"),
                check=lambda t: None if 0 < len(t.split()) <= 6 else "more than 6 words")
            log += r.log
            if r.ok:
                base.text, shot.worker = r.text.strip(), r.worker
    return plan, log
