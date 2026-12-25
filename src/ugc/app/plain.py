"""Plain words for things that go wrong, and for what each quality rule wants from you."""
from __future__ import annotations

import functools
import os
import re
from typing import Any

from dotenv import dotenv_values

from .. import config
from ..direction.models import DirectedScript, shows_number
from ..direction.review import review_script
from ..direction.validate import validate_script
from ..quality import check_script

_SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.IGNORECASE)
_SECRET_SHAPE = re.compile(r"sk-[A-Za-z0-9_-]{8,}|AIza[0-9A-Za-z_-]{10,}|ya29\.[0-9A-Za-z_.-]+"
                           r"|(?i:bearer)\s+[A-Za-z0-9._-]{8,}|r8_[A-Za-z0-9]{8,}")


@functools.lru_cache(maxsize=2)
def _file_secrets(path: str, _changed: float) -> tuple[str, ...]:
    return tuple(v for n, v in dotenv_values(path).items() if v and _SECRET_NAME.search(n))


def _secrets() -> list[str]:
    """Key values this process was started with, and those in the keys file as it is now: a key
    added while the app is open is only known to the steps it runs."""
    found = [v for n, v in os.environ.items() if v and _SECRET_NAME.search(n)]
    path = config.ROOT / ".env"
    if path.is_file():
        found += _file_secrets(str(path), path.stat().st_mtime)
    return sorted((v for v in found if len(v) >= 6), key=len, reverse=True)


def redact(text: str) -> str:
    """Take every key and token out of text before it is logged or shown."""
    for value in _secrets():
        text = text.replace(value, "[hidden]")
    return _SECRET_SHAPE.sub("[hidden]", text)


# (pattern in the error, what happened, what to do, screen that helps)
_ERRORS: list[tuple[str, str, str, str]] = [
    (r"(RuntimeError: (Crew|Pictures)|BlenderError: Blender): ", "", "", ""),
    (r"Blender (is not|isn't)", "Blender isn't installed, or this app can't find it.",
     "See Tools for how to install it, or pick another tool for this shot.", "services"),
    (r"ff(mpeg|probe) not found", "ffmpeg isn't installed, or this app can't find it.",
     "Install ffmpeg, then close the app and open it again.", "services"),
    (r"No Claude credentials|Could not resolve authentication|x-api-key|ANTHROPIC_API_KEY",
     "Claude isn't signed in.", "Sign in to Claude or add its key, then try again.", "services"),
    (r"(agy|codex|claude|Antigravity|Claude Code).{0,80}(isn't signed in|not signed in|not logged in|log ?in again|sign ?in again)",
     "One of your accounts isn't connected any more.", "Press Connect for it in Tools, then try again.", "services"),
    (r"(agy|codex|claude).{0,300}((usage|quota|weekly|session|hour).{0,12}limit|limit.{0,12}reached|RESOURCE_EXHAUSTED)",
     "Your plan's limit is used up for now.",
     "Wait until it resets, or pick another maker for this picture.", ""),
    (r"GEMINI_API_KEY|Google sign-in", "Gemini isn't signed in.",
     "Add the Gemini key or sign in with Google, then try again.", "services"),
    (r"OPENAI_API_KEY", "OpenAI isn't signed in.", "Add the OpenAI key, then try again.", "services"),
    (r"credit balance|insufficient_quota|billing", "The provider says the account has no credit left.",
     "Add credit on the provider's own site, or pick a free option here.", "services"),
    (r"\b401\b|authentication_error|invalid.{0,10}api.key|API_KEY_INVALID",
     "The provider didn't accept the key.", "Check that the key in your keys file is complete and still active.",
     "services"),
    (r"\b429\b|rate.?limit|RESOURCE_EXHAUSTED", "The provider is limiting how fast you can ask.",
     "Wait a few minutes, then try again.", ""),
    (r"\b(500|502|503|529)\b|overloaded", "The provider's service is busy or down.",
     "Try again in a few minutes. Nothing here is broken.", ""),
    (r"SafetyError|blocked by SFW policy", "The safety check stopped this.",
     "Change the words it names, then try again.", ""),
    (r"declined this request", "The model declined to do this.", "Reword the idea and try again.", ""),
    (r"Connection|getaddrinfo|Max retries|timed? ?out|Name or service", "This PC couldn't reach the provider.",
     "Check your internet connection, then try again.", ""),
    (r"has no duration|Invalid data found|moov atom", "That file couldn't be read as a video.",
     "Export the clip again as an MP4 and add it again.", ""),
    (r"all silence", "Your clip has no speech in it that could be heard.",
     "Turn off \"Cut out pauses\", or add a clip with sound.", ""),
    (r"faster-whisper", "The caption listener isn't installed.",
     "Captions can still be timed from the script. To install it, see Tools.", "services"),
    (r"No bold font", "No font was found for the words on screen.", "Install the Inter font, then try again.", ""),
    (r"No space left|Errno 28|WinError 112", "This PC has run out of disk space.",
     "Free some space, then try again.", ""),
    (r"PermissionError|WinError 32|Access is denied", "Another program is holding one of the files.",
     "Close any player or editor showing this video, then try again.", ""),
    (r"not valid JSON|cut off at", "The model's reply was broken twice in a row.",
     "Try again. If it keeps happening, make the idea shorter.", ""),
    (r"valid(ation)? error", "The script is missing something or has a value it can't use.",
     "Open the details to see which part, fix that shot, then try again.", ""),
]


