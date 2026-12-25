"""Reel 19: name the look (lighting techniques) instead of asking for "realistic"."""
from pathlib import Path

import pytest

from ugc.direction.writer import load_outline
from ugc.quality import check_script
from ugc.visuals import images
from ugc.visuals.look import LOOKS, look_terms, strip_vague, vague_words, with_look

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "free_tools_listicle.yaml"


def test_finds_and_strips_empty_adjectives():
    assert vague_words("A cinematic, realistic night street, 4K, cinematic") == ["cinematic", "realistic", "4k"]
    assert vague_words("Neon fish sign with bloom on a wet street") == []
    assert strip_vague("A cinematic, realistic night street, 4K") == "A night street"
    assert strip_vague("Logo grid, each stamped FREE") == "Logo grid, each stamped FREE"


def test_looks_replace_adjectives_with_techniques():
    p = with_look("A realistic night street", "neon_night")
    assert "realistic" not in p and "bloom" in p and "reflect" in p
    assert with_look("A realistic night street", "") == "A realistic night street"   # off by default
    assert all(len(v) >= 4 for v in LOOKS.values())
    with pytest.raises(ValueError, match="Unknown look"):
        look_terms("make it pop")


def test_gate_flags_vague_broll_notes():
    s = load_outline(EXAMPLE)
    assert {r.id: r.status for r in check_script(s)}["Q35"] == "pass"
    s.beats[1].broll = "cinematic shot of the editor, ultra realistic"
    res = {r.id: r for r in check_script(s)}
    assert res["Q35"].status == "fail" and "beat 2: cinematic, ultra realistic" in res["Q35"].detail


def test_paid_prompt_carries_the_look(tmp_path, monkeypatch):
    sent = {}
    monkeypatch.setattr(images, "pick_provider", lambda _p: "openai")
    monkeypatch.setattr(images, "openai_image", lambda prompt, out, **_: sent.setdefault("p", prompt) and out)
    cfg = {**images.visuals_config(), "look": "golden_hour"}
    images.generate_image("A realistic cafe table", tmp_path / "x.png", provider="openai", cfg=cfg)
    assert "realistic" not in sent["p"] and "low warm sun" in sent["p"]
