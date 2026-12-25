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
const mat = (hex) => new THREE.MeshBasicMaterial({ color: new THREE.Color(hex) });
const box = (w, h, d, hex) => new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(hex));
const portrait = H > W;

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
    const vals = (spec.values && spec.values.length ? spec.values : [3, 5, 2, 8, 6]).slice(0, 10);
    const max = Math.max(...vals.map(Math.abs), 1e-6);
    const gap = portrait ? 1 : 1.25, off = ((vals.length - 1) * gap) / 2;
    const bars = vals.map((v, i) => {
      const m = box(0.8, 1, 0.8, v === Math.max(...vals) ? pal.accent : pal.ink);
      m.userData = { h: (Math.abs(v) / max) * 5, i };
      m.position.x = i * gap - off; scene.add(m); return m;
    });
    const floor = box(vals.length * gap + 1, 0.08, 2.4, pal.bg); floor.position.y = -0.05; scene.add(floor);
    return (t) => {
      const a = -0.5 + easeInOut(t / spec.duration) * 0.9;
      const d = portrait ? 23 : 12;
      camera.position.set(Math.sin(a) * d, 4.2, Math.cos(a) * d);
      camera.lookAt(0, portrait ? 3.4 : 2.2, 0);
      bars.forEach((m) => {
        const p = easeOutCubic((t - 0.3 - m.userData.i * 0.18) / 1.1);
        const h = Math.max(0.001, m.userData.h * p);
        m.scale.y = h; m.position.y = h / 2;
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
const shade = (color, normal) => {
  const k = 0.62 + 0.38 * Math.max(0, normal.dot(light));
  return `rgb(${Math.round(color.r * k * 255)},${Math.round(color.g * k * 255)},${Math.round(color.b * k * 255)})`;
};
const px = (v) => `${((v.positionScreen.x + 1) / 2 * W).toFixed(1)},${((1 - v.positionScreen.y) / 2 * H).toFixed(1)}`;
const titleSize = Math.round(Math.min(W, H) * (portrait ? 0.085 : 0.07));

for (let f = 0; f < N; f++) {
  const t = f / FPS;
  update(t, f);
  scene.updateMatrixWorld(true);
  camera.updateMatrixWorld(true);
  const data = projector.projectScene(scene, camera, true, true);
  const parts = [`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`,
                 `<rect width="100%" height="100%" fill="${pal.bg}"/>`];
  for (const el of data.elements) {
    if (!(el instanceof RenderableFace)) continue;
    const c = shade(el.material.color, el.normalModel);
    parts.push(`<polygon points="${px(el.v1)} ${px(el.v2)} ${px(el.v3)}" fill="${c}" stroke="${c}" stroke-width="0.8"/>`);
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
