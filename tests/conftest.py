"""No test asks the real `agy`, `codex` or `claude` on this computer anything, or uses a plan."""
import pytest


@pytest.fixture(autouse=True)
def no_real_signins(monkeypatch):
    from ugc.director import signin

    monkeypatch.setenv("UGC_SIGNIN_CREW", "0")
    signin.forget()
    yield
    signin.forget()
