"""No test asks the real `agy`, `codex` or `claude` on this computer anything, or uses a plan."""
import shutil
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def no_real_signins(tmp_path):
    from ugc.director import signin

    find = signin.find

    def only_stand_ins(binary, which=shutil.which, **kw):
        path = find(binary, which, **kw)
        real = which is shutil.which and path and not Path(path).is_relative_to(tmp_path)
        return None if real else path

    # Its own MonkeyPatch, so a test that calls `monkeypatch.undo()` can't bring the real tools back.
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("UGC_SIGNIN_CREW", "0")
        patch.setattr(signin, "_usual_places", lambda _b: [])
        patch.setattr(signin, "find", only_stand_ins)
        signin.forget()
        yield
        signin.forget()
