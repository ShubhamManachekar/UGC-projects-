"""Draw the demo's picture layers (original art, made in code, free to use): two scenes, each a
back, middle and front layer with transparency, for parallax and push-in shots.

    python examples/make_demo_art.py            # writes content/demo_art/<scene>/0_back.png ...

The director treats a folder of pictures as layers: the first is the base, the rest sit in front
and travel faster when the camera moves (parallax).
"""
from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

W, H = 1080, 1920


def svg(body: str, defs: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
            f'viewBox="0 0 {W} {H}"><defs>{defs}</defs>{body}</svg>')


def ridge(rng: random.Random, base: float, amp: float, step: int, rough: float) -> str:
    pts, y = [], base
    for x in range(-40, W + 80, step):
        y = max(base - amp, min(base + amp, y + rng.uniform(-rough, rough)))
        pts.append(f"{x},{y:.0f}")
    return " ".join([f"-40,{H}", *pts, f"{W + 80},{H}"])


def valley(rng: random.Random) -> list[str]:
    back = svg(
        '<rect width="100%" height="100%" fill="url(#sky)"/>'
        '<circle cx="700" cy="760" r="230" fill="url(#sun)"/><circle cx="700" cy="760" r="96" fill="#ffe2a8"/>',
        '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b1f4a"/>'
        '<stop offset="0.45" stop-color="#7a4f8c"/><stop offset="0.7" stop-color="#f39a6b"/>'
        '<stop offset="1" stop-color="#ffd49a"/></linearGradient>'
        '<radialGradient id="sun"><stop offset="0" stop-color="#ffd27f" stop-opacity="0.9"/>'
        '<stop offset="1" stop-color="#ffd27f" stop-opacity="0"/></radialGradient>')
    far = ridge(rng, 980, 120, 40, 38)
    near = ridge(rng, 1180, 140, 30, 46)
    mid = svg(f'<polygon points="{far}" fill="#5b4a7d" opacity="0.92"/>'
              f'<polygon points="{near}" fill="#3a2f58"/>'
              '<rect y="1420" width="100%" height="500" fill="#2a2342"/>')
    rocks = ridge(rng, 1640, 90, 24, 40)
    blades = "".join(
        f'<path d="M{x},{H} q{rng.uniform(-30, 30):.0f},-{h / 2:.0f} {rng.uniform(-50, 50):.0f},-{h:.0f}" '
        f'stroke="#140f22" stroke-width="{rng.uniform(4, 9):.1f}" fill="none"/>'
        for x, h in ((rng.uniform(0, W), rng.uniform(160, 420)) for _ in range(70)))
    front = svg(f'<polygon points="{rocks}" fill="#191428"/>{blades}')
    return [back, mid, front]


def city(rng: random.Random) -> list[str]:
    stars = "".join(f'<circle cx="{rng.uniform(0, W):.0f}" cy="{rng.uniform(0, 900):.0f}" '
                    f'r="{rng.uniform(1, 2.6):.1f}" fill="#fff" opacity="{rng.uniform(0.3, 0.9):.2f}"/>'
                    for _ in range(120))
    back = svg('<rect width="100%" height="100%" fill="url(#sky)"/>' + stars +
               '<circle cx="300" cy="520" r="70" fill="#f3efe0"/><circle cx="300" cy="520" r="200" fill="url(#moon)"/>',
               '<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#050816"/>'
               '<stop offset="0.6" stop-color="#14204a"/><stop offset="1" stop-color="#2d5a7a"/></linearGradient>'
               '<radialGradient id="moon"><stop offset="0" stop-color="#cfe3ff" stop-opacity="0.35"/>'
               '<stop offset="1" stop-color="#cfe3ff" stop-opacity="0"/></radialGradient>')
    blocks, x = [], -20
    while x < W:
        w, h = rng.uniform(80, 170), rng.uniform(380, 820)
        top = 1500 - h
        blocks.append(f'<rect x="{x:.0f}" y="{top:.0f}" width="{w:.0f}" height="{h + 500:.0f}" fill="#0d1530"/>')
        for wy in range(int(top) + 24, 1480, 34):
            for wx in range(int(x) + 14, int(x + w) - 14, 26):
                if rng.random() < 0.38:
                    col = rng.choice(["#ffcf7a", "#ffe6a6", "#8fd3ff"])
                    blocks.append(f'<rect x="{wx}" y="{wy}" width="12" height="18" fill="{col}" '
                                  f'opacity="{rng.uniform(0.55, 1):.2f}"/>')
        x += w + rng.uniform(4, 20)
    mid = svg("".join(blocks) + '<rect y="1500" width="100%" height="420" fill="#0a1024"/>')
    front = svg(
        '<rect x="130" y="760" width="22" height="1160" fill="#05070f"/>'
        '<rect x="100" y="740" width="120" height="34" rx="10" fill="#05070f"/>'
        '<circle cx="160" cy="790" r="160" fill="url(#lamp)"/><circle cx="160" cy="784" r="20" fill="#ffe7b0"/>'
        '<rect y="1640" width="100%" height="16" fill="#05070f"/>'
        + "".join(f'<rect x="{x}" y="1656" width="10" height="270" fill="#05070f"/>' for x in range(0, W, 60))
        + '<rect y="1760" width="100%" height="160" fill="#05070f"/>',
        '<radialGradient id="lamp"><stop offset="0" stop-color="#ffd58a" stop-opacity="0.75"/>'
        '<stop offset="1" stop-color="#ffd58a" stop-opacity="0"/></radialGradient>')
    return [back, mid, front]


def main(out: str = "content/demo_art") -> None:
    rng = random.Random(7)
    for name, make in (("valley", valley), ("city", city)):
        folder = Path(out) / name
        folder.mkdir(parents=True, exist_ok=True)
        for i, (label, body) in enumerate(zip(("back", "mid", "front"), make(rng))):
            src = folder / f"{i}_{label}.svg"
            src.write_text(body, encoding="utf-8")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-frames:v", "1",
                            str(src.with_suffix(".png"))], check=True)
            src.unlink()
        print(folder)


if __name__ == "__main__":
    main(*sys.argv[1:])
