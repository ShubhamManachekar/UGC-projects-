"""Installs the finished installer on a Windows PC and uses it the way a person would.

    python try_it.py UGC-studio-1.2.3-setup.exe results [--before OLDER-setup.exe] [--blender blender.msi]

`--before` also puts the new version over that one, the way an update goes. `--blender` also installs
Blender as people get it from blender.org, and draws in 3D with it.
It needs only the installer: no copy of the project, and the app gets a PATH without Python, Node
or ffmpeg. Edge is driven with Selenium. Run it on a throw-away machine: it installs, updates and
uninstalls the app, and makes a pretend older setup in C:\\ugc.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import winreg
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

_ap = argparse.ArgumentParser()
_ap.add_argument("setup", type=Path)
_ap.add_argument("out", type=Path)
_ap.add_argument("--before", type=Path)
_ap.add_argument("--blender", type=Path)
ARGS = _ap.parse_args()
SETUP, OUT = ARGS.setup.resolve(), ARGS.out.resolve()
LOCAL = Path(os.environ["LOCALAPPDATA"])
WINDOWS = Path(os.environ["WINDIR"])
KEY = r"Software\UGC studio"
BASE = Path(os.environ["USERPROFILE"]) / "जाँच फ़ोल्डर with spaces"
APP, HOME = BASE / "UGC studio ऐप", BASE / "मेरे वीडियो"
OLD = Path(r"C:\ugc")
HINDI = ("[3:33 की लोकल] हर रात तीन बजकर तैंतीस पर एक लोकल आती है।\n\nटाइमटेबल में वह ट्रेन है ही नहीं।\n\n"
         "अगले भाग के लिए फॉलो करो।")
LONG = ("रात के तीन बजकर तैंतीस मिनट पर एक खाली रेलवे प्लेटफ़ॉर्म, गीला पत्थर, एक टिमटिमाती नीली बत्ती और धुंध में से आती हुई पुरानी "
        "लोकल ट्रेन, जिसे कोई नहीं चला रहा; क्या खिड़की में कोई है? ") * 5
results: list[tuple[bool, str, str]] = []


def check(name: str, ok: object, detail: object = "") -> None:
    results.append((bool(ok), name, str(detail)))
    print("PASS" if ok else "FAIL", name, detail, flush=True)


def bare_env(**more: str) -> dict[str, str]:
    """A PC without developer tools: Windows' own folders and nothing else on the PATH."""
    keep = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE",
            "HOMEPATH", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "PATHEXT",
            "COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "PUBLIC", "ALLUSERSPROFILE")
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    env["PATH"] = ";".join(str(WINDOWS / p) for p in ("System32", "", "System32/Wbem", "System32/WindowsPowerShell/v1.0"))
    return {**env, "UGC_NO_BROWSER": "1", **more}


def install(*args: str, timeout: int = 600, setup: Path = SETUP) -> int:
    log = OUT / f"setup-{len(list(OUT.glob('setup-*.log'))) + 1}.log"
    return subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={log}", *args],
                          env=bare_env(), timeout=timeout, check=False).returncode


