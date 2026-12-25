// Draws a Three.js scene in code and writes one SVG per frame, no browser or GPU needed.
// three's Projector flattens the 3D scene into depth-sorted triangles; we shade them flat
// (Lambert from one key light) and ffmpeg rasterises the SVGs (librsvg) into a video.
//
//   node three_scene.mjs spec.json frames_dir
//
// spec: {kind, width, height, fps, duration, title, subtitle, values, labels, palette:{bg,ink,accent}}
import fs from "node:fs";
import path from "node:path";
import * as THREE from "three";
import { Projector, RenderableFace } from "three/addons/renderers/Projector.js";

const [specPath, outDir] = process.argv.slice(2);
const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
const W = spec.width, H = spec.height, FPS = spec.fps, N = Math.round(spec.duration * FPS);
const pal = { bg: "#11131a", ink: "#f4f1ea", accent: "#ff5a36", ...(spec.palette || {}) };
fs.mkdirSync(outDir, { recursive: true });

// ── motion helpers ───────────────────────────────────────────────────────────
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
const easeInOut = (x) => { x = clamp01(x); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const easeOutBack = (x) => { x = clamp01(x); const c = 1.70158; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
// Seeded random so every render of a spec is identical.
let seed = 1234567;
const rand = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(spec.fov || 40, W / H, 0.1, 200);
const light = new THREE.Vector3(-0.4, 0.8, 0.6).normalize();
const mat = (hex, emissive = 0) => {
  const m = new THREE.MeshBasicMaterial({ color: new THREE.Color(hex) });
  m.userData.emissive = emissive;                 // 0..1: how much the face glows on its own
  return m;
};
const box = (w, h, d, hex, emissive = 0) => new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(hex, emissive));
const portrait = H > W;
// Lighting for scenes that set `look.lit`: ambient + key + fill + coloured point lights + glow.
// Other scenes keep the original one-light flat shading.
const look = { lit: false, sky: null, glow: null };
const pointLights = [];                           // {pos: Vector3, color: Color, intensity, range}
const fill = new THREE.Vector3(0.6, 0.2, -0.5).normalize();

// ── scenes ───────────────────────────────────────────────────────────────────
// Each returns update(t, frame) that poses the scene for time t (seconds).
const SCENES = {
  // Pop-up windows pile up toward the camera, each landing with overshoot and a small settle.
  windows() {
    const n = Math.max(3, Math.min(12, (spec.values || []).length || 7));
    const wins = [];
    for (let i = 0; i < n; i++) {
      const g = new THREE.Group();
      const body = box(3.2, 2.1, 0.08, i % 3 === 0 ? pal.accent : pal.ink);
      const bar = box(3.2, 0.32, 0.1, pal.bg); bar.position.set(0, 0.9, 0.01);
      const dot = box(0.18, 0.18, 0.12, pal.accent); dot.position.set(-1.38, 0.9, 0.03);
      for (let l = 0; l < 3; l++) {               // text lines on the window
        const line = box(2.4 - l * 0.6, 0.12, 0.1, pal.bg); line.position.set(-0.3 + l * 0.3, 0.35 - l * 0.35, 0.02);
        g.add(line);
      }
      g.add(body, bar, dot);
      g.userData = { x: (rand() - 0.5) * (portrait ? 1.6 : 4.5), y: (rand() - 0.5) * (portrait ? 3.6 : 2.2) - (portrait ? 1.8 : 0),
                     rz: (rand() - 0.5) * 0.5, start: 0.25 + i * (spec.duration * 0.6) / n };
      scene.add(g); wins.push(g);
    }
    return (t) => {
      camera.position.set(Math.sin(t * 0.4) * 1.2, 0.6, (portrait ? 17 : 11) - t * 0.35);
      camera.lookAt(0, portrait ? -0.8 : 0, 0);
      wins.forEach((g, i) => {
        const u = g.userData, k = (t - u.start) / 0.55;
        const p = easeOutBack(k);
        g.visible = k > 0;
        g.position.set(u.x, u.y - (1 - p) * 3, i * 0.18 + (1 - p) * 4);
        g.rotation.set((1 - p) * -0.9, 0, u.rz * p + Math.sin(t * 2 + i) * 0.02 * p);
        g.scale.setScalar(0.4 + 0.6 * p);
      });
    };
  },

  // A card with bits breaking off and falling with gravity and spin: small details that move.
  debris() {
    const card = box(portrait ? 3.4 : 6, portrait ? 2.2 : 3.4, 0.06, pal.ink);
    scene.add(card);
    const bits = [];
    for (let i = 0; i < 90; i++) {
      const s = 0.06 + rand() * 0.14;
      const b = box(s, s * 1.6, 0.02, rand() < 0.3 ? pal.accent : pal.ink);
      b.userData = { x0: (rand() - 0.5) * (portrait ? 3.2 : 5.6), y0: (rand() - 0.5) * (portrait ? 2 : 3.2), born: 0.4 + rand() * spec.duration * 0.6,
                     vx: (rand() - 0.5) * 1.4, vy: 1 + rand() * 2.2, vz: 1 + rand() * 2.5, spin: (rand() - 0.5) * 12 };
      scene.add(b); bits.push(b);
    }
    return (t) => {
      camera.position.set(Math.sin(t * 0.5) * 2, Math.cos(t * 0.35) * 0.8 + 0.4, portrait ? 12 : 8.5);
      camera.lookAt(0, portrait ? 0.6 : 0, 0);
      card.rotation.set(-0.15 + Math.sin(t * 0.8) * 0.05, Math.sin(t * 0.6) * 0.25, 0);
      bits.forEach((b) => {
        const u = b.userData, a = t - u.born;
        b.visible = a > 0;
        if (a <= 0) return;
        b.position.set(u.x0 + u.vx * a, u.y0 + u.vy * a - 4.9 * a * a, 0.1 + u.vz * a);
        b.rotation.set(u.spin * a * 0.7, u.spin * a, u.spin * a * 0.4);
      });
    };
  },

  // 3D bars grow to the given values while the camera orbits; the tallest is in the accent colour.
  bars() {
    look.lit = true;
    look.sky = [[0, "#0e1226"], [0.7, "#24305e"], [1, "#3c4f86"]];
    const vals = (spec.values && spec.values.length ? spec.values : [3, 5, 2, 8, 6]).slice(0, 10);
    const max = Math.max(...vals.map(Math.abs), 1e-6);
    const gap = portrait ? 1 : 1.25, off = ((vals.length - 1) * gap) / 2;
    const bars = vals.map((v, i) => {
      const m = box(0.8, 1, 0.8, v === Math.max(...vals) ? pal.accent : pal.ink);
      m.userData = { h: (Math.abs(v) / max) * 5, i };
      m.position.x = i * gap - off; scene.add(m); return m;
    });
    const floor = box(vals.length * gap + 1, 0.08, 2.4, "#2b2f3d"); floor.position.y = -0.05; scene.add(floor);
    return (t) => {
      const a = -0.5 + easeInOut(t / spec.duration) * 0.9;
      const d = portrait ? 16 : 12;
      camera.position.set(Math.sin(a) * d, 3.6, Math.cos(a) * d);
      camera.lookAt(0, portrait ? 2.8 : 2.2, 0);
      bars.forEach((m) => {
        const p = easeOutCubic((t - 0.3 - m.userData.i * 0.18) / 1.1);
        const h = Math.max(0.001, m.userData.h * p);
        m.scale.y = h; m.position.y = h / 2;
      });
    };
  },
  // A lit set: a stone colonnade on a tiled floor around a glowing core that lights everything
  // near it (a warm point light), shards orbiting the core, and the camera circling in.
  stage() {
    look.lit = true;
    look.sky = [[0, "#0b1024"], [0.55, "#1d2550"], [0.8, "#4a3a5e"], [1, "#e0875a"]];
    const warm = new THREE.Color(pal.accent);
    const coreY = portrait ? 2.6 : 2.2;
    const core = new THREE.Mesh(new THREE.IcosahedronGeometry(0.9, 1), mat(pal.accent, 0.85));
    core.position.set(0, coreY, 0); scene.add(core);
    pointLights.push({ pos: core.position, color: warm, intensity: 2.6, range: 4.5 });
    look.glow = { pos: core.position, radius: 0.42, color: pal.accent };
    for (let i = -6; i <= 6; i++) {                   // floor tiles, two tones
      for (let j = -3; j <= 3; j++) {
        const tile = box(1.96, 0.1, 1.96, (i + j) % 2 === 0 ? "#2b2f3d" : "#343a4c");
        tile.position.set(j * 2, -0.05, i * 2); scene.add(tile);
      }
    }
    for (const side of [-1, 1]) {                     // colonnade: pillars and a beam on each side
      for (let i = -2; i <= 2; i++) {
        const pillar = box(0.5, 4.2, 0.5, "#d9cdb8"); pillar.position.set(side * 3.4, 2.1, i * 2.2); scene.add(pillar);
        const cap = box(0.8, 0.22, 0.8, "#e8dcc6"); cap.position.set(side * 3.4, 4.3, i * 2.2); scene.add(cap);
      }
      const beam = box(0.9, 0.4, 11.2, "#cfc2aa"); beam.position.set(side * 3.4, 4.6, 0); scene.add(beam);
    }
    const shards = [];
    for (let i = 0; i < 26; i++) {
      const s = 0.08 + rand() * 0.16;
      const m = new THREE.Mesh(new THREE.TetrahedronGeometry(s), mat(rand() < 0.5 ? pal.accent : pal.ink, 0.35));
      m.userData = { r: 1.4 + rand() * 1.4, a: rand() * Math.PI * 2, y: (rand() - 0.5) * 1.8, w: 0.4 + rand() * 0.8 };
      scene.add(m); shards.push(m);
    }
    return (t) => {
      const u = easeInOut(t / spec.duration);
      const a = -0.3 + u * 0.55, d = (portrait ? 16 : 11) - u * 3;
      camera.position.set(Math.sin(a) * d, 2.6 + Math.sin(t * 0.4) * 0.25, Math.cos(a) * d);
      camera.lookAt(0, coreY - 0.3, 0);
      core.rotation.set(t * 0.5, t * 0.8, 0);
      core.position.y = coreY + Math.sin(t * 1.6) * 0.12;
      shards.forEach((m) => {
        const k = m.userData, ang = k.a + t * k.w;
        m.position.set(Math.cos(ang) * k.r, core.position.y + k.y + Math.sin(t * 2 + k.a) * 0.15, Math.sin(ang) * k.r);
        m.rotation.set(t * 2 * k.w, t * 3 * k.w, 0);
      });
    };
  },
};

if (!SCENES[spec.kind]) {
  console.error(`unknown three.js scene "${spec.kind}"; use one of ${Object.keys(SCENES).join(", ")}`);
  process.exit(2);
}
const update = SCENES[spec.kind]();

// ── flat-shaded SVG output ───────────────────────────────────────────────────
const projector = new Projector();
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const shade = (el) => {
  const color = el.material.color, normal = el.normalModel;
  if (!look.lit) {
    const k = 0.62 + 0.38 * Math.max(0, normal.dot(light));
    return `rgb(${Math.round(color.r * k * 255)},${Math.round(color.g * k * 255)},${Math.round(color.b * k * 255)})`;
  }
  const c = new THREE.Vector3().add(el.v1.positionWorld).add(el.v2.positionWorld).add(el.v3.positionWorld).multiplyScalar(1 / 3);
  const k = 0.22 + 0.62 * Math.max(0, normal.dot(light)) + 0.18 * Math.max(0, normal.dot(fill));
  let r = color.r * k, g = color.g * k, b = color.b * k;
  for (const L of pointLights) {
    const d = new THREE.Vector3().subVectors(L.pos, c), dist = d.length();
    const lam = Math.max(0, normal.dot(d.normalize()));
    const att = L.intensity / (1 + (dist / L.range) ** 2);
    r += color.r * L.color.r * att * lam; g += color.g * L.color.g * att * lam; b += color.b * L.color.b * att * lam;
  }
  const e = el.material.userData.emissive || 0;
  r = r * (1 - e) + (color.r + 0.25) * e; g = g * (1 - e) + (color.g + 0.25) * e; b = b * (1 - e) + (color.b + 0.25) * e;
  const to = (x) => Math.round(Math.min(1, Math.max(0, x)) * 255);
  return `rgb(${to(r)},${to(g)},${to(b)})`;
};
const project = (v3) => {
  const p = v3.clone().project(camera);
  return { x: (p.x + 1) / 2 * W, y: (1 - p.y) / 2 * H, front: p.z < 1 };
};
const px = (v) => `${((v.positionScreen.x + 1) / 2 * W).toFixed(1)},${((1 - v.positionScreen.y) / 2 * H).toFixed(1)}`;
const titleSize = Math.round(Math.min(W, H) * (portrait ? 0.085 : 0.07));

for (let f = 0; f < N; f++) {
  const t = f / FPS;
  update(t, f);
  scene.updateMatrixWorld(true);
  camera.updateMatrixWorld(true);
  const data = projector.projectScene(scene, camera, true, true);
  const parts = [`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`];
  const glowCol = look.glow?.color || pal.accent;
  parts.push(`<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">`
             + (look.sky || [[0, pal.bg], [1, pal.bg]]).map(([o, col]) => `<stop offset="${o}" stop-color="${col}"/>`).join("")
             + `</linearGradient><radialGradient id="glow"><stop offset="0" stop-color="${glowCol}" stop-opacity="0.55"/>`
             + `<stop offset="1" stop-color="${glowCol}" stop-opacity="0"/></radialGradient></defs>`);
  // A scene used as an overlay keeps a flat background so it can be keyed out over a picture.
  parts.push(look.sky && !spec.flat_bg ? `<rect width="100%" height="100%" fill="url(#sky)"/>`
                                       : `<rect width="100%" height="100%" fill="${pal.bg}"/>`);
  const halo = () => {
    if (!look.glow) return;
    const g = project(look.glow.pos);
    if (g.front) parts.push(`<circle cx="${g.x.toFixed(1)}" cy="${g.y.toFixed(1)}" r="${(look.glow.radius * W).toFixed(1)}" fill="url(#glow)"/>`);
  };
  halo();
  for (const el of data.elements) {
    if (!(el instanceof RenderableFace)) continue;
    const c = shade(el);
    parts.push(`<polygon points="${px(el.v1)} ${px(el.v2)} ${px(el.v3)}" fill="${c}" stroke="${c}" stroke-width="0.8"/>`);
  }
  if (look.glow) {                                 // a softer second halo over the geometry: light bloom
    const g = project(look.glow.pos);
    if (g.front) parts.push(`<circle cx="${g.x.toFixed(1)}" cy="${g.y.toFixed(1)}" r="${(look.glow.radius * W * 0.45).toFixed(1)}" fill="url(#glow)" opacity="0.7"/>`);
  }
  if (spec.title) {
    const a = easeOutCubic((t - 0.1) / 0.5);
    const y = (portrait ? H * 0.16 : H * 0.14) + (1 - a) * 30;
    parts.push(`<text x="${W / 2}" y="${y.toFixed(1)}" text-anchor="middle" font-family="Inter, sans-serif" font-weight="800" `
               + `font-size="${titleSize}" fill="${pal.ink}" opacity="${a.toFixed(3)}">${esc(spec.title)}</text>`);
    if (spec.subtitle) {
      parts.push(`<text x="${W / 2}" y="${(y + titleSize * 0.95).toFixed(1)}" text-anchor="middle" font-family="Inter, sans-serif" `
                 + `font-weight="600" font-size="${Math.round(titleSize * 0.48)}" fill="${pal.accent}" opacity="${a.toFixed(3)}">${esc(spec.subtitle)}</text>`);
    }
  }
  parts.push("</svg>");
  fs.writeFileSync(path.join(outDir, `f${String(f).padStart(5, "0")}.svg`), parts.join(""));
}
console.log(JSON.stringify({ frames: N, kinds: Object.keys(SCENES) }));
