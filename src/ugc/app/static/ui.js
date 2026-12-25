// Small helpers every screen uses: elements, requests, icons, messages, dialogs.

const SVG = "http://www.w3.org/2000/svg";

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") for (const [p, val] of Object.entries(v)) el.style.setProperty(p, val);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && !["list", "form", "role"].includes(k) && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, children);
  return el;
}

function add(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === undefined || c === null || c === false) continue;
    el.append(c instanceof Node ? c : String(c));
  }
}

export function fill(el, ...children) {
  el.replaceChildren();
  add(el, children);
  return el;
}

const PATHS = {
  tick: "M5 12.5 10 17 19 7", cross: "M6 6l12 12M18 6 6 18", up: "M12 19V6M6 11l6-6 6 6", down: "M12 5v13M6 13l6 6 6-6",
  plus: "M12 5v14M5 12h14", bin: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13", stop: "M7 7h10v10H7z", play: "M8 5l11 7-11 7z",
  file: "M6 3h8l4 4v14H6zM14 3v4h4", copy: "M9 9h11v11H9zM5 15V4h11", folder: "M3 6h7l2 2h9v11H3z", redo: "M4 12a8 8 0 1 1 2.5 5.8M4 12V7M4 12h5",
  skip: "M6 12h12", warn: "M12 4 2.5 20h19zM12 10v4M12 17v.5",
};

export function icon(name) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", `icon icon-${name}`);
  const p = document.createElementNS(SVG, "path");
  p.setAttribute("d", PATHS[name]);
  svg.append(p);
  return svg;
}

export class Problem extends Error {
  constructor(data, status) {
    super(data.error || "The app didn't answer. Is it still open?");
    this.data = data;
    this.status = status;
  }
}

export async function api(path, { method = "GET", body, file } = {}) {
  let res;
  const text = body && JSON.stringify(body);
  try {
    res = await fetch(`/api/${path}`, {
      method,
      keepalive: Boolean(text) && text.length < 20000,     // a save outlives the tab (browsers allow 64 KB)
      headers: body ? { "Content-Type": "application/json" } : {},
      body: file || text,
    });
  } catch {
    throw new Problem({ error: "The app isn't answering. If you closed it, open it again." }, 0);
  }
  const data = await res.json().catch(() => ({ error: "This page is from an earlier start. Open the app again." }));
  if (!res.ok) throw new Problem(data, res.status);
  return data;
}

let toastTimer;
export function toast(text, bad = false) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.classList.toggle("bad", bad);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, bad ? 9000 : 3500);
}

export function announce(text) {
  document.getElementById("live").textContent = text;
}

/** Run something from a click; show what went wrong in plain words if it fails. */
export async function attempt(work, button) {
  if (button) button.disabled = true;
  try {
    return await work();
  } catch (err) {
    toast(err.message, true);
    if (!(err instanceof Problem)) console.error(err);
    return undefined;
  } finally {
    if (button) button.disabled = false;
  }
}

export function dialog(title, content, actions) {
  return new Promise((resolve) => {
    const box = h("dialog", { class: "dialog", "aria-labelledby": "dialog-title" });
    const done = (value) => { box.close(); box.remove(); resolve(value); };
    box.append(
      h("h2", { id: "dialog-title" }, title),
      h("div", { class: "dialog-body" }, content),
      h("div", { class: "dialog-actions" }, actions.map((a) =>
        h("button", { type: "button", class: a.class || "", autofocus: a.focus, onclick: () => done(a.value ? a.value() : a.result) }, a.text))),
    );
    box.addEventListener("cancel", (e) => { e.preventDefault(); done(undefined); });
    document.body.append(box);
    box.showModal();
  });
}

export async function copy(text, what) {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${what} copied`);
  } catch {
    toast("Couldn't copy. Select the text and press Ctrl+C.", true);
  }
}

export const clock = (sec) => `${Math.floor(sec / 60)}:${String(Math.round(sec) % 60).padStart(2, "0")}`;

export function ago(iso) {
  const min = (Date.now() - new Date(iso)) / 60000;
  if (min < 1) return "just now";
  if (min < 60) return `${Math.round(min)} min ago`;
  if (min < 60 * 24) return `${Math.round(min / 60)} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export const rupees = (usd, rate) => {
  const v = usd * rate;
  return v > 0 && v < 1 ? "under ₹1" : `₹${Math.round(v)}`;
};

export const field = (label, control, hint) => {
  control.id ||= `f${Math.random().toString(36).slice(2, 9)}`;
  const note = hint ? h("span", { class: "hint", id: `${control.id}-h` }, hint) : null;
  if (note) control.setAttribute("aria-describedby", note.id);
  return h("div", { class: "field" }, h("label", { for: control.id }, label), control, note);
};

export const select = (options, value, onchange) => {
  const el = h("select", { onchange: () => onchange(el.value) }, options.map((o) => h("option", { value: o.id }, o.name)));
  el.value = value;
  return el;
};

/** What a choice takes from you. Free tools say nothing, except where all three are side by side. */
export const COST = { paid: "Paid", plan: "Your plan", said: "Free" };

/** A row of choices where the words matter more than a drop-down would show. */
export function choices(legend, name, options, value, onpick) {
  return h("fieldset", { class: "choices" }, h("legend", {}, legend),
    h("div", { class: "choice-row" }, options.map((o) =>
      h("label", { class: `choice ${o.cost || ""}${o.off ? " off" : ""}` },
        h("input", { type: "radio", name, value: o.id, checked: o.id === value, disabled: Boolean(o.off), onchange: () => onpick(o.id) }),
        h("span", { class: "choice-name" }, o.name, COST[o.cost] && h("span", { class: "price" }, COST[o.cost])),
        (o.off || o.about) && h("span", { class: "choice-about" }, o.off || o.about)))));
}

export function toggle(label, hint, on, onchange) {
  const box = h("input", { type: "checkbox", role: "switch", checked: on, onchange: () => onchange(box.checked) });
  return h("label", { class: "toggle" }, box, h("span", { class: "toggle-text" }, label, hint && h("small", {}, hint)));
}
