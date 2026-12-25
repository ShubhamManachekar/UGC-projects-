"""Crew (director + workers), sound design, visuals fallback and sign-in helpers, with no network."""
import json
import shutil
import types
from pathlib import Path

import pytest

from ugc import auth
from ugc.direction.writer import load_outline
from ugc.editor import Style, edit
from ugc.editor.sfx import SOUNDS, design, synth
from ugc.editor.timeline import plan_beats
from ugc.studio import LLM, Crew, Ledger
from ugc.studio.inspect import parse_black, parse_freezes, parse_max_volume, parse_true_peak
from ugc.studio.roles import BlindReview, script_as_text
from ugc.visuals import images

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
CHANNEL = {"display_name": "Test", "niche": "tools", "tone": "plain", "max_duration_sec": 60}
PERSONA = {"description": "synthetic presenter"}
POLICY = {"blocked_terms": [], "max_hashtags": 10}


def _script(hook: str) -> dict:
    s = load_outline(EXAMPLE)
    s.beats[0].vo = hook
    return json.loads(s.model_dump_json())


class FakeClient:
    """Answers each crew role by its system prompt; counts calls and what reviewers saw."""

    def __init__(self, approve_on: int = 2):
        self.approve_on, self.round, self.calls, self.reviewer_inputs = approve_on, 1, [], []
        self.beta = types.SimpleNamespace(messages=types.SimpleNamespace(create=self.create))
        self.messages = types.SimpleNamespace(create=self.create)

    def answer(self, system: str, text: str) -> dict:
        if system.startswith("You are the hook and flow planner"):
            return {"hooks": [{"text": "Three free tools.", "formula": "number", "why": "x"}],
                    "flow": [{"kind": "hook", "purpose": "hook", "seconds": 2}], "open_loop": "the last one"}
        if system.startswith("You are the creative director. You do not write"):
            return {"chosen_hook": "Three free tools.", "why_this_hook": "short",
                    "flow": [{"kind": "hook", "purpose": "hook", "seconds": 2}], "comment_keyword": "TOOLS"}
        if system.startswith("You are the script writer"):
            return _script("Three free tools that replace paid apps." if "revision notes" in text
                           else "Three tools that will make you rich overnight.")
        if system.startswith("You are a blind reviewer"):
            self.reviewer_inputs.append(text)
            return {"scores": {"hook": 7, "clarity": 8, "pacing": 7, "retention": 7, "cta": 8, "loops": 6},
                    "would_keep_watching_after_3s": True, "must_fix": []}
        if system.startswith("You are the creative director. You get the script"):
            ok = self.round >= self.approve_on
            self.round += 1
            return {"approve": ok, "reason": "r", "revision_notes": [] if ok else ["Drop the overclaim"]}
        if system.startswith("You are the visuals inspector"):
            return {"score": 8, "issues": []}
        if system.startswith("You are a frame inspector"):
            beat = int(text.split("Return beat=")[1].split(".")[0])
            return {"beat": beat, "headline_visible": True, "matches_script": True,
                    "text_readable": True, "overlaps_or_cutoffs": False}
        if system.startswith("You are the creative director doing the final check"):
            return {"ship": True, "summary": "ok"}
        raise AssertionError(system[:60])

    def create(self, **kw):
        msg = kw["messages"][-1]["content"]
        text = msg if isinstance(msg, str) else " ".join(b.get("text", "") for b in msg if b["type"] == "text")
        self.calls.append((kw["model"], kw["output_config"]["effort"], kw.get("fallbacks")))
        body = json.dumps(self.answer(kw["system"], text))
        usage = types.SimpleNamespace(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0)
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=body)],
                                     stop_reason="end_turn", model=kw["model"], usage=usage)


def test_crew_revises_until_director_approves():
    client = FakeClient(approve_on=2)
    crew = Crew(LLM(client=client))
    res = crew.write(channel_cfg=CHANNEL, persona_cfg=PERSONA, policy=POLICY, brief="free video tools")
    assert len(res.rounds) == 2 and res.approved
    assert res.script.beats[0].vo.startswith("Three free tools")
    models = {m for m, _, _ in client.calls}
    assert models == {"claude-opus-5-6", "claude-sonnet-5-6"}
    assert all(fb == "default" for _, _, fb in client.calls)          # refusal fallback on
    roles = crew.llm.ledger.by_role
    assert roles["director_brief"] == 1 and roles["director_decision"] == 2 and roles["blind_reviewer"] == 4


