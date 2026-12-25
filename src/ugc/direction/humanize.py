"""Spot the tells that make a script or caption read as machine-written.

Idea from the Humanizer skill bundled in Ootto-AI/claude-content-skills (MIT), itself based on
Wikipedia's "Signs of AI writing". The word list and rules below are this repo's own.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

STOCK_WORDS = (
    "delve", "tapestry", "testament to", "game-changer", "game changer", "unlock the power",
    "elevate your", "in today's fast-paced", "seamlessly", "leverage", "revolutionize",
    "navigate the", "embark on", "the world of", "dive into", "let's dive", "unleash",
    "supercharge", "cutting-edge", "in the realm of", "boost your", "harness the power",
)
STAGED_OPENERS = ("here's the thing", "let's be honest", "the truth is", "imagine this",
                  "picture this", "ever wondered", "in this video")
_NOT_BUT = re.compile(r"\b(it'?s|this is|that'?s) not (just )?[^.,;]{1,40}[,;] (it'?s|but)\b", re.IGNORECASE)
_DASH = re.compile("[\u2014\u2013]|\\s-\\s")


class Tell(BaseModel):
    kind: str
    text: str


def find_tells(text: str) -> list[Tell]:
    low = text.lower()
    tells = [Tell(kind="stock phrase", text=w) for w in STOCK_WORDS if w in low]
    tells += [Tell(kind="staged opener", text=o) for o in STAGED_OPENERS if low.lstrip().startswith(o)]
    tells += [Tell(kind="not X but Y", text=m.group(0)) for m in _NOT_BUT.finditer(text)]
    if len(_DASH.findall(text)) >= 2:
        tells.append(Tell(kind="dashes", text=f"{len(_DASH.findall(text))} dashes"))
    return tells
