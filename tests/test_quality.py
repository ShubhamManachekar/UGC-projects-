"""House quality rules: the doc matches the code, prompts carry the rules, checks measure them."""
from pathlib import Path

from ugc.direction.writer import load_outline
from ugc.quality import (
    RULES,
    Palette,
    check_music,
    check_render,
    check_script,
    check_style,
    check_timeline,
    contrast_ratio,
    report,
    rules_markdown,
    rules_prompt,
)
from ugc.studio import roles
from ugc.studio.inspect import AudioChecks, FrameChecks

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "free_tools_listicle.yaml"


def test_doc_is_generated_from_rules():
    assert (ROOT / "docs" / "quality-rules.md").read_text(encoding="utf-8") == rules_markdown()
    assert len({r.id for r in RULES}) == len(RULES)


def test_every_role_gets_the_rules():
    for prompt in (roles.WRITER, roles.BLIND_REVIEWER, roles.DIRECTOR_DECIDE, roles.DIRECTOR_VERDICT):
        assert "Q1." in prompt and "Q30." in prompt
    for prompt in (roles.VISUALS_INSPECTOR, roles.FRAME_INSPECTOR):
        assert "Q14." in prompt and "Q1." not in prompt          # judged rules only
    assert roles.BLIND_REVIEWER.format(lens="x")                  # still formats cleanly
    assert "Q4" in rules_prompt(("judged",)) and "Q5" not in rules_prompt(("judged",))


def test_script_rules_pass_on_example_and_catch_problems():
    s = load_outline(EXAMPLE)
    assert all(r.status != "fail" for r in check_script(s))
    s.beats[0].vo = "So today I wanted to talk to you all about a few of my very favourite tools"
    s.beats[1].on_screen = "This headline is far too long to read"
    s.beats.append(s.beats[-1].model_copy())
    bad = {r.id for r in check_script(s) if r.status == "fail"}
    assert bad == {"Q1", "Q2", "Q3"}


def test_timeline_pace_beat_and_sound():
    beats = [i * 0.5 for i in range(40)]
    ok = check_timeline([0, 2.0, 4.0, 6.5], 9.0, beats=beats, sfx_at=[0, 2.0, 4.0, 6.5], caption_words=3)
    assert all(r.status == "pass" for r in ok)
    bad = {r.id: r for r in check_timeline([0, 2.23, 9.6], 10.0, beats=beats, sfx_at=[], caption_words=5)}
    assert bad["Q5"].status == "fail" and "longest 7.4s" in bad["Q5"].detail
    assert bad["Q6"].status == "fail" and bad["Q7"].status == "fail" and bad["Q11"].status == "fail"
    assert check_timeline([0, 1], 2.0)[1].status == "skip"         # no beat grid, no judgement


def test_contrast_and_palette():
    assert contrast_ratio("0xffffff", "0x000000") == 21.0
    assert contrast_ratio("#777777", "#ffffff") < 4.5
    good = check_style(Palette("0x0e0f13", ["0xffffff"], ["0xffd400"]), safe_top=200, safe_bottom=400)
    assert all(r.status == "pass" for r in good)
    bad = {r.id: r.status for r in check_style(
        Palette("0xffffff", ["0x999999"], ["0x111111", "0x222222", "0x333333", "0x444444"]), safe_top=80, safe_bottom=100)}
    assert bad == {"Q8": "fail", "Q9": "fail", "Q10": "fail"}


def test_render_and_music_rules():
    frames = FrameChecks(width=1080, height=1920, fps=30, duration=20, black=[(0, 0.5)], frozen=[])
    audio = AudioChecks(has_audio=True, lufs=-9.0, true_peak_db=-0.2)
    res = {r.id: r.status for r in check_render(frames, audio)}
    assert res == {"Q15": "fail", "Q16": "fail"}
    assert check_music("cc0")[0].status == "pass" and check_music("copyrighted")[0].status == "fail"
    rep = report(check_render(frames, audio), check_music("own"))
    assert rep.score == 33 and "Q16" in rep.summary()
