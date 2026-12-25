"""How each provider signs in. API keys are the default; OAuth only where the provider
officially supports it for the API this project calls.

- Claude (Anthropic API): ANTHROPIC_API_KEY, or a Claude Console sign-in made with
  `ant auth login`, which the Anthropic SDK picks up by itself. A Claude.ai subscription
  (Free/Pro/Max) login is NOT allowed in third-party apps like this one (Anthropic's
  Claude Code legal and compliance page), so it is not supported.
- Gemini (Google): GEMINI_API_KEY, or Google OAuth through Application Default Credentials
  (`gcloud auth application-default login --client-id-file=client_secret.json --scopes=...`),
  as in Google's "Authentication with OAuth" quickstart for the Gemini API.
- OpenAI: OPENAI_API_KEY only. "Sign in with ChatGPT" works for Codex, not for the Images API.

Tokens and keys live in .env or in each tool's own credential store, never in the repo.
"""
from __future__ import annotations

import os

from . import config

# Without a sign-in, Google's library goes looking for a Google Cloud server around this one. That
# takes about ten seconds each time and never finds one on a PC.
os.environ.setdefault("NO_GCE_CHECK", "true")

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/generative-language.retriever",
)


class AuthError(RuntimeError):
    pass


def google_headers() -> dict[str, str]:
    """Headers for generativelanguage.googleapis.com: API key first, then OAuth (ADC)."""
    key = config.env("GEMINI_API_KEY")
    if key:
        return {"x-goog-api-key": key}
    try:
        import google.auth
        import google.auth.transport.requests
    except ImportError as exc:
        raise AuthError("No GEMINI_API_KEY set. For Google sign-in instead, run "
                        "pip install -e '.[google]' and gcloud auth application-default login "
                        "(see README).") from exc
    try:
        creds, project = google.auth.default(scopes=list(GOOGLE_SCOPES))
        creds.refresh(google.auth.transport.requests.Request())
    except Exception as exc:  # google.auth raises several types
        raise AuthError(f"No GEMINI_API_KEY and no usable Google sign-in: {exc}") from exc
    headers = {"Authorization": f"Bearer {creds.token}"}
    quota = config.env("GOOGLE_CLOUD_PROJECT") or project
    if quota:
        headers["x-goog-user-project"] = quota
    return headers


def has_google() -> bool:
    if config.env("GEMINI_API_KEY"):
        return True
    try:
        import google.auth

        google.auth.default(scopes=list(GOOGLE_SCOPES))
        return True
    except Exception:  # noqa: BLE001  any failure means "not signed in"
        return False


def openai_headers() -> dict[str, str]:
    key = config.env("OPENAI_API_KEY")
    if not key:
        raise AuthError("OPENAI_API_KEY is not set. The OpenAI Images API takes API keys only.")
    return {"Authorization": f"Bearer {key}"}


def has_openai() -> bool:
    return bool(config.env("OPENAI_API_KEY"))


def anthropic_client():
    """Anthropic client from ANTHROPIC_API_KEY or an `ant auth login` Console profile."""
    import anthropic

    try:
        return anthropic.Anthropic()
    except Exception as exc:
        raise AuthError("No Claude credentials. Run `ant auth login` (Claude Console) or set "
                        "ANTHROPIC_API_KEY.") from exc


def status() -> dict[str, str]:
    """What `ugc doctor` shows for sign-in."""
    import shutil
    import subprocess

    claude = "api key" if config.env("ANTHROPIC_API_KEY") else "none"
    if claude == "none" and shutil.which("ant"):
        out = subprocess.run(["ant", "auth", "status"], capture_output=True, text=True, check=False)
        if "(active)" in out.stdout:
            claude = "console sign-in (ant)"
    google = "api key" if config.env("GEMINI_API_KEY") else ("google sign-in" if has_google() else "none")
    return {"claude": claude, "gemini": google, "openai": "api key" if has_openai() else "none"}
