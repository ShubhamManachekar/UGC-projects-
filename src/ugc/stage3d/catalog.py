"""What can be picked for a 3D shot, in plain words, and how words in a script point to it.

Sets describe themselves: each file in `scene/sets` starts with an `INFO` table, read here
without running the file (it needs Blender). Emotions come from the mascot's own table.
"""
from __future__ import annotations

import ast
import functools
import re
import runpy
from pathlib import Path
from typing import Any

SCENE = Path(__file__).with_name("scene")

# Every design moves with the same controls, so changing the mascot changes nothing else. A new
# design is one entry here and one style in scene/rig/mascot.py.
CHARACTERS: dict[str, dict[str, str]] = {
    "jugnu": {"name": "Jugnu, the firefly", "style": "firefly", "about": "Its belly is a lamp that lights the room."},
    "mitti": {"name": "Mitti, the clay pot", "style": "clay", "about": "Warm terracotta with a green sprout."},
    "siyar": {"name": "Siyar, the jackal", "style": "jackal", "about": "Pointed ears, a tail and a sly grin."},
}

LIGHTS: dict[str, tuple[str, str]] = {
    "studio": ("Soft and even", "Clear light from the front. Good for explaining."),
    "lamp": ("Warm lamps", "The lamps in the room are on, the rest is cool night."),
    "moonlight": ("Moonlight", "Lamps off, blue light from the side."),
    "lightning": ("Lightning", "Dark, with flashes that light up everything."),
    "flicker": ("Flickering lamp", "A bad bulb that keeps cutting out."),
    "torch": ("Torch from below", "One warm light under the face."),
    "ghost": ("Ghostly, from below", "Green from below, violet behind."),
    "alert": ("Red alarm", "Red light that pulses."),
    "rim": ("Outline only", "Dark in front, bright edges."),
    "golden": ("Golden evening", "Low orange sun from the side."),
    "daylight": ("Daylight", "Bright and open."),
    "idea": ("Bright idea", "Warm light from all around, like a bulb coming on."),
}

MOVES: dict[str, tuple[str, str]] = {
    "static": ("Hold still", "Calm. Lets the face do the work."),
    "push_in": ("Push in", "Rolls closer. Says: this matters."),
    "pull_out": ("Pull out", "Rolls back and shows the room."),
    "pan_left": ("Slide left", "Travels left past the subject."),
    "pan_right": ("Slide right", "Travels right past the subject."),
    "tilt_up": ("Tilt up", "From the feet up to the face."),
    "tilt_down": ("Tilt down", "From the ceiling down to the face."),
    "orbit": ("Orbit", "Circles around. The room turns behind."),
    "parallax": ("Parallax", "Slides sideways but keeps looking, so near and far come apart."),
    "handheld": ("Handheld", "Small shakes. Feels live and close."),
    "snap_zoom": ("Snap zoom", "A sudden jump closer. Good for a shock."),
    "vertigo": ("Vertigo", "The room stretches while the subject stays the same size."),
    "rise": ("Rise", "From near the floor up to eye level."),
}
# The nearest plain camera move, for the rules that count how varied a video is.
PLAIN_MOVE = {"snap_zoom": "push_in", "vertigo": "pull_out", "rise": "tilt_up"}
FRAMING = {"wide": ("Whole body", "The room is part of the picture."),
           "medium": ("Waist up", "Hands and face."),
           "close": ("Face", "For feelings.")}
GROUPS = {"warm": "Warm", "story": "Telling the story", "fear": "Surprise and fear", "sad": "Sad and tired",
          "dark": "Anger, mischief, spooky"}
_EMOTION_NAMES = {"shh": "Shh, quiet", "idea": "Got an idea", "one": "Counting: one", "two": "Counting: two",
                  "three": "Counting: three", "awe": "In awe", "ghost_story": "Telling a ghost story",
                  "pointing_you": "Pointing at you", "pointing_side": "Pointing to the side",
                  "thumbs_up": "Thumbs up", "creeped": "Creeped out", "love": "In love", "pain": "In pain",
                  "shrug": "Shrugging", "laugh": "Laughing", "giggle": "Giggling", "whisper": "Whispering a secret",
                  "warning": "Giving a warning", "salute": "Saluting", "wink": "Winking", "listening": "Listening",
                  "facepalm": "Hand on forehead", "possessed": "Possessed, floating"}


# ── what there is ─────────────────────────────────────────────────────────────

@functools.lru_cache(maxsize=1)
def sets() -> dict[str, dict[str, Any]]:
    found = {}
    for path in sorted((SCENE / "sets").glob("*.py")):
        info = _info(path)
        if info and not path.stem.startswith("_"):
            found[path.stem] = {"light": "lamp", "words": [], "without": [], "about": "", **info}
    return found


def _info(path: Path) -> dict[str, Any] | None:
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "INFO" for t in node.targets):
            return ast.literal_eval(node.value)
    return None


@functools.lru_cache(maxsize=1)
def emotions() -> dict[str, dict[str, str]]:
    """name -> {name, hindi, group}. The table is plain numbers, so it reads without Blender."""
    table = runpy.run_path(str(SCENE / "rig" / "emotions.py"))["E"]
    return {k: {"name": _EMOTION_NAMES.get(k, k.replace("_", " ").capitalize()), "hindi": v[0], "group": v[1]}
            for k, v in table.items()}


def default_character() -> str:
    """The channel's mascot: `stage3d.mascot` in config/providers.yaml."""
    from .. import config

    name = str((config.providers().get("stage3d") or {}).get("mascot") or "jugnu")
    return name if name in CHARACTERS else "jugnu"


