"""Name the look instead of asking for "realistic" (idea from reel 19, rigmatik).

Image and video models do little with "realistic", "cinematic" or "high quality". They respond
to named techniques: where the light comes from, what glows, what reflects, what is in focus.
A *look* is a short list of those techniques. `vague_words()` finds the empty adjectives so the
script gate and the prompts can replace them.
"""
from __future__ import annotations

import re

VAGUE = ("realistic", "photorealistic", "hyperrealistic", "hyper-realistic", "ultra realistic",
         "cinematic", "high quality", "best quality", "masterpiece", "stunning", "beautiful",
         "amazing", "epic", "4k", "8k", "ultra hd", "highly detailed", "professional looking")
_VAGUE_RE = re.compile(r"\b(" + "|".join(re.escape(v) for v in VAGUE) + r")\b", re.IGNORECASE)

LOOKS: dict[str, list[str]] = {
    # Night street, as in the reel: what glows, what reflects, what the air does.
    "neon_night": ["emissive neon signs with soft bloom spilling onto nearby walls",
                   "wet ground reflecting the signs", "light volumetric haze",
                   "warm practical lights against a cool blue ambient", "rim light on the subject",
                   "shallow depth of field on the background lights"],
    "golden_hour": ["low warm sun from the side", "long soft shadows", "warm key, cool fill",
                    "gentle lens flare", "backlit dust in the air", "shallow depth of field"],
    "studio_product": ["large soft key light from above left", "white bounce fill", "edge rim light",
                       "seamless backdrop", "contact shadow under the product", "crisp focus on the label"],
    "paper_craft": ["layered paper cut-outs with visible thickness", "soft drop shadows between layers",
                    "flat even light", "visible paper grain", "limited palette of three colours"],
    "documentary": ["available light from windows", "slight handheld framing", "natural skin tones",
                    "background in soft focus", "no colour grading beyond a mild contrast curve"],
}


def vague_words(text: str) -> list[str]:
    """The empty adjectives in a prompt or a b-roll note, lower-cased, in order, no repeats."""
    seen: list[str] = []
    for m in _VAGUE_RE.finditer(text or ""):
        w = m.group(1).lower()
        if w not in seen:
            seen.append(w)
    return seen


def strip_vague(text: str) -> str:
    """Drop the empty adjectives (and the comma after each), tidy what is left."""
    out = re.sub(_VAGUE_RE.pattern + r"\s*,?\s*", "", text or "", flags=re.IGNORECASE)
    out = re.sub(r"\s+([,.])", r"\1", out)
    return re.sub(r"\s{2,}", " ", out).strip(" ,")


def look_terms(name: str | None) -> list[str]:
    if not name:
        return []
    if name not in LOOKS:
        raise ValueError(f"Unknown look {name!r}; use one of {', '.join(LOOKS)}")
    return LOOKS[name]


def with_look(prompt: str, name: str | None) -> str:
    """The prompt with its empty adjectives replaced by the look's named techniques."""
    terms = look_terms(name)
    if not terms:
        return prompt
    return f"{strip_vague(prompt)}. Lighting and look: {'; '.join(terms)}"
