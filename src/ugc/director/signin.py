"""Your own sign-ins on this PC: is each tool installed, is it signed in, and start its sign-in.

Each provider's own command-line tool does the signing in and keeps the credentials. This file
only finds the tool, runs its documented status command and starts its documented login command.
It never opens, copies or prints a credential, and it doesn't keep what the status command says.

| account | tool | signed in? | sign in |
| Gemini  | Google Antigravity, `agy` | `agy login --status`, exit 0 | `agy login` |
| ChatGPT | OpenAI Codex, `codex`     | `codex login status`, exit 0 | `codex login` |
| Claude  | Claude Code, `claude`     | `claude auth status`, exit 0 | `claude auth login` |
"""
from __future__ import annotations

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import config
from ..utils import kill_tree

CHECK_SECONDS = 25                # a status command that takes longer is stuck
KEEP_SECONDS = 60                 # one answer serves every question asked within a minute
# Windows refuses a longer command line. Only agy gets its prompt that way.
MAX_COMMAND = 32000


@dataclass(frozen=True)
class Account:
    id: str
    name: str                     # what the screens call it
    tool: str                     # the program behind it
    bin_key: str                  # its setting in config/providers.yaml, and the default
    binary: str
    status: tuple[str, ...]
    login: tuple[str, ...]
    install: str                  # one command, for a terminal
    install_windows: str
    drop: tuple[str, ...]         # keys that would switch the tool from your plan to a bill


ACCOUNTS: dict[str, Account] = {a.id: a for a in [
    Account("gemini", "Gemini", "Google Antigravity", "agy_bin", "agy", ("login", "--status"), ("login",),
            "curl -fsSL https://antigravity.google/cli/install.sh | bash",
            "winget install -e --id Google.AntigravityCLI", ("GEMINI_API_KEY", "GOOGLE_API_KEY")),
    Account("chatgpt", "ChatGPT", "OpenAI Codex", "codex_bin", "codex", ("login", "status"), ("login",),
            "npm install -g @openai/codex", "npm install -g @openai/codex", ("OPENAI_API_KEY", "CODEX_API_KEY")),
    Account("claude", "Claude", "Claude Code", "claude_bin", "claude", ("auth", "status"), ("auth", "login"),
            "npm install -g @anthropic-ai/claude-code", "npm install -g @anthropic-ai/claude-code",
            ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")),
]}
BY_BINARY = {a.binary: a for a in ACCOUNTS.values()}


# ── the off switch ────────────────────────────────────────────────────────────

def _switch_file() -> Path:
    return config.workspace() / "signins.json"


def switched_off() -> set[str]:
    """The accounts you switched off in the app."""
    try:
        data = json.loads(_switch_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(a) for a in data.get("off", [])} if isinstance(data, dict) else set()


def switch(account: str, on: bool) -> None:
    off = switched_off() - {account} if on else switched_off() | {account}
    path = _switch_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"off": sorted(off & set(ACCOUNTS))}), encoding="utf-8")
    os.replace(tmp, path)


# ── finding and running a tool ────────────────────────────────────────────────

def _usual_places(binary: str) -> list[str]:
    """Where the Windows installers put these tools. A tool installed while this app was open
    isn't on its PATH yet."""
    home, local = os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")
    found = [rf"{home}\npm\{binary}.cmd"] if home else []
    if local:
        found.append(rf"{local}\Microsoft\WinGet\Links\{binary}.exe")
        found += sorted(glob.glob(rf"{glob.escape(local)}\Microsoft\WinGet\Packages\*\{binary}.exe"))
    found.append(str(Path.home() / ".local" / "bin" / f"{binary}.exe"))
    return found


def find(binary: str, which: Callable[[str], str | None] = shutil.which, *,
         windows: bool = sys.platform == "win32") -> str | None:
    """The full path to start `binary` with, or None.

    On Windows a tool from npm is `codex.cmd`. `shutil.which` finds it, but Windows can't start
    it by the bare name `codex`, so the path it found is what has to be run. npm also leaves a
    Unix script called just `codex` beside it, which some Python versions find first."""
    path = which(binary)
    if not windows:
        return path
    runs = (".exe", ".cmd", ".bat", ".com")
    if path and not path.lower().endswith(runs):
        path = next((path + ext for ext in runs if Path(path + ext).is_file()), None)
    return path or next((p for p in _usual_places(binary) if Path(p).is_file()), None)


def clean_env(*drop: str) -> dict[str, str]:
    """This process's environment without the keys named, so the tool uses its sign-in."""
    return {k: v for k, v in os.environ.items() if k not in drop}