def options() -> dict[str, Any]:
    """Everything the screens and the lead director can choose from."""
    return {
        "sets": [{"id": k, "name": v["name"], "about": v["about"], "without": v["without"], "light": v["light"]}
                 for k, v in sets().items()],
        "characters": [{"id": k, "name": v["name"], "about": v["about"]} for k, v in CHARACTERS.items()]
        + [{"id": "none", "name": "Nobody", "about": "The set alone."}],
        "mascot": default_character(),
        "emotions": [{"id": k, "name": v["name"], "group": GROUPS.get(v["group"], v["group"])}
                     for k, v in sorted(emotions().items(), key=lambda kv: list(GROUPS).index(kv[1]["group"]))],
        "lights": [{"id": k, "name": n, "about": a} for k, (n, a) in LIGHTS.items()],
        "moves": [{"id": k, "name": n, "about": a} for k, (n, a) in MOVES.items()],
        "framings": [{"id": k, "name": n, "about": a} for k, (n, a) in FRAMING.items()],
    }


# ── what the words of a shot point to ─────────────────────────────────────────

# First match wins, so the strong words come first.
_FEELS = [
    ("terrified", "terrified horror चीख़ चीख दहशत काँप कांप"),
    ("shocked", "shock shocked suddenly impossible अचानक सदमा चौंक असंभव"),
    ("scared", "scared afraid fear ghost डर डरा डरावना डरावनी भूत ख़ौफ़ खौफ"),
    ("creeped", "creepy eerie shadow अजीब परछाई परछाईं साया"),
    ("shh", "quiet silence silent hush ख़ामोश खामोश सन्नाटा चुप"),
    ("whisper", "secret whisper राज़ राज रहस्य"),
    ("crying", "crying died death रोया रोई मौत"),
    ("sad", "sad alone lonely lost अकेला अकेली उदास दुख"),
    ("angry", "angry anger गुस्सा ग़ुस्सा"),
    ("laugh", "funny laugh joke हँसी हंसी मज़ाक मजाक"),
    ("idea", "idea solution answer trick तरीका तरीक़ा जवाब हल"),
    ("searching", "search find clue evidence proof सबूत सुराग तलाश खोज"),
    ("confused", "why how confused क्यों कैसे उलझन"),
    ("warning", "warning careful danger never सावधान ख़तरा खतरा मत"),
    ("pointing_you", "you your comment follow आप आपका आपने तुम कमेंट फॉलो फ़ॉलो"),
    ("excited", "free amazing win best मुफ़्त मुफ्त ज़बरदस्त जबरदस्त"),
    ("welcome", "welcome hello स्वागत नमस्ते"),
]
_LIGHT_WORDS = [
    ("lightning", "lightning thunder storm बिजली तूफ़ान तूफान आँधी"),
    ("flicker", "flicker bulb power cut टिमटिमा बल्ब झपक"),
    ("alert", "alarm danger emergency ख़तरा खतरा"),
    ("torch", "torch candle टॉर्च मोमबत्ती दीया"),
    ("moonlight", "moon midnight dark चाँद चांद अँधेरा अंधेरा आधी रात"),
    ("golden", "sunset evening शाम"),
    ("idea", "idea solution हल तरीका"),
]
_GROUP_LIGHT = {"fear": "flicker", "dark": "ghost", "sad": "moonlight"}
_THEN = {"scared": "terrified", "creeped": "scared", "shocked": "scared", "confused": "thinking", "searching": "idea",
         "whisper": "shh", "warning": "pointing_you", "curious": "surprised", "explaining": "presenting",
         "sad": "disappointed", "excited": "thumbs_up", "welcome": "pointing_you", "idea": "excited"}


def _has(text: str, words: list[str]) -> bool:
    """A word of the list stands in the text by itself. Hindi endings may follow (कमरा, कमरे में)."""
    for w in words:
        if re.search(rf"(?<!\w){re.escape(w.lower())}(?![a-z0-9])", text):
            return True
    return False


def set_from_words(*texts: str) -> str:
    """The set these words are about, or ""."""
    text = " ".join(t for t in texts if t).lower()
    counted = {name: sum(_has(text, [w]) for w in info["words"]) for name, info in sets().items()}
    best = max(counted, key=lambda k: counted[k], default="")
    return best if best and counted[best] else ""


def names_mascot(*texts: str) -> bool:
    text = " ".join(t for t in texts if t).lower()
    return _has(text, ["mascot", *CHARACTERS, "जुगनू", "मिट्टी का घड़ा", "सियार"])


def feeling(*texts: str, kind: str = "") -> str:
    text = " ".join(t for t in texts if t).lower()
    for emotion, words in _FEELS:
        if _has(text, words.split()):
            return emotion
    return {"hook": "curious", "cta": "pointing_you", "payoff": "surprised", "proof": "searching",
            "item": "presenting"}.get(kind, "explaining")


def light_for(emotion: str, set_name: str, *texts: str) -> str:
    text = " ".join(t for t in texts if t).lower()
    info = sets()[set_name]
    for look, words in _LIGHT_WORDS:
        if look not in info["without"] and _has(text, words.split()):
            return look
    return _GROUP_LIGHT.get(emotions()[emotion]["group"], info["light"])


def then(emotion: str) -> str:
    """A natural second beat for an emotion, so a longer shot doesn't freeze on one face."""
    return _THEN.get(emotion, "")


def style_of(character: str) -> str:
    return CHARACTERS[character]["style"] if character else ""
