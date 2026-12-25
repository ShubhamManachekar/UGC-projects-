"""A picture description or sound note is free text. However long or odd it is, it's never
mistaken for a file, and nothing crashes on it."""
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ugc.app import costs, services
from ugc.app.api import App
from ugc.cli import app as cli
from ugc.direction.models import Beat, BeatKind, DirectedScript, Template
from ugc.director.planner import picture_layers, plan_shots
from ugc.editor.openfilm_export import export_openfilm
from ugc.editor.overlays import broll_kind
from ugc.editor.sfx import design
from ugc.editor.timeline import plan_beats
from ugc.utils import existing_path
from ugc.visuals import broll

LONG = "An empty platform at night, wet stone, one teal lamp and a train that nobody drives. " * 8
ODD = [LONG, LONG + ".png", "क्या यह ट्रेन है? " * 40, 'Who? "Him" | <me> *', "line one\nline two", "a\0b", ""]


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("UGC_WORKSPACE", str(tmp_path / "content"))


def script(text=LONG):
    return DirectedScript(title="t", beats=[
        Beat(kind=BeatKind.HOOK, vo="Every night at 3:33 a train comes.", broll=text, visual="photo", sfx=text),
        Beat(kind=BeatKind.ITEM, vo="It is on no timetable.", broll=text, visual="clip", sfx=text)])


@pytest.mark.parametrize("text", ODD)
def test_free_text_is_not_a_file(text):
    assert existing_path(text) is None
    assert picture_layers(text) == [] and broll_kind(text) == ""


def test_real_files_and_folders_are_still_found(tmp_path):
    picture = tmp_path / "लोकल ट्रेन.png"
    picture.write_bytes(b"x")
    assert existing_path(str(picture)) == picture and existing_path(str(tmp_path)) == tmp_path
    assert picture_layers(str(picture)) == picture_layers(str(tmp_path)) == [str(picture)]
    assert broll_kind(str(picture)) == "image"


def test_a_long_description_becomes_the_picture_prompt():
    plan = plan_shots(script(), status={"antigravity_image": None})
    assert [s.base.prompt for s in plan.shots] == [LONG, LONG]


def test_plan_shots_command_takes_a_long_description(tmp_path):
    (tmp_path / "s.json").write_text(script().model_dump_json(), encoding="utf-8")
    result = CliRunner().invoke(cli, ["plan-shots", str(tmp_path / "s.json"), "--out", str(tmp_path / "plan.json")])
    assert result.exit_code == 0, result.output
    assert len(json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))["shots"]) == 2


def test_prices_and_pictures_take_a_long_description(tmp_path, monkeypatch):
    assert "2 AI pictures" in " ".join(costs.pictures(script(), provider="gemini", clips=False, have=set()).lines)
    monkeypatch.setattr(broll, "generate_image", lambda _p, out, **_k: (out, "local"))
    assert len(broll.fill_broll(script(), tmp_path, provider="local").made) == 2


def test_sounds_and_the_openfilm_project_take_long_text(tmp_path):
    made = script()
    spans = plan_beats(made, 6.0)
    design(spans, made, tmp_path / "work")
    assert all(s.sfx == "" or Path(s.sfx).is_file() for s in spans)
    footage = tmp_path / "me.mp4"
    footage.write_bytes(b"x")
    film = export_openfilm(out_dir=tmp_path / "film", footage=footage, keep=[(0, 6)], spans=spans, words=[],
                           script=made, template=Template.SPLIT_LISTICLE)
    assert film and not list((tmp_path / "film").rglob("broll_*"))


def test_the_app_takes_a_pasted_script_with_long_descriptions(monkeypatch):
    monkeypatch.setattr(services, "fresh", lambda *_a, **_k: [])
    app = App(owner=False)
    for style in ("pictures", "split_listicle"):
        vid = app.create({"brief": "a train", "style": style})["id"]
        view = app.paste_script(vid, script(LONG + ".png").model_dump_json())
        assert len(view["shots"]) == 2 and view["pictures"] == {}
        for step in ("pictures", "render"):
            app.quote(vid, step, {"provider": "local"})
