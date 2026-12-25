# UGC studio as a Windows app

One installer with everything inside. No Command Prompt, no Python to install, no Claude Code.
It needs 64-bit Windows 10 (1809 or newer) or Windows 11, and about 750 MB on the disk.

## Install it

1. Open `UGC-studio-<version>-setup.exe`.
2. Pick the folder for your videos. If you already run the project from `ugc` at the top of a drive,
   such as `E:\ugc`, the installer finds it and offers that folder, so the same videos and keys show
   up. Nothing in it is moved or removed, and that copy still works.
3. Open **UGC studio** from the Start menu. It opens in your browser, and a small icon stays beside
   the clock while it runs. Click the icon to see the app again; right-click it to close it.

The installer isn't signed with a paid certificate, so Windows may show **Windows protected your PC**.
Compare the file's SHA-256 with the one on the release page (`Get-FileHash <file>` in PowerShell). If
they match, it is the file that was built here, and **More info**, then **Run anyway** opens it. If they
don't, delete it. Leave Windows' protection switched on.
A PC with **Smart App Control** on refuses unsigned apps outright, and there this installer can't be used.

## What is inside, and what isn't

| Part | In the app? | When it's missing |
| --- | --- | --- |
| Python, ffmpeg, Node with Three.js, Manim | Yes, private to the app | Tools says to run the installer again |
| Gemini, ChatGPT and Claude accounts | No. Each company's own tool signs in and keeps the credentials | Tools shows how to install it, then **Connect** |
| Services with a key | No. Your keys file is in your videos folder | Tools shows "No key yet"; every free step still works |
| Blender, for the 3D sets | No. It's a separate free program from blender.org | Tools says how to get it; the director uses the other free tools |
| The mascot's ready-made pictures | No. They come as a zip, the mascot pack | Tools has **Add the pack** |
| Caption listener (faster-whisper) | No | Captions are timed from the script |
| The `ugc` commands (`ugc run`, trends, posting) | No | Use a copy of the project |

## Where things are

| What | Where |
| --- | --- |
| The app | `%LOCALAPPDATA%\Programs\UGC studio`, unless you pick another folder |
| Videos, keys, switches | the folder you picked: `content\` and `.env` |
| What it said last time, if something fails | `%LOCALAPPDATA%\UGC studio\log.txt` |

**Update:** close the app and open a newer installer; it replaces the app and keeps your folder. "Look for a newer
version" in the icon's menu opens the releases page. The app never downloads anything by itself.
**Remove:** Settings, Apps, UGC studio. Your videos folder stays.

## Build it

`.github/workflows/windows-app.yml` builds it on Windows for every pull request that changes the app,
runs the project's tests with the parts that ship, and then uses the finished installer on two fresh
machines that have no copy of the project (`packaging/windows/try_it.py`): it installs, clicks
through a Hindi video, makes videos with every free tool, updates, and uninstalls. It also goes over the
version before (`BEFORE` in the workflow; change it when a new version is out), adds a mascot pack, and
on one machine installs Blender from blender.org and draws a small 3D preview. Sign-ins and
AI pictures can't be tested there, because they need your accounts.

| File in `packaging/windows/` | What it does |
| --- | --- |
| `build.py` | Puts the app folder together and makes the installer. |
| `parts.json`, `requirements.txt` | The exact version and checksum of every download. |
| `Launcher.cs` | `UGC studio.exe`: starts the app out of sight and shows the icon by the clock. |
| `installer.iss` | The installer (Inno Setup). |
| `try_it.py` | Uses the finished installer the way a person would. |

**A release:** raise `__version__` in `src/ugc/__init__.py` and `version` in `pyproject.toml`, then add the
label `windows release` to the pull request or start the workflow by hand. When every test has passed, the
installer, its SHA-256 and ffmpeg's source code are in a draft release. Read it and press **Publish**.

**Licences:** the app folder has `licenses\READ ME FIRST.txt` with every part, its licence and where its
source is. ffmpeg is a GPL build, because the videos need x264. It is a separate, unchanged program, and
its source code goes next to the installer in the release. Keep it there for as long as the installer is.
