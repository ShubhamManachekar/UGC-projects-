"""A small web server for this computer only.

It listens on 127.0.0.1, never the network. Every request needs the cookie that `ugc app` sets
when it opens your browser, the address must be localhost, and changes must come from the
app's own page, so another website open in the same browser can't drive it.
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import sys
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from .. import config
from . import plain, videos
from .api import App, Refused

STATIC = Path(__file__).with_name("static")
HOST, PORT = "127.0.0.1", 8765
MAX_JSON = 2 * 1024 * 1024
MAX_UPLOAD = 4 * 1024 * 1024 * 1024
COOKIE = "ugc_app"
SERVED = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
          ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".woff2": "font/woff2",
         ".mp4": "video/mp4", ".svg": "image/svg+xml", ".webp": "image/webp"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' blob: data:; "
       "media-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"          # on Windows it would let two apps share a port

    def __init__(self, port: int = PORT, app: App | None = None):
        super().__init__((HOST, port), Handler)
        self.app = app or App()
        self.token = secrets.token_urlsafe(24)

    def handle_error(self, request: Any, client_address: Any) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):       # a closed tab is no trouble
            super().handle_error(request, client_address)

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def link(self) -> str:
        return f"http://{HOST}:{self.port}/open?k={self.token}"


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "ugc", ""

    def log_message(self, *_args: Any) -> None:            # the terminal stays quiet
        pass

    def do_GET(self) -> None:
        self._handle("GET")

    def do_HEAD(self) -> None:
        self._handle("HEAD")

    def do_POST(self) -> None:
        self._handle("POST")

    def do_PUT(self) -> None:
        self._handle("PUT")

    def do_PATCH(self) -> None:
        self._handle("PATCH")

    def do_DELETE(self) -> None:
        self._handle("DELETE")

    # ── every request ─────────────────────────────────────────────────────────

    def _handle(self, method: str) -> None:
        url = urlsplit(self.path)
        path, query = unquote(url.path), {k: v[-1] for k, v in parse_qs(url.query).items()}
        self._body_read = False
        try:
            if not self._local():
                return self._json({"error": "This app only answers on this computer."}, 403)
            if path == "/open" and method == "GET":
                return self._open(query.get("k", ""))
            if not self._signed_in():
                return self._page_closed()
            if method not in ("GET", "HEAD") and not self._own_page():
                return self._json({"error": "That request didn't come from the app's own page."}, 403)
            if path.startswith("/api/"):
                return self._api(method, path[5:].strip("/"), query)
            if path.startswith("/files/"):
                return self._video_file(path[7:])
            return self._static(path)
        except Refused as exc:
            self._json({"error": str(exc), **exc.more}, exc.code)
        except videos.NotFound:
            self._json({"error": "That isn't here any more."}, 404)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001  the page shows it in plain words
            said = plain.explain(f"{type(exc).__name__}: {exc}")
            self._json({"error": f"{said['what']} {said['todo']}", "detail": said["detail"]}, 500)

    def _local(self) -> bool:
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.port}", f"localhost:{self.server.port}")

    def _signed_in(self) -> bool:
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        return bool(cookie) and secrets.compare_digest(cookie.value, self.server.token)

    def _own_page(self) -> bool:
        return self.headers.get("Origin", "") == f"http://{self.headers.get('Host', '')}"

    def _open(self, key: str) -> None:
        if not secrets.compare_digest(key.encode(), self.server.token.encode()):
            return self._page_closed()
        self._drain()
        self.send_response(303)
        self.send_header("Location", "/")
        self.send_header("Set-Cookie", f"{COOKIE}={self.server.token}; HttpOnly; SameSite=Strict; Path=/")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _page_closed(self) -> None:
        terminal = "" if config.PACKAGED else ", or run <b>ugc app</b> in a terminal"
        self._send(403, ("<!doctype html><meta charset=utf-8><title>UGC</title><p>Open the app again from its "
                         f"icon{terminal}. This page belongs to an earlier start.").encode(),
                   "text/html; charset=utf-8")

    # ── api ───────────────────────────────────────────────────────────────────

    def _api(self, method: str, path: str, query: dict[str, str]) -> None:
        app, parts = self.server.app, path.split("/")
        match (method, *parts):
            case ("GET", "boot"):
                return self._json(app.boot())
            case ("GET", "services"):
                return self._json(app.services(fresh=query.get("fresh") == "1"))
            case ("POST", "accounts", account, "connect"):
                return self._json(app.connect(account))
            case ("GET", "accounts", account):
                return self._json(app.connecting(account))
            case ("POST", "accounts", account, "use"):
                return self._json(app.use_account(account, self._data().get("on") is True))
            case ("GET", "videos"):
                return self._json(app.list_videos())
            case ("POST", "videos"):
                data = self._data()
                return self._json(app.create_example() if data.get("example") else app.create(data), 201)
            case ("GET", "videos", vid):
                return self._json(app.view(vid))
            case ("PATCH", "videos", vid):
                return self._json(app.patch(vid, self._data()))
            case ("DELETE", "videos", vid):
                return self._json(app.delete(vid))
            case ("PUT", "videos", vid, "script"):
                return self._json(app.put_script(vid, self._data()))
            case ("PATCH", "videos", vid, "shots", n) if n.isdigit():
                return self._json(app.set_shot(vid, int(n), self._data()))
            case ("POST", "videos", vid, "paste"):
                return self._json(app.paste_script(vid, str(self._data().get("text", ""))))
            case ("POST", "videos", vid, "blank"):
                return self._json(app.blank_script(vid))
            case ("PUT", "mascot", "pack"):
                target = app.pack_target(query.get("name", ""))
                self._receive(target)
                return self._json(app.pack_added(target))
            case ("PUT", "videos", vid, "files", kind):
                return self._upload(vid, kind, query)
            case ("DELETE", "videos", vid, "files", kind):
                return self._json(app.remove_upload(vid, kind, _int(query.get("shot"))))
            case ("POST", "videos", vid, "quote"):
                data = self._data()
                return self._json(app.quote(vid, str(data.get("step")), data.get("options") or {}))
            case ("POST", "videos", vid, "run"):
                data = self._data()
                return self._json(app.run(vid, str(data.get("step")), data.get("options") or {},
                                          accept_usd=data.get("accept_usd")), 202)
            case ("GET", "jobs"):
                return self._json(app.jobs.list())
            case ("GET", "jobs", jid):
                return self._json({**app.jobs.get(jid), "log": app.jobs.log(jid)})
            case ("POST", "jobs", jid, "stop"):
                return self._json(app.jobs.stop(jid))
            case ("POST", "open"):
                data = self._data()
                return self._json(app.open_on_pc(str(data.get("what")), str(data.get("video", "")), data.get("take")))
            case ("POST", "close"):
                self._json({"closing": True})
                threading.Thread(target=self._shut, daemon=True).start()
                return None
        return self._json({"error": "Unknown request."}, 404)

    def _shut(self) -> None:
        self.server.app.close()
        self.server.shutdown()

    def _data(self) -> dict[str, Any]:
        size = _int(self.headers.get("Content-Length")) or 0
        if size > MAX_JSON:
            raise Refused("That's too long.", code=413)
        raw = self.rfile.read(size)
        self._body_read = True
        try:
            data = json.loads(raw or b"{}")
        except ValueError as exc:
            raise Refused("That request couldn't be read.") from exc
        if not isinstance(data, dict):
            raise Refused("That request couldn't be read.")
        return data

    def _receive(self, target: Path) -> None:
        """Write the request's file beside its place, then swap it in."""
        size = _int(self.headers.get("Content-Length")) or 0
        if size <= 0:
            raise Refused("That file is empty.")
        if size > MAX_UPLOAD:
            raise Refused("That file is over 4 GB. Export a smaller copy.", code=413)
        part = target.with_name(target.name + ".part")
        try:
            left = size
            with part.open("wb") as fh:
                while left:
                    chunk = self.rfile.read(min(1 << 20, left))
                    if not chunk:
                        raise ConnectionResetError
                    fh.write(chunk)
                    left -= len(chunk)
            self._body_read = True
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)

    def _upload(self, vid: str, kind: str, query: dict[str, str]) -> None:
        target = self.server.app.upload_target(vid, kind, query.get("name", ""))
        self._receive(target)
        self._json(self.server.app.uploaded(vid, kind, target, shot=_int(query.get("shot")),
                                            license=query.get("license", ""), credit=query.get("credit", "")))

    # ── files ─────────────────────────────────────────────────────────────────

    def _static(self, path: str) -> None:
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        file = (STATIC / name).resolve()
        if not file.is_relative_to(STATIC.resolve()) or not file.is_file():
            return self._json({"error": "Not found."}, 404)
        cache = "public, max-age=31536000" if file.suffix in (".woff2", ".ttf") else "no-cache"
        self._send(200, file.read_bytes(), _type(file), cache)

    def _video_file(self, rest: str) -> None:
        vid, _, rel = rest.partition("/")
        base = videos.get(vid).dir.resolve()
        file = (base / rel).resolve()
        if not file.is_relative_to(base) or file.suffix.lower() not in SERVED or not file.is_file():
            raise videos.NotFound(rel)
        size, start, end = file.stat().st_size, 0, None
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            if m[1]:
                start, end = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
            else:
                start, end = max(0, size - int(m[2])), size - 1
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(200 if end is None else 206)
        stop = size - 1 if end is None else end
        if end is not None:
            self.send_header("Content-Range", f"bytes {start}-{stop}/{size}")
        self.send_header("Content-Type", _type(file))
        self.send_header("Content-Length", str(stop - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command == "HEAD":
            return None
        with file.open("rb") as fh:
            fh.seek(start)
            left = stop - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 18, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)
        return None

    # ── replies ───────────────────────────────────────────────────────────────

    def _json(self, data: Any, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _drain(self) -> None:
        """A body nobody read would be taken for the next request, so drop the connection."""
        if (_int(self.headers.get("Content-Length")) or 0) > 0 and not self._body_read:
            self.close_connection = True

    def _send(self, code: int, body: bytes, kind: str, cache: str = "no-store") -> None:
        self._drain()
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", cache),
                            ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer")):
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _type(file: Path) -> str:
    kind = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    return f"{kind}; charset=utf-8" if kind.startswith("text/") else kind


# ── starting ──────────────────────────────────────────────────────────────────

def _note() -> Path:
    return config.workspace() / ".app.json"


def already_open() -> str | None:
    """The link of an app that is already running, so a second click opens the same one."""
    import requests

    data = videos.read_json(_note()) or {}
    link = str(data.get("link", ""))
    if not re.fullmatch(r"http://127\.0\.0\.1:\d+/open\?k=[\w-]+", link):
        return None
    try:
        session = requests.Session()
        session.trust_env = False                       # never send this through a proxy
        ok = session.get(link, timeout=1.5, allow_redirects=False).status_code == 303
    except requests.RequestException:
        return None
    return link if ok else None


def start(port: int = PORT) -> Server:
    """The next free port from `port` up."""
    for candidate in [*range(port, port + 20), 0]:
        try:
            server = Server(candidate)
            break
        except OSError:
            continue
    else:
        raise RuntimeError("No free port for the app.")
    videos.write_json(_note(), {"link": server.link, "pid": os.getpid()})
    try:
        _note().chmod(0o600)
    except OSError:
        pass
    return server


def forget() -> None:
    _note().unlink(missing_ok=True)
