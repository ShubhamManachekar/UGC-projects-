// The phone frame: roughly what one shot will look like, drawn in the page before anything is made.
import { h } from "./ui.js";

const SVG = "http://www.w3.org/2000/svg";

function person() {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("preserveAspectRatio", "xMidYMax slice");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "person");
  svg.innerHTML = '<circle cx="50" cy="42" r="15"/><path d="M18 100c1-24 14-35 32-35s31 11 32 35z"/>';
  return svg;
}

export function frame(shot, style, picture) {
  const split = style === "split_listicle";
  const drawn = style === "pictures";
  const words = (shot.vo || "").split(/\s+/).filter(Boolean).slice(0, 3);
  const move = shot.camera?.move || "";
  const media = picture && (picture.clip
    ? h("video", { src: picture.url, muted: true, autoplay: true, loop: true, playsInline: true })
    : h("img", { src: picture.url, alt: "" }));
  const slot = media || (shot.tool !== "face" && h("p", { class: "slot" }, shot.broll || shot.visual_proof || "Picture goes here"));
  if (drawn) {
    const card = h("div", { class: "card" }, h("strong", { lang: lang(shot.on_screen || shot.vo) }, shot.on_screen || shot.vo), shot.tool !== "card" && h("span", {}, shot.tool_name));
    return h("figure", { class: "frame drawn", "data-move": move }, h("div", { class: "cam" }, media || card),
      media && shot.on_screen && h("strong", { class: "over", lang: lang(shot.on_screen) }, shot.on_screen),
      words.length > 0 && h("p", { class: "caption", lang: lang(shot.vo) }, h("mark", {}, words[0]), " ", words.slice(1).join(" ")));
  }
  return h("figure", { class: `frame ${split ? "split" : "full"}`, "data-move": move },
    split && h("div", { class: "panel" },
      shot.counter && h("span", { class: "counter" }, shot.counter),
      slot && h("div", { class: "broll" }, h("div", { class: "cam" }, slot)),
      h("div", { class: "titles" },
        shot.on_screen && h("strong", { lang: lang(shot.on_screen) }, shot.on_screen),
        shot.label && h("em", { lang: lang(shot.label) }, shot.label))),
    h("div", { class: "speaker" }, h("div", { class: "cam" }, person())),
    !split && shot.on_screen && h("div", { class: "boxed", lang: lang(shot.on_screen) }, shot.on_screen),
    words.length > 0 && h("p", { class: "caption", lang: lang(shot.vo) }, h("mark", {}, words[0]), " ", words.slice(1).join(" ")));
}

/** A tiny scene that acts out one camera move. */
export function moveDemo(move) {
  return h("span", { class: "move-demo", "data-move": move, "aria-hidden": "true" },
    h("span", { class: "cam" }, h("i", { class: "far" }), h("i", { class: "near" })));
}

export const lang = (text) => (/[\u0900-\u097f]/.test(text || "") ? "hi" : undefined);