def uninstall(app: Path) -> int:
    code = subprocess.run([str(app / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=False, timeout=300).returncode
    wait_for(lambda: not app.exists(), 30)          # it finishes from a copy of itself
    return code


def wait_for(ready, seconds: float, every: float = 0.25):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = ready()
        if found:
            return found
        time.sleep(every)
    return None


def registry(name: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def programs(folder: Path) -> list[str]:
    """Programs running from this folder."""
    said = subprocess.run(["powershell", "-NoProfile", "-Command",
                           ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
                            "Where-Object ExecutablePath | ForEach-Object { $_.ExecutablePath }")],
                          capture_output=True, check=False).stdout.decode("utf-8", "replace")
    return [p for p in said.splitlines() if p.lower().startswith(str(folder).lower() + "\\")]


def windows_of(folder: Path) -> list[str]:
    """Visible windows of programs in this folder: a black console flashing up would be one."""
    found: list[str] = []
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(window, _):
        if user.IsWindowVisible(ctypes.c_void_p(window)):
            pid, size, path = ctypes.c_ulong(), ctypes.c_ulong(1024), ctypes.create_unicode_buffer(1024)
            user.GetWindowThreadProcessId(ctypes.c_void_p(window), ctypes.byref(pid))
            handle = kernel.OpenProcess(0x1000, False, pid.value)
            if handle:
                kernel.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, path, ctypes.byref(size))
                kernel.CloseHandle(ctypes.c_void_p(handle))
            title = ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(ctypes.c_void_p(window), title, 256)
            if path.value.lower().startswith(str(folder).lower()) or (path.value.lower().endswith("conhost.exe") and "ugc" in title.value.lower()):
                found.append(f"{path.value} {title.value!r}")
        return True

    user.EnumWindows(each, None)
    return found


def fingerprint(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}


class Running:
    """The app, opened from its exe."""

    def __init__(self, app: Path, home: Path, **env: str):
        self.app, self.home, self.note = app, home, home / "content" / ".app.json"
        began = time.monotonic()
        self.proc = subprocess.Popen([str(app / "UGC studio.exe")], env=bare_env(**env), cwd=str(WINDOWS))
        found = wait_for(lambda: self.note.is_file() and self.note.read_text(encoding="utf-8").strip(), 90)
        self.seconds = time.monotonic() - began
        self.link = json.loads(found)["link"] if found else ""

    def quit(self) -> int:
        code = subprocess.run([str(self.app / "UGC studio.exe"), "--quit"], env=bare_env(), check=False, timeout=60).returncode
        self.proc.wait(30)
        return code

    def gone(self) -> bool:
        return bool(wait_for(lambda: not programs(self.app), 15)) and not self.note.exists()


class Browser:
    def __init__(self, link: str):
        options = webdriver.EdgeOptions()
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1280,1000")
        options.set_capability("ms:loggingPrefs", {"browser": "ALL"})
        driver = os.environ.get("EDGEWEBDRIVER")
        service = webdriver.EdgeService(str(Path(driver) / "msedgedriver.exe")) if driver else None
        self.web = webdriver.Edge(options=options, service=service) if service else webdriver.Edge(options=options)
        self.web.set_script_timeout(240)
        self.web.get(link)

    def find(self, css: str, text: str = "", seconds: float = 30):
        def look(_):
            for el in self.web.find_elements(By.CSS_SELECTOR, css):
                if text in el.text and el.is_displayed():
                    return el
            return False
        return WebDriverWait(self.web, seconds, ignored_exceptions=[Exception]).until(look, f"no {css} with {text!r}")

    def click(self, css: str, text: str = "", seconds: float = 30) -> None:
        def press(_):
            el = self.find(css, text, 2)
            self.web.execute_script("arguments[0].scrollIntoView({block: 'center'})", el)
            el.click()
            return True
        WebDriverWait(self.web, seconds, ignored_exceptions=[Exception]).until(press, f"couldn't click {css} {text!r}")

    def type(self, css: str, text: str) -> None:
        el = self.find(css)
        el.clear()
        el.send_keys(text)

    def ask(self, path: str, method: str = "GET", body: object = None) -> dict:
        said = self.web.execute_async_script(
            "const [p, m, b, done] = arguments; fetch('/api/' + p, {method: m, body: b === null ? undefined : JSON.stringify(b)})"
            ".then(async (r) => done([r.status, await r.text()])).catch((e) => done([0, String(e)]))", path, method, body)
        if not 200 <= said[0] < 300:
            raise RuntimeError(f"{method} {path}: {said}")
        return json.loads(said[1])

    def put(self, path: str, file: Path) -> dict:
        """Give the app a file the way the page does, through a real file picker input."""
        self.web.execute_script("const i = document.createElement('input'); i.type = 'file'; i.id = 'try-it'; document.body.append(i)")
        self.web.find_element(By.ID, "try-it").send_keys(str(file))
        said = self.web.execute_async_script(
            "const [p, done] = arguments; const i = document.getElementById('try-it');"
            "fetch('/api/' + p, {method: 'PUT', body: i.files[0]}).then(async (r) => { i.remove(); done([r.status, await r.text()]); })", path)
        if said[0] != 200:
            raise RuntimeError(str(said))
        return json.loads(said[1])

    def picture(self, name: str) -> None:
        self.web.save_screenshot(str(OUT / f"{name}.png"))

    def job(self, started: dict, seconds: float = 420) -> dict:
        def done():
            job = self.ask(f"jobs/{started['id']}")
            return job if job["state"] not in ("waiting", "running") else None
        return wait_for(done, seconds, 1) or {"state": "too slow", **started}

    def errors(self) -> list[str]:
        return [e["message"] for e in self.web.get_log("browser") if e["level"] == "SEVERE"]


def look_at(app: Path, film: Path, name: str) -> dict:
    """What the finished file really is, measured with the ffmpeg that came with the app."""
    tools = app / "tools" / "ffmpeg"
    said = subprocess.run([str(tools / "ffprobe.exe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(film)],
                          capture_output=True, check=True).stdout
    data = json.loads(said)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    seconds = float(data["format"]["duration"])
    sheet = OUT / f"{name}.jpg"
    subprocess.run([str(tools / "ffmpeg.exe"), "-v", "error", "-y", "-i", str(film), "-vf",
                    f"fps={12 / seconds:.4f},scale=270:-2,tile=6x2", "-frames:v", "1", "-update", "1", str(sheet)], check=True)
    shutil.copy(film, OUT / f"{name}.mp4")
    return {"size": f"{video['width']}x{video['height']}", "codec": video["codec_name"], "seconds": round(seconds, 2),
            "sound": any(s["codec_type"] == "audio" for s in data["streams"])}


def ink_width(app: Path, words: str) -> int:
    """How wide the shipped ffmpeg draws some words, in pixels."""
    work = OUT.parent / "letters"
    work.mkdir(exist_ok=True)
    shutil.copy(app / "app/ugc/app/static/fonts/AnekDevanagari-Bold.ttf", work / "font.ttf")
    (work / "words.txt").write_text(words, encoding="utf-8")
    raw = subprocess.run([str(app / "tools/ffmpeg/ffmpeg.exe"), "-v", "error", "-f", "lavfi", "-i", "color=black:s=600x200", "-vf",
                          "drawtext=fontfile=font.ttf:textfile=words.txt:fontsize=100:fontcolor=white:x=20:y=40,format=gray",
                          "-frames:v", "1", "-f", "rawvideo", "-"], cwd=work, capture_output=True, check=True).stdout
    inked = [x for x in range(600) if any(raw[x + 600 * y] > 100 for y in range(0, 200, 2))]
    return inked[-1] - inked[0]


# ── the tries ─────────────────────────────────────────────────────────────────

def _older_copy() -> Path:
    """A PC that already runs the project from C:\\ugc, with a video and a keys file."""
    server = OLD / "src/ugc/app/server.py"
    video = OLD / "content/videos/raat-ki-train-abc123"
    for path, text in ((server, "# the older copy"), (OLD / ".env", "OPENAI_API_KEY=not-a-real-key-123\nUGC_WORKSPACE=content\n"),
                       (video / "video.json", json.dumps({"id": video.name, "title": "रात की ट्रेन", "brief": "पुराना वीडियो"}, ensure_ascii=False))):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return video


def an_older_setup_is_found_and_left_alone() -> None:
    _older_copy()
    before = fingerprint(OLD)
    check("installs without asking for an administrator's folder", install() == 0)
    app = LOCAL / "Programs" / "UGC studio"
    check("goes into the person's own programs folder", (app / "UGC studio.exe").is_file(), app)
    check("finds the older setup", registry("Home") == str(OLD), registry("Home"))
    run = Running(app, OLD)
    check("opens", run.link, f"{run.seconds:.1f} s")
    page = Browser(run.link)
    try:
        page.find(".video-list strong", "रात की ट्रेन")
        check("shows the videos that were there", True)
        began = time.monotonic()
        rows = {r["id"]: r for r in page.ask("services")}
        check("knows what's on this PC within a minute, even the first time", time.monotonic() - began < 60, f"{time.monotonic() - began:.0f} s")
        check("uses the keys that were there", rows["openai"]["state"] == "ready")
        check("never shows a key", "not-a-real-key-123" not in page.web.page_source + json.dumps(list(rows.values())))
        page.picture("1-older-setup")
    finally:
        page.web.quit()
    check("--quit closes it", run.quit() == 0 and run.gone(), programs(app))
    check("uninstalls", uninstall(app) == 0 and not app.exists())
    check("the older setup is exactly as it was", fingerprint(OLD) == before, set(fingerprint(OLD)) ^ set(before))
    check("nothing is left in the registry", registry("Home") is None)
    shutil.rmtree(OLD)


def everything_from_start_to_finish() -> None:
    check("installs into a folder with spaces and Hindi letters", install(f"/DIR={APP}", f"/HOME={HOME}", "/TASKS=desktop") == 0)
    check("remembers the videos folder", registry("Home") == str(HOME), registry("Home"))
    check("has a Start menu icon and a desktop icon",
          (Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/UGC studio.lnk").is_file()
          and any((Path(d) / "UGC studio.lnk").is_file() for d in (Path(os.environ["USERPROFILE"]) / "Desktop", _desktop())))
    # The app's own folder can't be written to, as in Program Files.
    who = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
    subprocess.run(["icacls", str(APP), "/deny", f"{who}:(OI)(CI)(WD,AD,WEA,WA)"], check=True, capture_output=True)
    before = fingerprint(APP)
    try:
        _use_it()
    finally:
        subprocess.run(["icacls", str(APP), "/remove:d", who, "/T"], check=False, capture_output=True)
    check("nothing was written into the app's own folder", fingerprint(APP) == before, set(fingerprint(APP)) ^ set(before))


def _desktop() -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as key:
        return winreg.QueryValueEx(key, "Desktop")[0]


def _use_it() -> None:
    run = Running(APP, HOME)
    check("opens with no Python, Node or ffmpeg on the PC", run.link, f"{run.seconds:.1f} s")
    again = subprocess.run([str(APP / "UGC studio.exe")], env=bare_env(), check=False, timeout=30).returncode
    check("a second double-click shows the same one", again == 0 and len([p for p in programs(APP) if p.endswith("UGC studio.exe")]) == 1)
    page = Browser(run.link)
    seen: set[str] = set()
    try:
        page.find("h1", "What's the next video about?")
        page.picture("2-home")
        page.web.get(page.web.current_url.split("#")[0] + "#/tools")
        page.find("h2", "On this PC", 90)
        rows = {r["id"]: r for r in page.ask("services")}
        for name in ("ffmpeg", "three", "manim"):
            check(f"{name} came with the app and works", rows[name]["state"] == "ready", rows[name]["fix"])
        said = " ".join(r["fix"] for r in rows.values() if r["group"] == "tool" and r["id"] != "blender")
        check("no advice to use pip or npm for its own parts", not re.search(r"pip install|npm install|winget", said), said)
        blender = rows["blender"]                             # not one of its parts: people install it if they want 3D sets
        check("says how to get Blender, which doesn't come with it", blender["state"] == "ready" or "blender.org" in blender["fix"], blender["fix"])
        check("what isn't included says so", "isn't in the Windows app" in rows["whisper"]["fix"], rows["whisper"]["fix"])
        for account in ("gemini", "chatgpt", "claude"):
            row = next(r for r in rows.values() if r.get("account") == account)
            check(f"{row['name']}: missing here, and the page says how to get it", row["state"] == "not_installed" and row["install"], row.get("install"))
        page.picture("3-tools")
        page.click("a[data-nav=activity]")
        page.find("h1", "Activity")

        # A Hindi video, only by clicking.
        page.click("a.brand")
        page.type("#brief", "मुंबई की रहस्यमयी लोकल ट्रेन")
        page.click("button", "Start this video")
        page.type(".work textarea", HINDI)
        page.click("button", "Turn into shots")
        page.click("a.button", "Next: look over the shots")
        page.picture("4-hindi-shots")
        page.click("button", "Shots look right")
        page.click("a.button", "Next: make the video")
        page.click(".dock button", "Make the video")
        began = time.monotonic()
        while time.monotonic() - began < 420:
            seen.update(windows_of(APP))
            if page.web.find_elements(By.CSS_SELECTOR, ".frame.film video, .trouble"):
                break
            time.sleep(0.2)
        page.picture("5-hindi-video")
        made = next(iter(page.ask("videos")))
        view = page.ask(f"videos/{made['id']}")
        check("a Hindi video from idea to finished file", view["takes"], f"{time.monotonic() - began:.0f} s; {[j['error'] for j in view['jobs'] if j['error']]}")
        film = look_at(APP, Path(view["takes"][0]["folder"]) / "final.mp4", "video-hindi")
        check("it is an upright 1080 by 1920 video", film["size"] == "1080x1920" and film["codec"] == "h264" and film["seconds"] > 5, film)
        check("it is in the videos folder", Path(view["takes"][0]["folder"]).is_relative_to(HOME), view["takes"][0]["folder"])
        played = wait_for(lambda: page.web.execute_script("const v = document.querySelector('.frame.film video'); return v && v.readyState >= 1 && v.duration"), 20)
        check("the page plays it", played, played)
        page.click("a.button", "Next: finish")
        page.find("h2", "Your video")

        # ffmpeg 8.1 left the letters of these side by side, where Hindi joins them.
        joined, apart = ink_width(APP, "क्षट्र"), ink_width(APP, "कषटर")
        check("Hindi letters are joined the way they should be", joined < apart * 0.8, f"{joined} of {apart} pixels")

        # Every free way of drawing a shot, with Hindi in each.
        words = ("[सिर्फ़ 4 टूल्स] Four tools and zero rupees.\n\n[340 वीडियो] People made 340 videos in one week.\n\n"
                 "[ट्रेन के लिए] Sales went from 10 to 45 to 90.\n\n[Your turn] Follow for part two.")
        vid = page.ask("videos", "POST", {"brief": "free tools", "style": "pictures"})["id"]
        page.ask(f"videos/{vid}/paste", "POST", {"text": words})
        for shot, tool in enumerate(("three", "manim", "manim", "card")):
            page.ask(f"videos/{vid}/shots/{shot}", "PATCH", {"tool": tool})
        view = page.ask(f"videos/{vid}", "PATCH", {"shots_ok": True})
        check("3D scenes and charts can be picked", [s["tool"] for s in view["shots"]] == ["three", "manim", "manim", "card"], [s["tool"] for s in view["shots"]])
        job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "render", "options": {}}))
        view = page.ask(f"videos/{vid}")
        check("a video with a 3D scene and charts", job["state"] == "done" and not [n for t in view["takes"] for n in t["notes"] if "isn't ready" in n],
              job.get("error") or [n for t in view["takes"] for n in t["notes"]])
        check("it is a proper file too", look_at(APP, Path(view["takes"][0]["folder"]) / "final.mp4", "video-drawn")["size"] == "1080x1920")

        # What a picture should show can run to a paragraph, in Hindi too. It was once taken for a file name.
        for ending in ("", ".png"):
            shots = [{"kind": kind, "vo": vo, "on_screen": on, "broll": LONG + ending, "visual_proof": LONG}
                     for kind, vo, on in (("hook", "रात के तीन बजकर तैंतीस मिनट।", "3:33"), ("item", "प्लेटफ़ॉर्म खाली है।", "खाली प्लेटफ़ॉर्म"))]
            for style in ("pictures", "split_listicle"):
                name = f"a {len(LONG)}-letter Hindi picture description{' that ends like a file' if ending else ''}, {style}"
                vid = page.ask("videos", "POST", {"brief": "रात की ट्रेन", "style": style})["id"]
                view = page.ask(f"videos/{vid}/paste", "POST", {"text": json.dumps({"title": "रात की ट्रेन", "beats": shots}, ensure_ascii=False)})
                kept = [b["broll"] for b in view["script"]["beats"]] == [LONG + ending] * 2
                for shot in range(2):
                    page.ask(f"videos/{vid}/shots/{shot}", "PATCH", {"tool": "card" if style == "pictures" else "slide"})
                page.ask(f"videos/{vid}", "PATCH", {"shots_ok": True})
                jobs = [("render", {"stand_in": True})] if style == "pictures" else [("pictures", {"provider": "local"}), ("render", {"stand_in": True})]
                ended = [page.job(page.ask(f"videos/{vid}/run", "POST", {"step": step, "options": options})) for step, options in jobs]
                check(name, kept and all(j["state"] == "done" for j in ended), [j.get("error") for j in ended if j.get("error")])
            look_at(APP, Path(page.ask(f"videos/{vid}")["takes"][0]["folder"]) / "final.mp4", f"video-long{'-file' if ending else ''}")

        # Over your own clip, with music.
        clip, tune = OUT.parent / "मेरी क्लिप.mp4", OUT.parent / "my tune.wav"
        make = [str(APP / "tools/ffmpeg/ffmpeg.exe"), "-v", "error", "-y"]
        subprocess.run([*make, "-f", "lavfi", "-i", "testsrc2=s=720x1280:r=30:d=14", "-f", "lavfi", "-i",
                        "sine=f=220:d=14,volume='if(between(mod(t,4),0,3),1,0)':eval=frame", "-pix_fmt", "yuv420p", "-shortest", str(clip)], check=True)
        subprocess.run([*make, "-f", "lavfi", "-i", "sine=f=440:d=20", str(tune)], check=True)
        vid = page.ask("videos", "POST", {"brief": "my clip", "style": "split_listicle"})["id"]
        page.ask(f"videos/{vid}/paste", "POST", {"text": "[Two tools] Two free tools.\n\n[One] Number one. This.\n\n[दो] Number two. वह।"})
        for shot in range(3):
            page.ask(f"videos/{vid}/shots/{shot}", "PATCH", {"tool": "slide"})
        page.ask(f"videos/{vid}", "PATCH", {"shots_ok": True})
        page.put(f"videos/{vid}/files/footage?name=clip.mp4", clip)
        page.put(f"videos/{vid}/files/music?name=tune.wav&license=own", tune)
        job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "pictures", "options": {"provider": "local"}}))
        check("free pictures for a clip", job["state"] == "done", job.get("error"))
        job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "render", "options": {"stand_in": False}}))
        check("a video over your own clip", job["state"] == "done", job.get("error"))
        film = look_at(APP, Path(page.ask(f"videos/{vid}")["takes"][0]["folder"]) / "final.mp4", "video-clip")
        check("it has picture and sound", film["size"] == "1080x1920" and film["sound"], film)
        check("no black windows flashed up", not seen, seen)
        check("no errors on the pages", not page.errors(), page.errors())

        # Closed from its own page while it works.
        page.ask(f"videos/{vid}/run", "POST", {"step": "render", "options": {"stand_in": False}})
        wait_for(lambda: any("ffmpeg.exe" in p for p in programs(APP)), 30)
        page.web.get(page.web.current_url.split("#")[0] + "#/")
        page.click("#quit")
        page.click("dialog button", "Close app")
        page.find("h1", "The app is closed")
    finally:
        page.web.quit()
    check("Close app ends everything it started", run.gone(), programs(APP))
    check("the icon's program ends too", wait_for(lambda: run.proc.poll() is not None, 15) and run.proc.returncode == 0, run.proc.poll())


