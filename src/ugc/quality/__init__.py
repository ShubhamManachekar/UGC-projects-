"""House quality rules: one list that the writer, director, blind reviewers and inspectors all
work from, plus code that measures the rules a machine can check.

Taken from the best reference reels (see docs/reel-insights.md): a hook that lands in under
3.5 seconds, a new scene every 2-4 seconds, cuts on the beat with a sound on each cut, one
locked palette with readable contrast, short on-screen text, platform-safe layout, -14 LUFS.

`measured` rules are checked in code from the script, the timeline and the render.
`judged` rules are checked by the model reviewers and inspectors, who get this list verbatim.
docs/quality-rules.md is generated from RULES (tests keep the two the same).
"""
from __future__ import annotations

from .checks import (
    Palette,
    _r,
    check_delivery,
    check_music,
    check_opening,
    check_render,
    check_script,
    check_style,
    check_timeline,
    check_voice_start,
    contrast_ratio,
    report,
)
from .rules import (
    BY_ID,
    RULES,
    SAFE_BOTTOM_PX,
    SAFE_TOP_PX,
    TARGET_LUFS,
    QualityReport,
    Rule,
    RuleResult,
    rules_markdown,
    rules_prompt,
)

__all__ = [
    "BY_ID", "RULES", "SAFE_BOTTOM_PX", "SAFE_TOP_PX", "TARGET_LUFS", "Palette", "QualityReport",
    "Rule", "RuleResult", "_r", "check_delivery", "check_music", "check_opening", "check_render",
    "check_script", "check_style", "check_timeline", "check_voice_start", "contrast_ratio",
    "report", "rules_markdown", "rules_prompt",
]
