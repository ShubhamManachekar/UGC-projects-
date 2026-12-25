"""Puts a tested installer into a draft release on GitHub. Only people who can change the project
see a draft; this never publishes one, and never touches a release that is already public.

    python draft_release.py <folder with the installer> --target <commit>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FFMPEG = json.loads((HERE / "parts.json").read_text(encoding="utf-8"))["ffmpeg"]


def gh(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], check=True, stdout=subprocess.PIPE, **kw)


def ffmpeg_source(folder: Path) -> Path:
    """ffmpeg's own source and the scripts that name and fetch the source of every library in it."""
    out = folder / f"ffmpeg-{FFMPEG['version']}-source.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
        for repo, commit in (("FFmpeg/FFmpeg", FFMPEG["commit"]), ("FFmpeg-Builds/FFmpeg-Builds", FFMPEG["build_commit"])):
            zf.writestr(f"{repo.replace('/', '-')}-{commit}.tar.gz", gh("api", f"repos/{repo}/tarball/{commit}").stdout)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--target", required=True)
    args = ap.parse_args()
    setup = next(args.folder.glob("*-setup.exe"))
    digest = Path(f"{setup}.sha256")
    tag = "v" + setup.name.removeprefix("UGC-studio-").removesuffix("-setup.exe")
    source = ffmpeg_source(args.folder)
    notes = args.folder / "notes.md"
    text = (HERE / "release-notes.md").read_text(encoding="utf-8")
    for name, value in (("@SETUP@", setup.name), ("@SHA@", digest.read_text().split()[0]), ("@SOURCE@", source.name)):
        text = text.replace(name, value)
    notes.write_text(text, encoding="utf-8")
    same = [r for r in json.loads(gh("release", "list", "--limit", "100", "--json", "tagName,isDraft").stdout) if r["tagName"] == tag]
    if any(not r["isDraft"] for r in same):
        raise SystemExit(f"{tag} is already public. Raise the version first.")
    if same:
        gh("release", "edit", tag, "--draft", "--target", args.target, "--notes-file", str(notes))
    else:
        gh("release", "create", tag, "--draft", "--target", args.target, "--title", f"UGC studio {tag[1:]} for Windows",
           "--notes-file", str(notes))
    gh("release", "upload", tag, str(setup), str(digest), str(source), "--clobber")
    print(f"{tag} is in a draft. Publishing it is up to you.")


if __name__ == "__main__":
    main()