def _stop(proc: subprocess.Popen) -> None:
    if sys.platform == "win32":
        kill_tree(proc)
    else:
        proc.terminate()                          # codex's wrapper passes this on to the real program
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.kill()
    try:
        proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:             # something it started still holds the output open
        pass


def run(cmd: list[str], *, input: str | None = None, timeout: float | None = None,
        **kw: Any) -> subprocess.CompletedProcess:
    """`subprocess.run` for these tools: always UTF-8, no waiting for typing, and on a timeout
    the real program is stopped too. On Windows the plain version stops only the `.cmd` wrapper
    and then waits for the real program for ever. The tool stays in this process's group, so
    stopping a job in the app stops it as well."""
    for name in ("capture_output", "text", "check"):
        kw.pop(name, None)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", **kw)
    try:
        out, err = proc.communicate(input, timeout=timeout)
    except BaseException:
        _stop(proc)
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


# ── is it signed in? ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class State:
    state: str                    # ready | signed_out | with_key | missing | off | unclear
    why: str = ""                 # empty when ready

    @property
    def ready(self) -> bool:
        return self.state == "ready"


_known: dict[tuple[str, str], tuple[float, State]] = {}


def forget(account: str = "") -> None:
    """Ask the tools again next time."""
    for key in [k for k in _known if not account or k[0] == account]:
        _known.pop(key, None)


def _uses_key(account: str, said: str) -> bool:
    """Signed in, but with an API key: then it would send a bill and not use your plan."""
    if account == "claude":
        method = re.search(r'"authMethod"\s*:\s*"([^"]+)"', said)
        return bool(method) and method[1] not in ("claude.ai", "oauth_token")
    return bool(re.search(r"api[ _-]?key", said, re.IGNORECASE))


def _ask(acc: Account, path: str, runner: Callable[..., subprocess.CompletedProcess]) -> State:
    try:
        done = runner([path, *acc.status], timeout=CHECK_SECONDS, env=clean_env(*acc.drop))
    except subprocess.TimeoutExpired:
        return State("unclear", f"{acc.tool} didn't answer when asked if it's signed in")
    except OSError as exc:
        return State("unclear", f"{acc.tool} is installed but didn't start ({exc})")
    said = f"{done.stdout or ''}\n{done.stderr or ''}"
    if done.returncode != 0:
        return State("signed_out", f"{acc.tool} isn't signed in")
    if _uses_key(acc.id, said):
        return State("with_key", f"{acc.tool} is signed in with an API key, which is billed")
    return State("ready")


def state(account: str, cfg: dict | None = None, *, which: Callable[[str], str | None] = shutil.which,
          runner: Callable[..., subprocess.CompletedProcess] = run, switches: bool = True) -> State:
    """What stands between you and this account's tool. `switches=False` ignores the off switch."""
    from .crew import settings

    acc, cfg = ACCOUNTS[account], cfg or settings()
    if switches and not cfg.get("enabled", True):
        return State("off", "sign-in tools are switched off (crew_signin.enabled or UGC_SIGNIN_CREW)")
    if switches and account in switched_off():
        return State("off", f"you switched {acc.name} off in the app")
    path = find(str(cfg.get(acc.bin_key, acc.binary)), which)
    if path is None:
        return State("missing", f"{acc.tool} is not installed")
    at, known = _known.get((account, path), (0.0, None))
    if known is None or time.monotonic() - at > KEEP_SECONDS:
        known = _ask(acc, path, runner)
        _known[(account, path)] = (time.monotonic(), known)
    return known


def check_all() -> dict[str, State]:
    """Every account at once, because each tool takes a second or more to answer."""
    with ThreadPoolExecutor(len(ACCOUNTS)) as pool:
        return dict(zip(ACCOUNTS, pool.map(state, ACCOUNTS), strict=True))


def install_command(account: str) -> str:
    acc = ACCOUNTS[account]
    return acc.install_windows if sys.platform == "win32" else acc.install


# ── signing in ────────────────────────────────────────────────────────────────

def start_login(account: str, cfg: dict | None = None, *,
                which: Callable[[str], str | None] = shutil.which) -> subprocess.Popen:
    """Start the tool's own sign-in, which opens your browser. On Windows it gets a window of its
    own, so anything it asks can be read and answered there. What it prints isn't captured."""
    from .crew import settings

    acc, cfg = ACCOUNTS[account], cfg or settings()
    path = find(str(cfg.get(acc.bin_key, acc.binary)), which)
    if path is None:
        raise FileNotFoundError(f"{acc.tool} is not installed")
    extra: dict[str, Any] = {"start_new_session": True, "stdin": subprocess.DEVNULL,
                             "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        extra = {"creationflags": subprocess.CREATE_NEW_CONSOLE}
    return subprocess.Popen([path, *acc.login], env=clean_env(*acc.drop), **extra)
