"""The director's part of the 3D sets: when a shot gets one, and what is in it.

A shot gets a set when Blender is there and nothing better is asked for: its words name a place
there is a set for, they name the mascot, or it is a story's hook or last shot. The set stays the
same until the words move somewhere else, so a story doesn't jump between rooms.
"""
from __future__ import annotations

from ..direction.models import Beat, BeatKind
from ..stage3d import catalog, cutout
from ..stage3d.models import StageScene
from .plan import Camera, Layer, PlannedShot

# What the rule-based director would use only for want of something better.
_FILLERS = ("card", "three", "antigravity_image")
_MOVES = {BeatKind.HOOK: "push_in", BeatKind.PAYOFF: "pull_out", BeatKind.CTA: "push_in", BeatKind.PROOF: "handheld"}
_VARIETY = ("push_in", "orbit", "parallax", "rise", "pull_out", "pan_right")
_SUDDEN = {"shocked": "snap_zoom", "terrified": "vertigo", "surprised": "snap_zoom"}
_QUIET = (("curious", "surprised"), ("explaining", "presenting"), ("thinking", "confused"), ("whisper", "shh"))
_FRAMING = {BeatKind.HOOK: "wide", BeatKind.CTA: "medium", BeatKind.PROOF: "medium"}


def _words(beat: Beat) -> tuple[str, ...]:
    return beat.vo, beat.on_screen, beat.shot, beat.broll, beat.visual_proof


def scene_for(beat: Beat, wanted: str, status: dict[str, str | None], genre: str, i: int, total: int,
              prev_move: str | None, before: StageScene | None = None) -> StageScene | None:
    """The 3D scene for this shot, or None when another tool suits it better."""
    if status.get("blender", "off") is not None or wanted not in _FILLERS:
        return None
    if beat.visual not in ("", "motion", "photo") or (beat.motion and beat.visual == "motion"):
        return None                                          # the script asked for something else
    place = catalog.set_from_words(*_words(beat))
    if not place and before and beat.kind != BeatKind.ITEM:  # nothing says we left, so stay
        place = before.set
    story_end = genre == "story" and (beat.kind == BeatKind.HOOK or i in (0, total - 1))
    if not (place or catalog.names_mascot(*_words(beat)) or story_end):
        return None
    return build(beat, i, prev_move, place)


def build(beat: Beat, i: int = 0, prev_move: str | None = None, place: str = "") -> StageScene:
    """What the words of a shot suggest. Also the starting point when you pick a 3D set yourself."""
    text = _words(beat)
    place = place or catalog.set_from_words(*text) or "study"
    emotion = catalog.feeling(*text, kind=beat.kind.value)
    after = catalog.then(emotion) if beat.est_duration() >= 2.2 else ""
    light = catalog.light_for(emotion, place, *text)
    move = _SUDDEN.get(after) or _SUDDEN.get(emotion) or _MOVES.get(beat.kind) or _VARIETY[i % len(_VARIETY)]
    if prev_move and catalog.PLAIN_MOVE.get(move, move) == prev_move:
        move = next(m for m in (*_VARIETY[i % len(_VARIETY):], *_VARIETY) if catalog.PLAIN_MOVE.get(m, m) != prev_move)
    if emotion == "explaining":                              # nothing in the words: listen, wonder, tell, in turn
        emotion, after = _QUIET[i % len(_QUIET)]
        after = after if beat.est_duration() >= 2.2 else ""
        light = catalog.light_for(emotion, place, *text)
    return StageScene(set=place, character=catalog.default_character(), emotion=emotion, emotion_to=after, light=light,
                      camera=move, framing=_FRAMING.get(beat.kind, "wide"))


def guide_for(beat: Beat, tool: str, status: dict[str, str | None]) -> Layer | None:
    """The mascot over a picture, when the shot's words name it and there is no 3D set."""
    from .tools import TOOLS

    if status.get("mascot", "off") is not None or TOOLS[tool].makes != "picture" or tool == "card":
        return None
    if not catalog.names_mascot(*_words(beat)):
        return None
    return mascot_layer(build(beat))


