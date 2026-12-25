"""Measured rules on a shot plan: Q6 (cuts on the beat), Q36 (named technique), Q37 (camera)."""
from __future__ import annotations

from ..quality.rules import BY_ID, RuleResult
from ..visuals.look import vague_words
from .beatsync import on_beat_share
from .plan import ShotPlan


def _r(rule_id: str, ok: bool | None, detail: str = "") -> RuleResult:
    status = "skip" if ok is None else ("pass" if ok else "fail")
    return RuleResult(id=rule_id, title=BY_ID[rule_id].title, status=status, detail=detail)


def check_plan(plan: ShotPlan) -> list[RuleResult]:
    out: list[RuleResult] = []
    cuts = plan.cuts()
    if plan.beats and cuts:
        share = on_beat_share(cuts, plan.beats, 0.05)
        out.append(_r("Q6", share >= 0.8, f"{share:.0%} of cuts within 50 ms of a beat"))
    else:
        out.append(_r("Q6", None, "no beat grid"))

    if not plan.shows_labels:
        out.append(_r("Q36", None, f"a {plan.genre} shows no technique labels"))
    else:
        bad = [s.index + 1 for s in plan.shots
               if not s.technique or vague_words(s.technique) or not s.technique_note]
        out.append(_r("Q36", not bad, "every shot names its technique" if not bad else
                      f"shots {', '.join(map(str, bad))} have no precise technique name and line"))

    moves = [s.camera.move for s in plan.shots]
    runs = [i + 1 for i in range(2, len(moves)) if moves[i] == moves[i - 1] == moves[i - 2]]
    static = sum(1 for m in moves if m == "static")
    linear = [s.index + 1 for s in plan.shots if s.camera.move != "static" and
              s.camera.ease == "linear"]
    problems = []
    if runs:
        problems.append(f"same move three times ending at shot {runs[0]}")
    if moves and static / len(moves) > 1 / 3:
        problems.append(f"{static} of {len(moves)} shots locked off")
    if linear:
        problems.append(f"linear moves on shots {', '.join(map(str, linear))}")
    out.append(_r("Q37", not problems, "; ".join(problems) or
                  f"{len(set(moves))} different moves over {len(moves)} shots"))
    return out