def test_blind_reviewers_see_only_the_script():
    client = FakeClient(approve_on=1)
    Crew(LLM(client=client)).write(channel_cfg=CHANNEL, persona_cfg=PERSONA, policy=POLICY,
                                   brief="SECRET-BRIEF free video tools")
    assert client.reviewer_inputs
    for seen in client.reviewer_inputs:
        assert "SECRET-BRIEF" not in seen and "Director" not in seen and "revision" not in seen


def test_ledger_prices_tokens():
    led = Ledger(prices={"a": [4.0, 20.0], "b": [2.0, 10.0]})
    u = types.SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=0)
    led.add("a", "director", u)
    led.add("b", "worker", u)
    assert led.cost_usd() == pytest.approx(4 + 2 + 2 + 1)


def test_refusal_raises_crew_error():
    from ugc.studio import CrewError

    client = FakeClient()
    client.create = lambda **kw: types.SimpleNamespace(content=[], stop_reason="refusal", model=kw["model"],
                                                       usage=None)
    client.beta.messages.create = client.create
    with pytest.raises(CrewError, match="declined"):
        LLM(client=client).ask(role="x", tier="worker", system="s", content="c")


def test_blind_review_average_includes_loops():
    r = BlindReview.model_validate({"scores": {"hook": 6, "clarity": 6, "pacing": 6, "retention": 6,
                                               "cta": 6, "loops": 0}, "would_keep_watching_after_3s": True})
    assert r.average == 5.0


def test_script_as_text_has_no_metadata():
    text = script_as_text(load_outline(EXAMPLE))
    assert "Says:" in text and "comment_keyword" not in text and "hook_style" not in text


def test_inspect_parsers():
    assert parse_black("black_start:1.0 black_end:1.5 black_duration:0.5") == [(1.0, 1.5)]
    assert parse_freezes("freeze_start: 2.0\nfreeze_end: 3.5", 10.0) == [(2.0, 3.5)]
    assert parse_max_volume("max_volume: -1.5 dB") == -1.5
    assert parse_true_peak("True peak:\n    Peak:       -1.2 dBFS") == -1.2


def test_auth_picks_api_key_then_reports(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert auth.google_headers() == {"x-goog-api-key": "k"}
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(auth.AuthError, match="API keys only"):
        auth.openai_headers()


def test_provider_choice_falls_back_to_local(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(auth, "has_google", lambda: False)
    assert images.pick_provider("auto") == "local"
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert images.pick_provider("auto") == "openai"


def test_gemini_image_reply_parsing():
    data = {"candidates": [{"content": {"parts": [{"text": "x"}, {"inlineData": {"data": "QUJD"}}]}}]}
    assert images.extract_gemini_image(data) == "QUJD"
    with pytest.raises(RuntimeError, match="SAFETY"):
        images.extract_gemini_image({"promptFeedback": {"blockReason": "SAFETY"}})


def test_omni_reply_parsing():
    from ugc.visuals.clips import find_video

    assert find_video({"output_video": {"uri": "u"}}) == {"uri": "u"}
    assert find_video({"outputs": [{"type": "text"}, {"type": "video", "data": "d"}]})["data"] == "d"


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_sound_design_synthesizes_and_places(tmp_path):
    s = load_outline(EXAMPLE)
    spans = plan_beats(s, 20.0, None)
    cues = design(spans, s, tmp_path)
    assert cues[0] == (0.0, "impact") and cues[-1][1] == "ding"
    assert all(Path(sp.sfx).is_file() for sp in spans if sp.sfx)
    for name in SOUNDS:
        assert synth(name, tmp_path / "all").stat().st_size > 1000


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_local_broll_cards_and_crew_inspection(tmp_path):
    from tests.test_editor import _make_footage
    from ugc.visuals.broll import fill_broll

    s = load_outline(EXAMPLE)
    br = fill_broll(s, tmp_path / "broll", provider="local")
    assert br.made and all(used == "local" for _, _, used in br.made)
    raw = _make_footage(tmp_path / "raw.mp4")
    res = edit(raw, br.script, tmp_path / "out", style=Style(template=s.template, sound_design=True),
               transcribe=False)
    assert any("Sound design" in n for n in res.notes)
    film = (res.openfilm_dir / "film.html").read_text()
    assert "<img id=\"broll" in film and "sfx_whoosh.wav" in film
    ins = Crew(LLM(client=FakeClient())).inspect(video=res.video, script=br.script, spans=res.spans,
                                                 work=tmp_path / "inspect")
    assert ins.verdict.ship and len(ins.frame_reports) == len(res.spans)
    assert ins.frames.width == 1080 and ins.audio.has_audio