def mascot_layer(scene: StageScene) -> Layer:
    return Layer(tool="mascot", role="overlay", stage=scene, box=cutout.BOX[scene.place], key_background=False, depth=1.4)


def why(scene: StageScene) -> str:
    info = catalog.sets()[scene.set]
    return f"the words fit the set \"{info['name'].lower()}\", so the mascot can act it out there"


# ── one camera for the plan and the set ───────────────────────────────────────

def camera_of(scene: StageScene) -> Camera:
    """The plan's camera for a 3D shot, so the rules can count how varied the moves are."""
    move = catalog.PLAIN_MOVE.get(scene.camera, scene.camera)
    return Camera(move=move, strength=0.0 if move == "static" else 0.12, shake_px=9 if move == "handheld" else 0)


def with_move(scene: StageScene | None, camera: Camera | None) -> StageScene:
    """A plan edited by hand or by the lead may change only the shot's camera: the set follows it."""
    scene = scene or StageScene(character=catalog.default_character())
    if camera and catalog.PLAIN_MOVE.get(scene.camera, scene.camera) != camera.move:
        return scene.model_copy(update={"camera": camera.move})
    return scene


def follow_set(shot: PlannedShot, before: StageScene | None) -> None:
    """The lead writes a 3D shot's move into its set, as `brief` asks. Take it over for the shot too,
    or the shot's old move would win."""
    scene = shot.base.stage if shot.base.tool == "blender" else None
    if scene and "camera" in scene.model_fields_set and (before is None or scene.camera != before.camera):
        shot.camera = camera_of(scene)


def technique(cam: Camera) -> tuple[str, str]:
    names = {"push_in": ("Dolly in through the set", "the camera really moves, so the room slides past"),
             "pull_out": ("Dolly out through the set", "stepping back shows where we are"),
             "orbit": ("Orbit inside the set", "the room turns behind the character"),
             "parallax": ("Sideways track", "near things pass faster than far ones"),
             "handheld": ("Handheld inside the set", "small shakes make it feel caught on camera"),
             "static": ("Locked-off set", "only the character and the light move"),
             "tilt_up": ("Low rise", "the camera climbs from the floor to the face"),
             "tilt_down": ("Tilt down into the set", "from the ceiling down to the face")}
    return names.get(cam.move, ("Track across the set", "the camera travels past the character"))


def brief(status: dict[str, str | None]) -> str:
    """What the lead director is told about the sets, when this computer can render them."""
    if status.get("blender", "off") is not None and status.get("mascot", "off") is not None:
        return ""
    emotions: dict[str, list[str]] = {}
    for name, info in catalog.emotions().items():
        emotions.setdefault(catalog.GROUPS.get(info["group"], info["group"]), []).append(name)
    sets = "; ".join(f"{k} ({v['about']} own light: {v['light']}"
                     + (f", not {', '.join(v['without'])}" if v["without"] else "") + ")" for k, v in catalog.sets().items())
    return (
        "\nThe blender tool renders a real 3D set with the channel's mascot acting in it. Fill the layer's `stage`: "
        "set, character, emotion, emotion_to (what it changes to), light, light_to, change_at (0 to 1), camera, "
        "framing. It takes minutes to render, so use it where a place or a feeling matters, stay in one set while the "
        "story does, and let the light and the emotion change together. The camera move is `stage.camera`.\n"
        f"Sets: {sets}\nCharacters: {', '.join(catalog.CHARACTERS)}, or \"\" for an empty set (use "
        f"{catalog.default_character()} unless the script names another)\n"
        f"Emotions: {'; '.join(f'{g}: ' + ', '.join(n) for g, n in emotions.items())}\n"
        f"Lights: {', '.join(catalog.LIGHTS)}\nMoves: {', '.join(catalog.MOVES)}. Framing: {', '.join(catalog.FRAMING)}.\n"
        "The mascot tool is an overlay layer (role overlay) that lays the mascot over a picture: same `stage` fields, "
        "plus place (left, centre, right). No words inside a 3D set: on-screen text is added later.\n")
