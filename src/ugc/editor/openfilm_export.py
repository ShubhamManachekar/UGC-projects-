"""Export an edit as an OpenFilm project, so it can be opened, changed by hand and rendered in
OpenFilm Studio (https://github.com/openfilm/openfilm, MIT).

The project follows the OpenFilm Protocol 0.1: `film.html` cuts the original footage (each kept
range is a `<video>` clip with a `#t=in,out` fragment, so jump cuts stay editable), a page
`scenes/panel.html` draws the split-screen panel as a function of t, and a caption track holds
the word-timed captions. Open it with:  npx -y openfilm@latest open <folder>
"""
from __future__ import annotations

import html
import json
import shutil
from pathlib import Path

from ..direction.models import DirectedScript, Template
from .captions import Word, write_vtt
from .render import ACCENT, BG, LABEL, PANEL_H, H, W
from .timeline import BeatSpan


def _hex(c: str) -> str:
    return "#" + c.removeprefix("0x")


PANEL_PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Panel</title>
<style>
  html, body { margin: 0; width: 100%; height: 100%; background: __BG__; overflow: hidden;
               font-family: Inter, "Segoe UI", Arial, sans-serif; color: #fff; }
  #counter { position: absolute; left: 60px; top: 66px; padding: 6px 22px; border-radius: 28px;
             background: #fff; color: #111; font-weight: 800; font-size: 38px; }
  #squares { position: absolute; left: 270px; top: 76px; display: flex; gap: 10px; }
  #squares i { width: 28px; height: 28px; border: 3px solid rgba(255,255,255,.35); border-radius: 6px; }
  #squares i.on { background: __ACCENT__; border-color: __ACCENT__; }
  #headline { position: absolute; left: 60px; right: 60px; top: 50%; text-align: center;
              font-weight: 800; font-size: 92px; line-height: 1.08; transform: translateY(-60%); }
  #label { position: absolute; left: 0; right: 0; top: 820px; text-align: center;
           font-weight: 700; font-size: 40px; color: __LABEL__; }
  body.th { background: transparent; }
  body.th #headline { font-size: 76px; background: rgba(0,0,0,.55); padding: 20px 26px;
                      border-radius: 18px; left: 80px; right: 80px; }
  body.th #squares, body.th #label { display: none; }
</style>
</head>
<body class="__MODE__">
<div id="counter"></div><div id="squares"></div><div id="headline"></div><div id="label"></div>
<script>
const BEATS = __BEATS__;
const DURATION = __DURATION__;
const items = BEATS.filter(b => b.counter);
const squares = document.getElementById('squares');
for (const _ of items) squares.appendChild(document.createElement('i'));
function frame(t) {
  const b = BEATS.find(x => t >= x.start && t < x.end) || BEATS[BEATS.length - 1];
  const k = Math.min(1, Math.max(0, (t - b.start) / 0.18));          // pop-in, from t only
  const counter = document.getElementById('counter');
  counter.textContent = b.counter; counter.style.display = b.counter ? 'block' : 'none';
  const head = document.getElementById('headline');
  head.textContent = b.headline; head.style.opacity = k;
  head.style.transform = `translateY(-60%) scale(${0.92 + 0.08 * k})`;
  const label = document.getElementById('label');
  label.textContent = b.label; label.style.opacity = k;
  [...squares.children].forEach((sq, i) => sq.classList.toggle('on', t >= items[i].start));
}
window.film = { frame, duration: DURATION, width: __W__, height: __PH__,
                ready: () => document.fonts.ready };
if (!window.filmHost) {
  const t0 = performance.now();
  const loop = () => { frame(((performance.now() - t0) / 1000) % DURATION); requestAnimationFrame(loop); };
  Promise.resolve(window.film.ready()).then(loop);
}
</script>
</body>
</html>
"""


def export_openfilm(
    *,
    out_dir: Path,
    footage: Path,
    keep: list[tuple[float, float]],
    spans: list[BeatSpan],
    words: list[Word],
    script: DirectedScript,
    template: Template,
    music: str | None = None,
) -> Path:
    """Write film.html, scenes/panel.html, captions.vtt and the media into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "assets").mkdir(exist_ok=True)
    (out_dir / "scenes").mkdir(exist_ok=True)
    src = out_dir / "assets" / f"footage{footage.suffix.lower()}"
    if not src.exists():
        shutil.copy(footage, src)
    duration = round(spans[-1].end, 3) if spans else round(sum(b - a for a, b in keep), 3)
    split = template == Template.SPLIT_LISTICLE

    beats = [{"start": s.start, "end": s.end, "counter": s.counter, "headline": s.headline,
              "label": s.label} for s in spans]
    page = (PANEL_PAGE.replace("__BEATS__", json.dumps(beats, ensure_ascii=False))
            .replace("__DURATION__", f"{duration}").replace("__BG__", _hex(BG))
            .replace("__ACCENT__", _hex(ACCENT)).replace("__LABEL__", _hex(LABEL))
            .replace("__MODE__", "split" if split else "th").replace("__W__", str(W)).replace("__PH__", str(PANEL_H if split else 560)))
    (out_dir / "scenes" / "panel.html").write_text(page, encoding="utf-8")
    write_vtt(words, out_dir / "captions.vtt", line="48%" if split else "70%")

    box = (f"left: 0px; top: {PANEL_H}px; width: {W}px; height: {H - PANEL_H}px"
           if split else f"left: 0px; top: 0px; width: {W}px; height: {H}px")
    clips, at = [], 0.0
    for n, (a, b) in enumerate(keep, 1):
        clips.append(f'  <video id="take{n}" src="assets/{src.name}#t={a:.3f},{b:.3f}" '
                     f'at="{at:.3f}" class="speaker" style="{box}"></video>')
        at += b - a
    panel_box = (f"left: 0px; top: 0px; width: {W}px; height: {PANEL_H}px" if split
                 else f"left: 0px; top: 120px; width: {W}px; height: 560px")

    tracks = [
        '<section>\n  <track kind="captions" src="captions.vtt" srclang="en" label="Captions">\n</section>',
        f'<section>\n  <iframe id="panel" src="scenes/panel.html" style="{panel_box}"></iframe>\n</section>',
        "<section>\n" + "\n".join(clips) + "\n</section>",
    ]
    if music and Path(music).is_file():
        m = out_dir / "assets" / f"music{Path(music).suffix.lower()}"
        shutil.copy(music, m)
        tracks.append(f'<section>\n  <audio id="music" src="assets/{m.name}#t=0,{duration:.3f}" '
                      f'volume="0.22"></audio>\n</section>')

    film = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width={W}, height={H}">
<title>{html.escape(script.title)}</title>
<style>
  .speaker {{ object-fit: cover; }}
</style>
</head>
<body>
{chr(10).join(tracks)}
</body>
</html>
"""
    (out_dir / "film.html").write_text(film, encoding="utf-8")
    (out_dir / "directed_script.json").write_text(script.model_dump_json(indent=2), encoding="utf-8")
    return out_dir / "film.html"
