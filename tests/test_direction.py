"""Directed scripts, the director's review and the script writer's revise loop (no paid API)."""
import json
import sys
import types
from pathlib import Path

import pytest

from ugc.direction.breakdown import pacing, shots_from_cuts
from ugc.direction.models import Beat, BeatKind, DirectedScript, ReelBreakdown, Template
from ugc.direction.review import review_script
from ugc.direction.writer import load_outline, parse_json

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"


def _script(**kw) -> DirectedScript:
    beats = kw.pop("beats", None) or [
        Beat(kind=BeatKind.HOOK, vo="Three free tools that replace paid apps.", on_screen="3 FREE tools",
             shot="MCU push-in"),
        Beat(kind=BeatKind.ITEM, vo="Number one. OpenFilm edits for you.", on_screen="OpenFilm", shot="MCU"),
        Beat(kind=BeatKind.ITEM, vo="Number two. FFmpeg renders it.", on_screen="FFmpeg", shot="punch-in"),
        Beat(kind=BeatKind.CTA, vo="Comment TOOLS for the links.", on_screen="Comment TOOLS", shot="point"),
    ]
    return DirectedScript(title="t", beats=beats, caption="c", comment_keyword="TOOLS", **kw)


def test_example_outline_loads_and_passes_review():
    script = load_outline(EXAMPLE)
    assert script.template == Template.SPLIT_LISTICLE
    review = review_script(script)
    assert review.passed, review.summary()
    assert review.score >= 90


def test_counter_numbers_only_list_items():
    s = _script()
    assert [s.counter_for(i) for i in range(4)] == ["", "01/02", "02/02", ""]


def test_to_script_keeps_pipeline_fields():
    plain = _script().to_script()
    assert plain.hook.startswith("Three free tools")
    assert "Number two" in plain.voiceover
    assert plain.shot_list[0] == "MCU push-in"


def test_review_flags_weak_hook_missing_cta_and_overlong():
    long_vo = " ".join(["word"] * 200)
    s = _script(beats=[
        Beat(kind=BeatKind.HOOK, vo="Hey guys welcome back to my channel today we talk about tools"),
        Beat(kind=BeatKind.ITEM, vo=long_vo, on_screen="x"),
    ])
    review = review_script(s, max_duration_sec=30)
    text = review.summary()
    assert not review.passed
    assert "greeting" in text
    assert "over the 30s limit" in text
    assert "call to action" in text
    assert "at least 2 numbered items" in text


def test_review_checks_comment_keyword_in_cta():
    s = _script()
    s.beats[-1].vo = "Follow for more."
    assert "comment keyword" in review_script(s).summary()


def test_parse_json_handles_fences_and_prose():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Here you go: {"a": {"b": 2}} thanks') == {"a": {"b": 2}}
    with pytest.raises(ValueError):
        parse_json("no json here")


def test_shots_and_pacing():
    shots = shots_from_cuts([2.0, 4.0, 4.1, 9.0], 10.0)
    assert [(s.start, s.end) for s in shots] == [(0, 2), (2, 4), (4, 4.1), (4.1, 9), (9, 10)]
    avg, cpm, longest = pacing(shots, 10.0)
    assert avg == 2.0 and cpm == 24.0 and longest == 4.9


def test_style_notes_mentions_pacing_and_hook():
    bd = ReelBreakdown(source="x.mp4", duration_sec=30, width=1080, height=1920, fps=30,
                       avg_shot_sec=1.5, cuts_per_min=40, longest_shot_sec=3, hook_text="Stop paying")
    notes = bd.style_notes()
    assert "9:16" in notes and "avg shot 1.5s" in notes and "Stop paying" in notes


class _Reply:
    def __init__(self, text):
        self.content = [types.SimpleNamespace(type="text", text=text)]


def test_direct_script_revises_once_when_review_fails(monkeypatch):
    """The writer asks for one revision when the free review finds errors."""
    from ugc import config
    from ugc.direction import writer
    from ugc.safety import load_policy

    bad = {"title": "t", "template": "split_listicle",
           "beats": [{"kind": "hook", "vo": "Hey guys, in this video tools", "on_screen": "x"}]}
    good = json.loads(_script().model_dump_json())
    calls = []

    class FakeMessages:
        def create(self, **kw):
            calls.append(kw)
            return _Reply(json.dumps(bad if len(calls) == 1 else good))

    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda api_key: types.SimpleNamespace(messages=FakeMessages())
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    ch = config.channel("instagram")
    script, review = writer.direct_script(
        channel_cfg=ch, persona_cfg=config.persona("aria"), policy=load_policy("instagram"),
        brief="free video tools",
    )
    assert len(calls) == 2
    assert "director's review" in calls[1]["messages"][-1]["content"]
    assert review.passed
    assert script.items and script.beats[-1].kind == BeatKind.CTA


def test_direct_script_blocks_unsafe_brief_before_api(monkeypatch):
    from ugc import config
    from ugc.direction import writer
    from ugc.safety import SafetyError, load_policy

    fake = types.ModuleType("anthropic")
    fake.Anthropic = lambda api_key: pytest.fail("API must not be called")
    monkeypatch.setitem(sys.modules, "anthropic", fake)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    with pytest.raises(SafetyError):
        writer.direct_script(channel_cfg=config.channel("instagram"), persona_cfg=config.persona("aria"),
                             policy=load_policy("instagram"), brief="an nsfw reel")