def an_update_keeps_everything() -> None:
    stale = APP / "app" / "ugc" / "from_an_older_version.py"
    stale.write_text("# gone after an update", encoding="utf-8")
    videos = fingerprint(HOME)
    check("an update installs over it", install(f"/DIR={APP}") == 0)
    check("old program files are gone", not stale.exists())
    check("the videos folder is still known", registry("Home") == str(HOME))
    check("no video changed", fingerprint(HOME) == videos)
    run = Running(APP, HOME)
    page = Browser(run.link)
    try:
        page.find(".video-list strong", "मुंबई")
        check("the videos are there after the update", True)
    finally:
        page.web.quit()
    # The icon's program is ended by force, as from Task Manager.
    run.proc.kill()
    check("nothing keeps running when the icon is killed", run.gone(), programs(APP))


def the_version_before_becomes_this_one() -> None:
    """The version people have now, with a video made in it, then this one opened over it."""
    if ARGS.before is None:
        print("not tried: no older installer was given")
        return
    _older_copy()
    app = LOCAL / "Programs" / "UGC studio"
    check("the version before installs", install(setup=ARGS.before.resolve()) == 0 and registry("Home") == str(OLD))
    was = json.loads((app / "app/packaged.json").read_text(encoding="utf-8"))["version"]
    run = Running(app, OLD)
    page = Browser(run.link)
    try:
        vid = page.ask("videos", "POST", {"brief": "पिछले वर्ज़न का वीडियो", "style": "pictures"})["id"]
        page.ask(f"videos/{vid}/paste", "POST", {"text": "[पुराना] यह पिछले वर्ज़न में बना।\n\n[नया] यह नए में भी दिखना चाहिए।"})
        for shot in range(2):
            page.ask(f"videos/{vid}/shots/{shot}", "PATCH", {"tool": "card"})
        page.ask(f"videos/{vid}", "PATCH", {"shots_ok": True})
        job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "render", "options": {}}))
        check(f"a video made in {was}", job["state"] == "done", job.get("error"))
    finally:
        page.web.quit()
    check("while the app is open, the installer stops and changes nothing",
          install() != 0 and json.loads((app / "app/packaged.json").read_text(encoding="utf-8"))["version"] == was)
    run.quit()
    before = fingerprint(OLD)
    check("this version installs over it", install() == 0)
    now = json.loads((app / "app/packaged.json").read_text(encoding="utf-8"))["version"]
    check("it is the new version, in the same place", now != was and now in SETUP.name, f"{was} -> {now}")
    check("the videos folder is still the same one", registry("Home") == str(OLD), registry("Home"))
    check("every video, picture and key is as it was", fingerprint(OLD) == before, set(fingerprint(OLD).items()) ^ set(before.items()))
    run = Running(app, OLD)
    page = Browser(run.link)
    try:
        page.find(".video-list strong", "पिछले वर्ज़न का वीडियो")
        page.find(".video-list strong", "रात की ट्रेन")
        page.picture("6-after-the-update")
        page.web.get(page.web.current_url.split("#")[0] + f"#/v/{vid}/preview")
        played = wait_for(lambda: page.web.execute_script("const v = document.querySelector('.frame.film video'); return v && v.readyState >= 1 && v.duration"), 30)
        check("its videos are listed and still play", played, played)
        rows = {r["id"]: r for r in page.ask("services")}
        check("the keys still work", rows["openai"]["state"] == "ready")
        _mascot_and_3d(page, app)
        check("no errors on these pages", not page.errors(), page.errors())
    finally:
        page.web.quit()
    check("closing the app also ends Blender", run.quit() == 0 and run.gone() and "blender.exe" not in _tasks(), programs(app))
    check("the updated app uninstalls whole", uninstall(app) == 0 and not app.exists())
    after = fingerprint(OLD)
    kept = {k: v for k, v in before.items() if k == ".env" or k.startswith(("content/videos/", "src/"))}
    check("its videos and keys stay", kept and all(after.get(k) == v for k, v in kept.items()), [k for k, v in kept.items() if after.get(k) != v])
    shutil.rmtree(OLD)