def explain(error: str) -> dict[str, Any]:
    error = redact(error)
    for pattern, what, todo, screen in _ERRORS:
        if re.search(pattern, error, re.IGNORECASE):
            if not what:                        # we wrote this one ourselves, in plain words
                said = error.split(": ", 2)[2]
                return {"what": said, "todo": "Fix that, then try again.", "screen": screen, "detail": error[-1500:],
                        "known": True}
            if "SafetyError" in error or "SFW policy" in error:
                terms = re.search(r"Disallowed terms: ([^.]+)", error)
                if terms:
                    todo = f"Change or remove: {terms.group(1)}. Then try again."
            return {"what": what, "todo": todo, "screen": screen, "detail": error.strip()[-1500:], "known": True}
    return {"what": "Something went wrong that this app doesn't recognise.",
            "todo": "Open the details. You can paste them to Claude to find out why.",
            "screen": "", "detail": error.strip()[-1500:], "known": False}


# When a measured rule fails: what's wrong, and what to do, for someone who doesn't edit video.
FIXES = {
    "Q1": ("The opening line is too long", "Cut the first line to 12 words or fewer."),
    "Q2": ("Too many words on screen", "Shorten the on-screen text to 6 words or fewer."),
    "Q3": ("The ask isn't clear", "Keep one ask, such as \"Comment TOOLS\", and make it the last shot."),
    "Q5": ("Some shots stay on screen too long", "Split the long shots in two, or cut words from them."),
    "Q6": ("Cuts miss the beat", "Move the cuts onto the beat, or use music with a slower beat."),
    "Q7": ("New shots arrive in silence", "Turn on sound effects."),
    "Q8": ("Too many colours", "Use fewer colours."),
    "Q9": ("Some text is hard to read", "Make the text lighter or its background darker."),
    "Q10": ("Text sits under the app's buttons", "Move the text away from the very top and bottom."),
    "Q11": ("Captions show too much at once", "Show fewer words at once in the captions."),
    "Q15": ("The picture isn't clean", "Add movement or a cut where it stands still or goes black."),
    "Q16": ("The sound level is off", "Make it again. If it's still off, turn the music down."),
    "Q17": ("This music can't be used", "Use music you own, or free music with its credit line."),
    "Q21": ("The video starts on a still picture", "Start on something that moves, with no black at the start."),
    "Q22": ("You start speaking too late", "Trim the start of your clip so you speak right away."),
    "Q23": ("Some pictures don't prove anything", "For each picture, say what it proves and what the viewer sees."),
    "Q24": ("Too many AI pictures", "Swap some for word cards or screen recordings."),
    "Q25": ("Some lines sound like a machine wrote them",
            "Say the flagged lines out loud, then write them the way you said them."),
    "Q27": ("There are bars at the edges", "Use a clip filmed upright."),
    "Q29": ("The file didn't come out as asked", "Make the video again."),
    "Q32": ("A number or proof has no source", "Name where the number or proof comes from."),
    "Q35": ("Picture notes are vague",
            "Describe the light and what's in the picture, not \"cinematic\" or \"realistic\"."),
}
# These measure your voice and your footage, so a silent stand-in can't pass or fail them.
NEEDS_YOUR_CLIP = {"Q15", "Q16", "Q21", "Q22", "Q27"}


