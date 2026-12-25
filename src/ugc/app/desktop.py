"""The app without a terminal, for the Windows app: `python -m ugc.app.desktop`.

"UGC studio.exe" (packaging/windows/Launcher.cs) starts this out of sight, shows an icon beside
the clock and talks to it in lines of text:

    this program says     open <link>   it is running, or was running already
                          error <text>  it can't start, and why, for the user
    the launcher says     open          show it in the browser again
                          close         stop what is running and end

When the launcher goes away for any reason its end of the pipe closes, and so does the app.
"""
from __future__ import annotations

import os
import sys
import threading
import traceback
import webbrowser
from pathlib import Path
from typing import TextIO

RUNNING_ELSEWHERE = 3           # exit code: another copy of the app has this folder open


def say(what: str, text: str) -> None:
    print(what, " ".join(text.split()), flush=True)


def folder_problem(home: Path) -> str | None:
    """Why this folder can't hold your videos, or None."""
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / f".ugc-check-{os.getpid()}"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        why = exc.strerror or type(exc).__name__
        return (f"The folder for your videos can't be used: {home} ({why}). If it's on another drive, connect that "
                "drive and open UGC studio again. To pick another folder, run the UGC studio installer again.")
    return None


def launcher_only() -> TextIO:
    """Keep the pipe from the launcher to ourselves. On Windows a program that is given a pipe
    somebody is already waiting on hangs as it starts, so everything started from here gets an
    empty input instead."""
    pipe = os.fdopen(os.dup(0), encoding="utf-8", errors="replace")
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)
    os.close(empty)
    return pipe


def listen(server, launcher: TextIO) -> None:
    """Do what the launcher says until it says close or is gone."""
    for line in launcher:
        if line.strip() == "open":
            show(server.link)
        elif line.strip() == "close":
            break
    server.app.close()
    server.shutdown()


def show(link: str) -> None:
    if not os.environ.get("UGC_NO_BROWSER"):
        webbrowser.open(link)


def main() -> int:
    from .. import config

    launcher = launcher_only()
    problem = folder_problem(config.home())
    if problem:
        say("error", problem)
        return 1
    from . import server

    link = server.already_open()
    if link:
        show(link)
        say("open", link)
        return RUNNING_ELSEWHERE
    srv = server.start()
    try:
        threading.Thread(target=listen, args=(srv, launcher), name="ugc-launcher", daemon=True).start()
        show(srv.link)
        say("open", srv.link)
        srv.serve_forever(poll_interval=0.3)
    finally:
        srv.app.close()
        srv.server_close()
        server.forget()
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:  # noqa: BLE001  there is no window to show a traceback in
        traceback.print_exc()
        from .plain import redact

        say("error", redact(f"UGC studio couldn't start: {type(exc).__name__}: {exc}"))
        code = 1
    # A thread may still be waiting for the launcher's next line, and must not keep this alive.
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)