def _mascot_and_3d(page: Browser, app: Path) -> None:
    rows = {r["id"]: r for r in page.ask("services")}
    check("the mascot's pictures and Blender are missing at first, and it says how to get them",
          rows["mascot"]["state"] == rows["blender"]["state"] == "not_installed" and "blender.org" in rows["blender"]["fix"]
          and "zip" in rows["mascot"]["fix"], (rows["mascot"]["fix"], rows["blender"]["fix"]))

    # A stand-in pack, made of one feeling, with the picture library that came with the app.
    pack = OUT.parent / "जुगनू pack.zip"
    code = """import io, sys, zipfile
from PIL import Image, ImageDraw
z = zipfile.ZipFile(sys.argv[1], "w")
for kind in [f"in_{i:02d}" for i in range(1, 11)] + [f"hold_{i:02d}" for i in range(1, 9)]:
    for folder, mode, back, ink in (("frames", "RGBA", (0, 0, 0, 0), (250, 190, 40, 255)), ("normals", "RGB", (128, 128, 255), (150, 128, 240))):
        im = Image.new(mode, (720, 900), back)
        ImageDraw.Draw(im).ellipse((210, 300, 510, 833), fill=ink)
        out = io.BytesIO()
        im.save(out, "PNG")
        z.writestr(f"{folder}/curious/{kind}.png", out.getvalue())
z.close()
"""
    subprocess.run([str(app / "python/python.exe"), "-X", "utf8", "-c", code, str(pack)], check=True)
    page.web.get(page.web.current_url.split("#")[0] + "#/tools")
    page.find("button", "Add the pack", 90)
    page.web.find_element(By.CSS_SELECTOR, "input[type=file][accept='.zip']").send_keys(str(pack))
    page.find("button", "Add a newer pack", 60)
    check("the mascot's pack goes in with the button", {r["id"]: r for r in page.ask("services")}["mascot"]["state"] == "ready")
    vid = page.ask("videos", "POST", {"brief": "जुगनू", "style": "pictures"})["id"]
    page.ask(f"videos/{vid}/paste", "POST", {"text": "[340 वीडियो] एक हफ़्ते में 340 वीडियो।\n\n[फॉलो] अगले भाग के लिए फॉलो करो।"})
    page.ask(f"videos/{vid}/shots/0", "PATCH", {"tool": "three", "guide": "right", "emotion": "curious", "emotion_to": "none"})
    page.ask(f"videos/{vid}/shots/1", "PATCH", {"tool": "card"})
    view = page.ask(f"videos/{vid}", "PATCH", {"shots_ok": True})
    job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "render", "options": {}}))
    check("a video with the mascot in front of a picture", view["shots"][0]["stage"]["on"] and job["state"] == "done",
          job.get("error") or view["shots"][0]["stage"])
    look_at(app, Path(page.ask(f"videos/{vid}")["takes"][0]["folder"]) / "final.mp4", "video-mascot")

    if ARGS.blender is None:
        print("not tried: 3D sets, because no Blender installer was given")
        return
    log = OUT / "blender-setup.log"
    code = subprocess.run(["msiexec", "/i", str(ARGS.blender.resolve()), "/qn", "/norestart", "/l*", str(log)], check=False, timeout=900).returncode
    check("Blender's own installer runs", code == 0, code)
    blender = {r["id"]: r for r in page.ask("services?fresh=1")}["blender"]
    check("the app finds Blender by itself, without a restart", blender["state"] == "ready", blender["how"] or blender["fix"])
    page.web.refresh()
    page.find("h2", "On this PC", 90)
    page.picture("7-tools-with-blender")
    vid = page.ask("videos", "POST", {"brief": "होटल का कमरा", "style": "pictures"})["id"]
    page.ask(f"videos/{vid}/paste", "POST", {"text": "[कमरा नंबर 13] यह कमरा कभी खाली नहीं रहता।\n\n[फॉलो] अगले भाग के लिए फॉलो करो।"})
    page.ask(f"videos/{vid}/shots/0", "PATCH", {"tool": "blender", "set": "hotel_room", "emotion": "scared", "move": "push_in"})
    page.ask(f"videos/{vid}/shots/1", "PATCH", {"tool": "card"})
    folder = OLD / "content/videos" / vid / "stage"
    for what, limit in (("look", 600), ("preview", 1200)):
        began = time.monotonic()
        job = page.job(page.ask(f"videos/{vid}/run", "POST", {"step": "stage", "options": {"what": what, "shot": 0}}), limit)
        stage = page.ask(f"videos/{vid}")["shots"][0]["stage"]
        check({"look": "a quick look at a 3D room", "preview": "a small moving 3D preview"}[what], job["state"] == "done" and stage.get(what),
              f"{time.monotonic() - began:.0f} s; {job.get('error') or stage.get('full_time')}")
    for made in folder.glob("*.*"):
        if made.suffix in (".jpg", ".mp4"):
            shutil.copy(made, OUT / f"3d-{'look' if made.suffix == '.jpg' else 'preview'}{made.suffix}")
    clip = OUT / "3d-preview.mp4"
    if clip.is_file():
        print("the preview is", look_at(app, clip, "3d-preview-sheet"))
    page.web.get(page.web.current_url.split("#")[0] + f"#/v/{vid}/shots")
    page.find(".stage-looks", seconds=30)
    time.sleep(2)
    page.picture("8-3d-shot")
    # The app is closed while the real render is under way.
    page.ask(f"videos/{vid}/run", "POST", {"step": "stage", "options": {"what": "full", "shot": 0}})
    check("the real render starts", wait_for(lambda: "blender.exe" in _tasks(), 60, 1))


