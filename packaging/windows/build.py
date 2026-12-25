"""Builds the Windows app: one installer with everything it needs inside.

    python packaging/windows/build.py [--out dist]

Runs on Windows with Python 3.14, Node's npm and Inno Setup 6; `.github/workflows/windows-app.yml`
has all three. Downloads are pinned in `parts.json`, `requirements.txt` and `package-lock.json` and
checked against their checksums. What ends up in the app folder:

    UGC studio.exe   the icon you open (Launcher.cs)
    python/          Python from python.org, private to the app
    packages/        what `requirements.txt` names
    app/             this project: ugc/, config/, examples/, packaged.json
    tools/           ffmpeg, and node for the 3D scenes
    licenses/        the licence of every part, and where its source code is
"""
from __future__ import annotations

import argparse
import compileall
import hashlib
import importlib.metadata
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PARTS = json.loads((HERE / "parts.json").read_text(encoding="utf-8"))
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
TESTS_IN = ("numpy", "scipy", "networkx", "mapbox_earcut", "isosurfaces")      # their own test suites, never run here


def version() -> str:
    text = (REPO / "src/ugc/__init__.py").read_text(encoding="utf-8")
    found = re.search(r'__version__ = "(\d+\.\d+\.\d+)"', text)
    assert found, "src/ugc/__init__.py has no __version__ like 1.2.3"
    return found[1]


def run(*cmd: object, **kw) -> None:
    print("+", *cmd, flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def fetch(part: str, cache: Path) -> Path:
    url, want = PARTS[part]["url"], PARTS[part]["sha256"]
    path = cache / url.rsplit("/", 1)[1]
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        print("downloading", url, flush=True)
        urllib.request.urlretrieve(url, path)
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != want:
        path.unlink()
        raise SystemExit(f"{path.name}: checksum {got}, expected {want}")
    return path


def unpack(archive: Path, wanted: dict[str, str], dest: Path) -> None:
    """Take files out of a zip: {pattern in the archive: folder under `dest`}."""
    with zipfile.ZipFile(archive) as zf:
        for name in zf.namelist():
            for pattern, folder in wanted.items():
                if re.fullmatch(pattern, name):
                    target = dest / folder / Path(name).name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(zf.read(name))


# ── the parts ─────────────────────────────────────────────────────────────────

def add_python(stage: Path, cache: Path) -> None:
    unpack(fetch("python", cache), {r"[^/]+": "python"}, stage)
    pth = next((stage / "python").glob("python3*._pth"))
    # Only these folders are searched: no setting or other Python on the PC can get in the way.
    pth.write_text(f"{pth.stem}.zip\n.\n..\\packages\n..\\app\n", encoding="utf-8")
    (stage / "python" / "LICENSE.txt").replace(_licences(stage) / "Python.txt")


def add_packages(stage: Path) -> None:
    want = ".".join(PARTS["python"]["version"].split(".")[:2])
    if f"{sys.version_info.major}.{sys.version_info.minor}" != want:
        raise SystemExit(f"Run this with Python {want}, the version that goes into the app.")
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "-q"]
    run(*pip, "--require-hashes", "-r", HERE / "build-requirements.txt")
    packages = stage / "packages"
    run(*pip, "--require-hashes", "--no-deps", "--no-compile", "--no-build-isolation", "--only-binary", ":all:",
        "--no-binary", "srt", "--target", packages, "-r", HERE / "requirements.txt")
    shutil.rmtree(packages / "bin", ignore_errors=True)            # commands with this machine's paths in them
    for info in packages.glob("*.dist-info"):
        (info / "direct_url.json").unlink(missing_ok=True)
    for name in TESTS_IN:
        for folder in sorted((packages / name).rglob("tests"), reverse=True):
            shutil.rmtree(folder)


