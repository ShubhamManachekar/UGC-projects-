"""Assemble final vertical video from clips + voiceover + burned-in captions via ffmpeg.

Requires the `ffmpeg` binary on PATH. Captions use faster-whisper if installed (extra
"captions"); otherwise the step is skipped with a note.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

W, H = 1080, 1920


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg not found on PATH. Install ffmpeg to assemble videos.")
    return exe


def _run(args: list[str], cwd: Path | None = None) -> None:
    subprocess.run([_ffmpeg(), "-y", *args], check=True, capture_output=True, cwd=cwd)


def assemble(
    *,
    clips: list[Path],
    voiceover: Path | None,
    out_path: Path,
    fps: int = 30,
    captions: bool = True,
) -> Path:
    if not clips:
        raise ValueError("No clips to assemble.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = out_path.parent

    # 1) Normalize every clip to 1080x1920 / fps and concat.
    normalized: list[Path] = []
    for i, clip in enumerate(clips):
        n = work / f"_norm_{i}.mp4"
        _run(
            [
                "-i", str(clip),
                "-vf", (f"scale={W}:{H}:force_original_aspect_ratio=increase,"
                        f"crop={W}:{H},fps={fps}"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", str(n),
            ]
        )
        normalized.append(n)

    concat_list = work / "_concat.txt"
    concat_list.write_text("".join(f"file '{p.name}'\n" for p in normalized))
    silent = work / "_silent.mp4"
    _run(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(silent)])

    # 2) Mux voiceover audio (trim/pad to video length).
    with_audio = work / "_with_audio.mp4"
    if voiceover and voiceover.exists():
        _run(
            [
                "-i", str(silent), "-i", str(voiceover),
                "-c:v", "copy", "-c:a", "aac", "-shortest", str(with_audio),
            ]
        )
    else:
        shutil.copy(silent, with_audio)

    # 3) Burn captions if possible.
    final_src = with_audio
    if captions and voiceover and voiceover.exists():
        srt = _transcribe_to_srt(voiceover, work)
        if srt:
            burned = work / "_captioned.mp4"
            style = "FontSize=14,Outline=1,Alignment=2,MarginV=80"
            # Bare names + cwd: a Windows drive colon in a path breaks ffmpeg's filter parser.
            _run(
                [
                    "-i", with_audio.name,
                    "-vf", f"subtitles={srt.name}:force_style='{style}'",
                    "-c:a", "copy", burned.name,
                ],
                cwd=work,
            )
            final_src = burned

    shutil.move(str(final_src), str(out_path))
    # Cleanup intermediates.
    for p in [*normalized, concat_list, silent, with_audio]:
        p.unlink(missing_ok=True)
    return out_path


def _transcribe_to_srt(audio: Path, work: Path) -> Path | None:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("[assembly] faster-whisper not installed; skipping captions "
              "(pip install 'ugc-automation[captions]').")
        return None

    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(audio))
    srt = work / "_captions.srt"
    with srt.open("w", encoding="utf-8") as fh:
        for i, seg in enumerate(segments, 1):
            fh.write(f"{i}\n{_ts(seg.start)} --> {_ts(seg.end)}\n{seg.text.strip()}\n\n")
    return srt


def _ts(seconds: float) -> str:
    ms = int((seconds - int(seconds)) * 1000)
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
