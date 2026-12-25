// A shot's 3D set, or the mascot over its picture: what to pick, how it looks, how long it takes.
import { choices, field, h, icon, select } from "./ui.js";

/** A list with one heading for each group of feelings. */
function feelings(o, value, pick, first) {
  const groups = [...new Set(o.emotions.map((e) => e.group))];
  const option = (e) => h("option", { value: e.id, selected: e.id === value }, e.name);
  return h("select", { onchange: (e) => pick(e.target.value) }, first && h("option", { value: first.id, selected: !value }, first.name),
    groups.map((g) => h("optgroup", { label: g }, o.emotions.filter((e) => e.group === g).map(option))));
}

const NO_CHANGE = { id: "none", name: "Stays the same" };

function acting(scene, o, set) {
  return [
    field("Who", select(o.characters, scene.character || "none", (character) => set({ character }))),
    scene.character && h("div", { class: "pair" }, field("Feeling", feelings(o, scene.emotion, (emotion) => set({ emotion }))),
      field("Turns into", feelings(o, scene.emotion_to, (emotion_to) => set({ emotion_to }), NO_CHANGE), "Halfway through the shot.")),
  ];
}

function lighting(scene, o, set) {
  const without = o.sets.find((x) => x.id === scene.set)?.without || [];
  const looks = o.lights.filter((l) => !without.includes(l.id));
  const now = scene.light || o.sets.find((x) => x.id === scene.set)?.light;
  return h("div", { class: "pair" },
    field("Light", select(looks, now, (light) => set({ light })), looks.find((l) => l.id === now)?.about),
    field("Changes to", select([NO_CHANGE, ...looks], scene.light_to || "none", (light_to) => set({ light_to })), "At the same moment as the feeling."));
}

export function setFields(s, i, o, set, draw) {
  const { scene } = s.stage;
  return h("section", { class: "stage", "aria-label": "3D set" },
    choices("Where it happens", `set-${i}`, o.sets, scene.set, (name) => set({ set: name })),
    acting(scene, o, set), lighting(scene, o, set),
    choices("How close", `framing-${i}`, o.framings, scene.framing, (framing) => set({ framing })),
    looks(s, i, draw));
}

function looks(s, i, draw) {
  const at = s.stage;
  const clip = at.full || at.preview;
  return h("div", { class: "stage-looks" },
    clip ? h("video", { src: clip, muted: true, loop: true, autoplay: true, playsInline: true, controls: true, "aria-label": `Shot ${i + 1}, moving` })
      : at.look ? h("img", { src: at.look, alt: `Quick look at shot ${i + 1}` }) : h("p", { class: "stage-empty" }, "Nothing drawn yet for these choices."),
    h("div", { class: "stage-acts" },
      h("button", { type: "button", class: at.look ? "" : "main", onclick: (e) => draw("look", e.currentTarget) }, at.look ? "Look again" : "Quick look", h("span", { class: "price" }, "Seconds")),
      h("button", { type: "button", disabled: !at.preview_time, onclick: (e) => draw("preview", e.currentTarget) }, "Moving preview", h("span", { class: "price" }, at.preview_time ? cap(at.preview_time) : "Done")),
      h("button", { type: "button", disabled: at.finished, onclick: (e) => draw("full", e.currentTarget) }, at.done && !at.finished ? "Carry on with the real one" : "Render the real one", h("span", { class: "price" }, at.finished ? "Done" : cap(at.full_time))),
      h("p", { class: "hint" }, at.finished ? [icon("tick"), " This shot is ready for the video."]
        : at.done ? `${at.done} of ${at.frames} frames are done. It carries on from there.`
          : "The preview is small and jumpy on purpose. The real one is also made by itself when you make the video.")));
}

const cap = (text) => (text ? text[0].toUpperCase() + text.slice(1) : "");

export function guideFields(s, i, o, set) {
  const { scene, on, ready } = s.stage;
  const who = o.characters.find((c) => c.id === (scene.character || o.mascot))?.name.split(",")[0];
  const none = { id: "none", name: "Nobody" };
  return h("section", { class: "stage", "aria-label": "Mascot over the picture" },
    field(`${who} in front of the picture`, select([none, ...o.places], on ? scene.place : "none", (guide) => set({ guide })), ready ? "Stands on top of the picture, moving. Quick to make." : `Needs ${who}'s pictures or Blender, see Tools.`),
    on && acting(scene, { ...o, characters: o.characters.filter((c) => o.guides.includes(c.id) || c.id === scene.character) }, set), on && lighting({ ...scene, set: "" }, o, set));
}

export const qualityField = (o, value, pick) => field("Size of the 3D render", select(o.qualities, value, pick), o.qualities.find((q) => q.id === value)?.about);