def trouble_is_explained() -> None:
    proc = subprocess.run([str(APP / "UGC studio.exe")], env=bare_env(UGC_HOME=r"Q:\not there"), check=False, timeout=60)
    log = (LOCAL / "UGC studio/log.txt").read_text(encoding="utf-8")
    check("a missing drive is explained in plain words", proc.returncode == 1 and "connect that drive" in log, log.strip())
    other = BASE / "someone's files"
    other.mkdir()
    (other / "letter.txt").write_text("keep me", encoding="utf-8")
    check("refuses to install over other files", install(f"/DIR={other}") != 0 and [p.name for p in other.iterdir()] == ["letter.txt"])


def your_browser_opens() -> None:
    env = bare_env()
    env.pop("UGC_NO_BROWSER")
    before = _browsers()
    subprocess.Popen([str(APP / "UGC studio.exe")], env=env)
    check("opens in the PC's own browser", wait_for(lambda: _browsers() > before, 60, 1), _browsers())
    time.sleep(3)
    code = subprocess.run([str(APP / "UGC studio.exe"), "--quit"], env=bare_env(), check=False, timeout=60).returncode
    check("and closes", code == 0 and wait_for(lambda: not programs(APP), 15) is not None)


def _tasks() -> str:
    return subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, check=False).stdout.lower()


