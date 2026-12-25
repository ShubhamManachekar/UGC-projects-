"""What a step will probably cost, worked out before it runs.

Prices come from `config/providers.yaml` (the crew's model prices) and the provider pages the
README quotes. They are estimates: the real figure is counted from the tokens used and shown
when the step is done.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ..direction.models import DirectedScript
from ..utils import existing_path
from ..visuals.broll import wants_broll
from ..visuals.images import ON_YOUR_PLAN

INR_PER_USD = 85                 # the README's rate; providers bill in USD
GEMINI_IMAGE_USD = 0.034         # per 1K picture
CLIP_USD_PER_SEC = 0.10          # Gemini Omni Flash, 720p
CLIP_SECONDS = 8                 # the API picks the length; this is what we assume
EXTRA_PRICES = {"claude-sonnet-4-6": [3.0, 15.0], "claude-opus-4-8": [5.0, 25.0]}


class Estimate(BaseModel):
    paid: bool = False
    low_usd: float = 0.0
    high_usd: float = 0.0
    known: bool = True                   # False: the provider's price isn't known up front
    who: str = ""                        # who sends the bill
    plan: bool = False                   # no bill, but it uses up a subscription's limits
    lines: list[str] = Field(default_factory=list)

    @property
    def text(self) -> str:
        if self.plan:
            return "On your plan"
        if not self.paid:
            return "Free"
        if not self.known and not self.high_usd:
            return "Paid, price set by " + (self.who or "the provider")
        text = rupees(self.low_usd, self.high_usd)
        return text if self.known else f"{text} or more"

    def public(self) -> dict[str, Any]:
        return {**self.model_dump(), "text": self.text}


def rupees(low: float, high: float | None = None) -> str:
    lo = _round(low * INR_PER_USD)
    hi = _round((high if high is not None else low) * INR_PER_USD)
    return f"about ₹{lo}" if lo == hi else f"about ₹{lo}-{hi}"


def _round(value: float) -> int:
    return max(1, round(value))


def prices() -> dict[str, list[float]]:
    from ..studio.llm import crew_config

    return {**EXTRA_PRICES, **crew_config()["prices"]}


def _calls(model: str, n: int, tokens_in: int, tokens_out: int) -> float:
    p_in, p_out = prices().get(model, [5.0, 25.0])
    return n * (tokens_in * p_in + tokens_out * p_out) / 1_000_000


def quick_script() -> Estimate:
    from .. import config

    model = config.providers().get("script", {}).get("model", "claude-sonnet-4-6")
    return Estimate(paid=True, who="Anthropic", low_usd=_calls(model, 1, 2500, 1800),
                    high_usd=_calls(model, 2, 4000, 2500),
                    lines=["One writer. A second try only if the first draft breaks a rule."])


def crew_script() -> Estimate:
    from ..studio.llm import crew_config

    cfg = crew_config()
    lead, worker = cfg["director_model"], cfg["worker_model"]
    reviewers, rounds = int(cfg["blind_reviewers"]), int(cfg["max_revisions"]) + 1
    plan = _calls(worker, 1, 3500, 2500) + _calls(lead, 1, 5000, 2500)
    one = (_calls(worker, 1, 6000, 3000) + _calls(worker, reviewers, 4000, 1800)
           + _calls(lead, 1, 9000, 2000))
    return Estimate(paid=True, who="Anthropic", low_usd=plan + one, high_usd=plan + rounds * one,
                    lines=[f"One director and {reviewers + 2} helpers.",
                           f"Up to {rounds} drafts, until the director is happy."])


def inspection(shots: int) -> Estimate:
    from ..studio.llm import crew_config

    cfg = crew_config()
    base = (_calls(cfg["worker_model"], 1 + shots, 4500, 700) + _calls(cfg["director_model"], 1, 12000, 2000))
    return Estimate(paid=True, who="Anthropic", low_usd=base * 0.7, high_usd=base * 1.5,
                    lines=[f"Looks at one frame from each of your {shots} shots, then gives a verdict."])


def on_your_plan(n: int) -> str:
    return (f"{n} through your own sign-in: no bill, about {2 * n} minutes, and it counts toward "
            "your plan's limits.")


def pictures(script: DirectedScript, *, provider: str, clips: bool, have: set[int],
             only: list[int] | None = None) -> Estimate:
    """Mirrors which shots `fill_broll` would draw, and with what."""
    paid_pics = paid_clips = free = 0
    for i, beat in enumerate(script.beats):
        if only is not None and i not in only:
            continue
        if beat.visual in ("face", "screen") or (not beat.visual and not wants_broll(beat.kind)):
            continue
        if i in have and only is None:
            continue
        drawn = beat.visual == "slide" or (beat.visual == "motion" and beat.motion is not None)
        if drawn or provider == "local":
            free += 1
            continue
        own = existing_path(beat.broll)
        if own and own.is_file():
            continue
        paid_pics += 1
        paid_clips += provider not in ON_YOUR_PLAN and bool(clips or beat.visual == "clip")
    lines = []
    if free:
        lines.append(f"{free} made on this PC, free.")
    if paid_pics and provider in ON_YOUR_PLAN:
        return Estimate(plan=True, lines=[*lines, on_your_plan(paid_pics)])
    if paid_pics:
        lines.append(f"{paid_pics} AI picture{'s' if paid_pics > 1 else ''} from "
                     f"{'Gemini' if provider == 'gemini' else 'OpenAI'}.")
    if paid_clips:
        lines.append(f"{paid_clips} turned into moving clips by Gemini, "
                     f"counted as {CLIP_SECONDS} seconds each.")
    if not lines:
        lines.append("Every shot that needs a picture has one.")
    usd = paid_clips * CLIP_SECONDS * CLIP_USD_PER_SEC
    known = provider != "openai" or not paid_pics
    if provider == "gemini":
        usd += paid_pics * GEMINI_IMAGE_USD
    who = {"gemini": "Google", "openai": "OpenAI"}.get(provider, "")
    return Estimate(paid=bool(paid_pics or paid_clips), low_usd=usd, high_usd=usd, known=known,
                    who=who, lines=lines)