def add_app(stage: Path, cache: Path) -> None:
    app = stage / "app"
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules", ".gitignore")
    shutil.copytree(REPO / "src/ugc", app / "ugc", ignore=skip)
    shutil.copytree(REPO / "config", app / "config")
    shutil.copytree(REPO / "examples", app / "examples", ignore=skip)
    shutil.copy(REPO / ".env.example", app)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=False)
    (app / "packaged.json").write_text(json.dumps({"version": version(), "commit": commit.stdout.strip()}), encoding="utf-8")

    # Three.js: only the files that three_scene.mjs loads.
    js = cache / "js"
    shutil.rmtree(js, ignore_errors=True)
    js.mkdir(parents=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copy(REPO / "src/ugc/motion/js" / name, js)
    run(shutil.which("npm"), "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=js)
    three, dest = js / "node_modules/three", app / "ugc/motion/js/node_modules/three"
    for rel in ("package.json", "LICENSE", "build/three.module.js", "build/three.core.js",
                "examples/jsm/renderers/Projector.js"):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(three / rel, dest / rel)
    shutil.copy(three / "LICENSE", _licences(stage) / "Three.js.txt")
    shutil.copy(app / "ugc/app/static/fonts/OFL.txt", _licences(stage) / "Anek font (OFL).txt")


def add_tools(stage: Path, cache: Path) -> None:
    unpack(fetch("node", cache), {r"[^/]+/node\.exe": "tools/node", r"[^/]+/LICENSE": "licenses/node"}, stage)
    (stage / "licenses/node/LICENSE").replace(_licences(stage) / "Node.js.txt")
    (stage / "licenses/node").rmdir()
    unpack(fetch("ffmpeg", cache), {r"[^/]+/bin/(ffmpeg|ffprobe)\.exe": "tools/ffmpeg", r"[^/]+/bin/[^/]+\.dll": "tools/ffmpeg",
                                    r"[^/]+/LICENSE\.txt": "licenses/ffmpeg"}, stage)
    (stage / "licenses/ffmpeg/LICENSE.txt").replace(_licences(stage) / "ffmpeg (GPL).txt")
    (stage / "licenses/ffmpeg").rmdir()


def _licences(stage: Path) -> Path:
    path = stage / "licenses"
    path.mkdir(parents=True, exist_ok=True)
    return path


def add_licences(stage: Path) -> None:
    """The licence files of every package, and one page that lists all the parts."""
    folder, rows, silent = _licences(stage), [], []
    for dist in sorted(importlib.metadata.distributions(path=[str(stage / "packages")]), key=lambda d: d.name.lower()):
        meta = dist.metadata
        kind = meta.get("License-Expression") or next((c.split(" :: ")[-1] for c in meta.get_all("Classifier", [])
                                                       if c.startswith("License ::")), "") or (meta.get("License") or "").split("\n")[0]
        links = dict(u.split(", ", 1) for u in meta.get_all("Project-URL", []) if ", " in u)
        site = next((links[k] for k in links if k.lower() in ("source", "source code", "repository", "github", "homepage")),
                    meta.get("Home-page") or f"https://pypi.org/project/{dist.name}/")
        texts = [f for f in dist.files or [] if re.search(r"(licen[cs]e|copying|notice|authors)", f.name, re.IGNORECASE)
                 and f.suffix.lower() not in (".py", ".pyc", ".pyi")]
        for text in texts:
            source = Path(dist.locate_file(text))
            if source.is_file():
                target = folder / "python-packages" / f"{dist.name}-{dist.version}" / text.name
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    target = target.with_name(f"{text.parent.name}-{text.name}")
                shutil.copy(source, target)
        if not texts:
            silent.append(dist.name)
        rows.append(f"{dist.name} {dist.version}  |  {kind or 'see its site'}  |  {site}")
    # pycairo's wheel leaves its licence out, so it is kept here.
    shutil.copytree(HERE / "licences/pycairo", folder / "python-packages/pycairo", dirs_exist_ok=True)
    ff, py, node, three = (PARTS[k] for k in ("ffmpeg", "python", "node", "three"))
    (folder / "READ ME FIRST.txt").write_text(f"""UGC studio {version()} is made of these parts. Each keeps its own licence; the texts are in this folder.

UGC studio itself: MIT, https://github.com/ShubhamManachekar/UGC-projects-
Python {py['version']}: PSF licence, https://www.python.org
Node.js {node['version']}: MIT and the licences in its file, https://github.com/nodejs/node
Three.js {three['version']}: MIT, https://github.com/mrdoob/three.js
Anek Devanagari and Anek Latin fonts: SIL Open Font License 1.1, https://github.com/EkType/Anek

ffmpeg {ff['version']}: GNU General Public License, version 3 or later
  UGC studio runs ffmpeg as a separate program and didn't change it. You may use, share and change
  ffmpeg under the terms in "ffmpeg (GPL).txt". Its complete source code is public:
    ffmpeg:                    https://github.com/FFmpeg/FFmpeg/commit/{ff['commit']}
    the scripts that built it: https://github.com/FFmpeg-Builds/FFmpeg-Builds/tree/{ff['build_commit']}
      (folder scripts.d names the exact source of every library inside, x264 and x265 among them)
    the build as published:    {ff['url']}

These packages carry programs under the LGPL or GPL in files of their own, unchanged:
  av (PyAV): ffmpeg libraries, built by https://github.com/PyAV-Org/pyav-ffmpeg
  manimpango: Pango, GLib, HarfBuzz and FriBidi, https://github.com/ManimCommunity/ManimPango
  pycairo: Cairo, https://github.com/pygobject/pycairo

Python packages, unchanged from https://pypi.org (name, licence, source):
""" + "\n".join(rows) + "\n", encoding="utf-8")
    print("no licence file inside:", ", ".join(silent) or "none")


# ── making it whole ───────────────────────────────────────────────────────────

def compile_python(stage: Path) -> None:
    """Compiled once here, so the app starts fast even from a folder it can't write to."""
    for folder in ("packages", "app"):
        ok = compileall.compile_dir(stage / folder, quiet=2, workers=0, stripdir=str(stage), prependdir="UGC studio",
                                    invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        print(folder, "compiled" if ok else "compiled, except files for other Python versions")


def add_launcher(stage: Path, work: Path) -> None:
    source = work / "Launcher.cs"
    source.write_text((HERE / "Launcher.cs").read_text(encoding="utf-8").replace("@VERSION@", version()), encoding="utf-8")
    run(CSC, "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+", "/warn:4", "/warnaserror+",
        f"/win32icon:{HERE / 'ugc-studio.ico'}", f"/win32manifest:{HERE / 'launcher.manifest'}",
        "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", f"/out:{stage / 'UGC studio.exe'}", source)


def inspect(stage: Path) -> None:
    """Refuse to ship a private file, a key, this machine's paths, or a program whose DLL is missing."""
    import pefile

    bad: list[str] = []
    here = [p for d in (REPO, stage, Path.home()) for p in (str(d).encode(), d.as_posix().encode())]
    keys = re.compile(rb"sk-ant-[\w-]{20}|sk-proj-[\w-]{20}|AIza[\w-]{35}|gh[pousr]_\w{30}|ya29\.[\w-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/]{40}")
    files = [p for p in stage.rglob("*") if p.is_file()]
    for path in files:
        rel = path.relative_to(stage).as_posix()
        if path.name == ".env" or path.suffix.lower() in (".mp4", ".mov", ".db", ".pdb") or "/content/" in rel:
            bad.append(f"{rel}: private or left over")
        if rel.startswith(("app/", "UGC studio")):          # the rest is as published, by its checksum
            data = path.read_bytes()
            bad += [f"{rel}: this machine's folder {h.decode()}" for h in here if h in data]
            if keys.search(data):
                bad.append(f"{rel}: looks like a key")
    ours = {p.name.lower() for p in files}
    system = Path(os.environ["WINDIR"]) / "System32"
    # On this machine because of its developer tools, not because of Windows.
    extra = re.compile(r"(msvcp|vcruntime|concrt|vcomp|mfc|vcamp|vccorlib|msvcr1)\d*.*\.dll")
    for path in files:
        if path.suffix.lower() not in (".exe", ".dll", ".pyd"):
            continue
        pe = pefile.PE(str(path), fast_load=True)
        pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
            dll = entry.dll.decode().lower()
            if dll in ours or dll.startswith(("api-ms-", "ext-ms-")):
                continue
            if extra.fullmatch(dll) or not (system / dll).is_file():
                bad.append(f"{path.relative_to(stage).as_posix()}: needs {dll}, which a PC may not have")
        pe.close()
    size = sum(p.stat().st_size for p in files)
    print(f"{len(files)} files, {size / 1e6:.0f} MB")
    for name in sorted({p.relative_to(stage).parts[0] for p in files}):
        print(f"  {name}: {sum(p.stat().st_size for p in files if p.relative_to(stage).parts[0] == name) / 1e6:.0f} MB")
    if bad:
        raise SystemExit("Not fit to ship:\n  " + "\n  ".join(sorted(set(bad))[:60]))


def make_installer(stage: Path, out: Path) -> Path:
    iscc = shutil.which("iscc") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    run(iscc, "/Qp", f"/DVersion={version()}", f"/DStage={stage}", f"/DOut={out}", HERE / "installer.iss")
    setup = out / f"UGC-studio-{version()}-setup.exe"
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    (out / f"{setup.name}.sha256").write_text(f"{digest} *{setup.name}\n", encoding="ascii")
    print(f"{setup.name}: {setup.stat().st_size / 1e6:.1f} MB, SHA-256 {digest}")
    return setup


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPO / "dist")
    ap.add_argument("--cache", type=Path, default=REPO / "build/windows-downloads")
    ap.add_argument("--stage-only", action="store_true", help="stop before the installer")
    args = ap.parse_args()
    out, cache = args.out.resolve(), args.cache.resolve()
    stage = out / "UGC studio"
    shutil.rmtree(stage, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    add_python(stage, cache)
    add_packages(stage)
    add_app(stage, cache)
    add_tools(stage, cache)
    add_licences(stage)
    compile_python(stage)
    add_launcher(stage, cache)
    inspect(stage)
    if not args.stage_only:
        make_installer(stage, out)


if __name__ == "__main__":
    main()