def words(message: str) -> str:
    """The checks say "beat" and "CTA"; the screens say "shot" and "ask"."""
    message = re.sub(r"\bBeats\b", "Shots", message)
    message = re.sub(r"\bbeats\b", "shots", message)
    message = re.sub(r"\bBeat\b", "Shot", message)
    message = re.sub(r"\bbeat\b", "shot", message)
    message = message.replace("B-roll", "Picture").replace("add b-roll", "add a picture").replace("b-roll", "picture")
    message = message.replace("a call to action", "an ask, such as \"Follow for part 2\"")
    message = re.sub(r"\bCTA\b", "ask", message)
    message = re.sub(r"\[([\d, ]+)\]", r"\1", message)
    return message.replace("camera direction", "camera move")


def script_report(script: DirectedScript, *, max_sec: int = 60, brief: str = "") -> dict[str, Any]:
    """Every free script check in one list, each note tied to its shot."""
    empty = [i for i, b in enumerate(script.beats) if not b.vo.strip()]
    notes = [{"level": "fix", "shot": i, "text": "Write what is said in this shot."} for i in empty]
    review = review_script(script, max_duration_sec=max_sec)
    level = {"error": "fix", "warn": "improve", "tip": "tip"}
    for issue in review.issues:
        notes.append({"level": level.get(issue.severity, "tip"), "shot": issue.beat, "text": words(issue.message)})
    for p in validate_script(script, max_total_sec=max_sec, brief=brief):
        if "the limit is" in p.message:              # the review already says the length
            continue
        if "must prove something" in p.message:       # good advice, but nothing breaks without it
            notes.append({"level": "improve", "shot": p.beat, "text": FIXES["Q23"][1]})
            continue
        notes.append({"level": level.get(p.level, "tip"), "shot": p.beat, "text": words(p.message)})
    failed = {r.id for r in check_script(script) if r.status == "fail"}
    for i, b in enumerate(script.beats):
        if "Q2" in failed and len(b.on_screen.split()) > 6:
            notes.append({"level": "improve", "shot": i, "text": FIXES["Q2"][1]})
        if "Q32" in failed and (b.kind.value == "proof" or shows_number(b.on_screen)) and not b.source.strip():
            notes.append({"level": "improve", "shot": i, "text": FIXES["Q32"][1]})
    if "Q35" in failed:
        from ..visuals.look import vague_words

        for i, b in enumerate(script.beats):
            found = vague_words(f"{b.broll} {b.visual_proof}")
            if found:
                notes.append({"level": "improve", "shot": i,
                              "text": f"Replace {', '.join(found)} with what the light and the scene look like."})
    order = {"fix": 0, "improve": 1, "tip": 2}
    notes.sort(key=lambda n: (order[n["level"]], -1 if n["shot"] is None else n["shot"]))
    return {"score": 0 if empty else review.score, "seconds": script.est_duration(), "max_seconds": max_sec,
            "ready": not any(n["level"] == "fix" for n in notes), "notes": notes}


def quality_rows(results: list[dict[str, Any]], *, stand_in: bool = False,
                 silent: bool = False) -> list[dict[str, Any]]:
    from ..quality import BY_ID

    measured = {r["id"] for r in results if r["status"] != "skip"}
    rows = []
    for r in results:
        if r["status"] == "skip" and (r["id"] in measured or any(x["id"] == r["id"] for x in rows)):
            continue                             # two checks looked at this rule; keep the one that could tell
        rule, failed = BY_ID.get(r["id"]), r["status"] == "fail"
        problem, fix = FIXES.get(r["id"], (words(r["title"]), "")) if failed else (words(r["title"]), "")
        row = {**r, "title": problem, "fix": fix, "detail": words(r.get("detail", "")),
               "means": words(rule.check) if rule else ""}
        if stand_in and r["id"] in NEEDS_YOUR_CLIP:
            row.update(status="skip", title=words(r["title"]), fix="", detail="Counts once your own clip is in.")
        elif silent and r["id"] in ("Q16", "Q22"):
            row.update(status="skip", title=words(r["title"]), fix="", detail="There's no sound in this video yet.")
        rows.append(row)
    return rows