def _browsers() -> int:
    said = _tasks()
    return sum(said.count(f'"{b}.exe"') for b in ("msedge", "chrome", "firefox", "iexplore"))


def uninstalling_keeps_your_videos() -> None:
    videos = fingerprint(HOME)
    check("uninstalls from a folder with Hindi letters", uninstall(APP) == 0 and not APP.exists())
    check("your videos and keys stay", fingerprint(HOME) == videos and videos)
    check("its icons are gone", not (Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/UGC studio.lnk").exists())


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("python", "node", "ffmpeg"):
        found = shutil.which(name, path=bare_env()["PATH"])
        check(f"this PC has no {name} the app could use", not found, found or "")
    for step in (an_older_setup_is_found_and_left_alone, everything_from_start_to_finish, an_update_keeps_everything,
                 trouble_is_explained, your_browser_opens, uninstalling_keeps_your_videos, the_version_before_becomes_this_one):
        print(f"\n== {step.__name__.replace('_', ' ')}", flush=True)
        try:
            step()
        except Exception as exc:  # noqa: BLE001  the next try still says something
            traceback.print_exc()
            check(step.__name__.replace("_", " "), False, f"{type(exc).__name__}: {str(exc).split('Stacktrace')[0]}")
            subprocess.run(["taskkill", "/F", "/IM", "UGC studio.exe"], capture_output=True, check=False)
            time.sleep(5)
            log = LOCAL / "UGC studio/log.txt"
            print(log.read_text(encoding="utf-8")[-4000:] if log.is_file() else "no log", flush=True)
    failed = [r for r in results if not r[0]]
    lines = [f"{'PASS' if ok else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}" for ok, name, detail in results]
    (OUT / "results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{len(results) - len(failed)} of {len(results)} passed")
    for _ok, name, detail in failed:
        print("FAILED:", name, detail)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
