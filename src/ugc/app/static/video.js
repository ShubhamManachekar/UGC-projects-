// One video, from idea to finished file: six steps over the same strip of shots.
import { api, attempt, choices, clock, copy, dialog, field, fill, h, icon, rupees, select, toast, toggle } from "./ui.js";
import { accountRow, accounts } from "./accounts.js";
import { isReady, poll, state } from "./app.js";
import { frame, lang, moveDemo } from "./frame.js";
import { STEPS } from "./home.js";
import { logBox } from "./tools.js";
import { guideFields, qualityField, setFields } from "./stage.js";

let cur = null;                         // the open video: {view, step, shot, script, order, take, refs...}
const typed = new Map();                 // words not yet turned into shots, kept while you look at other screens
const picks = { provider: "", clips: false };      // no provider picked: your own account when one is connected

export async function videoScreen(main, id, step) {
  await flush();
  const view = await api(`videos/${id}`);
  const same = cur?.view.id === id;
  cur = { main, view, step: STEPS.some(([s]) => s === step) ? step : view.next, shot: same ? Math.min(cur.shot, Math.max(0, view.shots.length - 1)) : 0,
    take: same && view.takes.some((t) => t.n === cur.take) ? cur.take : view.takes[0]?.n, setup: false };
  copyScript();
  render();
}

const vid = () => cur.view.id;
const job = () => cur.view.jobs.find((j) => j.state === "running" || j.state === "waiting");
const drawn = () => cur.view.style === "pictures";
const max = () => state.boot.channels.find((c) => c.id === cur.view.channel)?.max_seconds || 60;
const go = (step) => { location.hash = `#/v/${vid()}/${step}`; };

function copyScript() {
  cur.script = cur.view.script && structuredClone(cur.view.script);
  cur.order = cur.script?.beats.map((_b, i) => i);
}

/** Called on every poll. Says whether this screen dealt with it. */
export function onJobs(jobs, ended) {
  if (!cur || !location.hash.startsWith(`#/v/${vid()}`)) return false;
  const mine = jobs.filter((j) => j.video === vid());
  const was = job()?.id;
  cur.view.jobs = mine;
  if (ended.some((j) => j.video === vid())) {
    const at = cur;
    api(`videos/${vid()}`).then((view) => {
      if (at !== cur) return;                          // another screen was opened meanwhile
      const newest = view.takes[0]?.n;
      if (newest !== cur.view.takes[0]?.n) { cur.take = newest; cur.setup = false; }
      cur.view = view;
      copyScript();
      render();
      scrollTo(0, 0);                                  // what came out, or what went wrong, is at the top
      cur.main.querySelector(".trouble")?.focus({ preventScroll: true });
    }).catch(() => {});
  } else if (job()?.id !== was) render();
  else drawDock();
  return true;
}

/** Returns nothing when it failed, or when another screen was opened before the answer came. */
async function change(path, options, at = cur) {
  const view = await attempt(() => api(`videos/${at.view.id}${path}`, options));
  if (view) at.view = view;
  return at === cur ? view : undefined;
}

// ── the page ──────────────────────────────────────────────────────────────────

function render() {
  const v = cur.view;
  const title = h("input", { class: "title-input", value: v.title, "aria-label": "Video name", lang: lang(v.title), maxlength: 120,
    onchange: () => change("", { method: "PATCH", body: { title: title.value } }) });
  cur.strip = h("div", { class: "strip-wrap" });
  cur.side = h("aside", { class: "side", "aria-label": "How it looks" });
  cur.dock = h("div", { class: "dock" });
  cur.facts = h("p", { class: "facts" });
  const work = h("div", { class: "work", inert: Boolean(job()) }, { idea, script, shots, pictures, preview, finish }[cur.step]());
  fill(cur.main, h("div", { class: "page video-page" },
    h("div", { class: "video-head" }, h("h1", { class: "sr" }, v.title), title, cur.facts),
    h("nav", { class: "steps", "aria-label": "Steps" }, h("ol", {}, STEPS.map(([id, name]) =>
      h("li", { class: v.steps[id] }, h("a", { href: `#/v/${v.id}/${id}`, "aria-current": id === cur.step ? "step" : undefined },
        h("span", { class: "step-mark" }, v.steps[id] === "done" ? icon("tick") : ""), name,
        v.steps[id] === "done" && h("span", { class: "sr" }, " done")))))),
    cur.strip, trouble(),
    h("div", { class: "columns" }, work, cur.side)), cur.dock);
  around();
  drawDock();
}

/** Redraw what surrounds the fields you're typing in, and leave the fields alone. */
function around() {
  const v = cur.view;
  fill(cur.facts, v.shots.length ? [h("span", { class: v.report.seconds > max() ? "over" : "" }, `${clock(v.report.seconds)} of ${clock(max())}`), `${v.shots.length} shots`].flatMap((x, i) => (i ? [", ", x] : [x])) : "No script yet",
    ", ", v.spent_usd > 0 ? `${rupees(v.spent_usd, state.boot.inr_per_usd)} spent` : "nothing spent");
  drawStrip();
  drawSide();
}

function drawStrip() {
  const v = cur.view;
  if (!v.shots.length) return fill(cur.strip);
  const fixes = new Set(v.report.notes.filter((n) => n.level === "fix" && n.shot !== null).map((n) => n.shot));
  fill(cur.strip, h("ol", { class: "strip", "aria-label": "Shots in order, as wide as they are long" }, v.shots.map((s, i) => {
    const pic = v.pictures[i] || (s.stage?.look && { url: s.stage.look });
    return h("li", { style: { "--w": Math.max(1.2, s.seconds) } },
      h("button", { type: "button", class: `cell${fixes.has(i) ? " fix" : ""}${s.cost === "free" ? "" : ` ${s.cost}`}`, "aria-pressed": String(i === cur.shot), onclick: () => pick(i),
        "aria-label": `Shot ${i + 1}, ${s.kind_name}, ${s.seconds.toFixed(1)} seconds${fixes.has(i) ? ", needs a fix" : ""}` },
        pic && !pic.clip && h("img", { src: pic.url, alt: "" }),
        h("span", { class: "cell-n" }, i + 1), !pic && h("span", { class: "cell-words", lang: lang(s.on_screen || s.vo) }, s.on_screen || s.vo), h("span", { class: "cell-kind" }, s.kind_name), h("span", { class: "cell-s" }, `${s.seconds.toFixed(1)}s`)));
  })));
  return cur.strip;
}

function pick(i, { scroll = true } = {}) {
  cur.shot = i;
  drawStrip();
  const span = cur.player && currentTake()?.spans.find((s) => s.index === i);
  if (span) cur.player.currentTime = span.start + 0.05;
  else drawSide();
  if (!scroll) return;
  const row = document.getElementById(`shot-${i}`);
  if (row) {
    if (row.tagName === "DETAILS") row.open = true;
    row.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
}

function drawSide() {
  const v = cur.view;
  cur.player = null;
  const take = cur.step === "preview" || cur.step === "finish" ? currentTake() : null;
  cur.side.classList.toggle("rough", !take);
  if (take) return player(take);
  const s = v.shots[cur.shot];
  if (!s) return fill(cur.side);
  const cam = s.camera?.name;
  return fill(cur.side, frame(s, v.style, v.pictures[cur.shot] || stagePicture(s)),
    h("p", { class: "side-note" }, `Shot ${cur.shot + 1}, a rough idea`, cam && `, ${cam.toLowerCase()}`));
}

/** The newest thing drawn in 3D for exactly these choices. */
function stagePicture(s) {
  const at = s.stage?.kind === "set" && s.stage;
  if (!at) return null;
  const clip = at.full || at.preview;
  return clip ? { url: clip, clip: true } : at.look ? { url: at.look } : null;
}

function trouble() {
  const last = cur.view.jobs[0];
  if (!last || last.state !== "failed" || cur.hushed === last.id) return null;
  const e = last.error || {};
  return h("section", { class: "trouble", role: "alert", tabindex: "-1" }, icon("warn"),
    h("div", {}, h("h2", {}, `${last.name} didn't work`), h("p", {}, e.what, " ", e.todo),
      h("div", { class: "row" }, h("button", { type: "button", onclick: () => run(last.step, last.options) }, "Try again"),
        e.screen === "services" && h("a", { class: "button", href: "#/tools" }, "Open Tools"),
        h("button", { type: "button", class: "quiet", onclick: () => { cur.hushed = last.id; render(); } }, "Hide this")),
      logBox(last)));
}

// ── running steps ─────────────────────────────────────────────────────────────

async function run(step, options = {}, button) {
  if (!(await flush())) return;
  const quote = await attempt(() => api(`videos/${vid()}/quote`, { method: "POST", body: { step, options } }), button);
  if (!quote) return;
  if (quote.blocked) {
    toast(quote.blocked.text, true);
    if (quote.blocked.screen === "services") location.hash = "#/tools";
    else if (quote.blocked.screen) go(quote.blocked.screen);
    return;
  }
  if (quote.paid) {
    const yes = await dialog(`This costs ${quote.text}`, [
      h("ul", {}, quote.lines.map((l) => h("li", {}, l))),
      h("p", { class: "hint" }, `${quote.who} bills your own account in dollars. This is an estimate; the real amount shows here when it's done.`)],
    [{ text: quote.known ? `Yes, spend ${quote.text}` : "Yes, go ahead", class: "money", result: true }, { text: "Not now", class: "quiet", focus: true }]);
    if (!yes) return void button?.focus();
  }
  const started = await attempt(() => api(`videos/${vid()}/run`, { method: "POST", body: { step, options, accept_usd: quote.paid ? quote.high_usd : null } }), button);
  if (!started) return;
  cur.view.jobs.unshift(started);
  render();
  poll();
}

function drawDock() {
  const j = job();
  if (!j) return fill(cur.dock, h("div", { class: "dock-in" }, action()));
  const secs = j.started_at ? (Date.now() - new Date(j.started_at)) / 1000 : 0;
  if (cur.dock.dataset.job === j.id && cur.dock.querySelector(".dock-now")) {
    cur.dock.querySelector(".dock-now").textContent = j.doing;
    cur.dock.querySelector(".dock-time").textContent = `${clock(secs)}${j.spent_usd > 0 ? `, ${rupees(j.spent_usd, state.boot.inr_per_usd)} so far` : ""}`;
    return cur.dock;
  }
  cur.dock.dataset.job = j.id;
  return fill(cur.dock, h("div", { class: "dock-in busy" }, h("span", { class: "reel", "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("div", { class: "dock-text" }, h("strong", {}, j.name), h("span", { class: "dock-now" }, j.doing)),
    h("span", { class: "dock-time" }, clock(secs)),
    h("button", { type: "button", onclick: async (e) => { await attempt(() => api(`jobs/${j.id}/stop`, { method: "POST", body: {} }), e.currentTarget); poll(); } }, icon("stop"), "Stop")));
}

const bar = (text, ...buttons) => [h("p", { class: "dock-text" }, text), h("div", { class: "row" }, buttons)];
const next = (text, step) => h("a", { class: "button main", href: `#/v/${vid()}/${step}` }, text);

/** The one thing to do next, always in the same place. */
function action() {
  delete cur.dock.dataset.job;
  const v = cur.view;
  const ready = v.report?.ready;
  if (cur.step === "idea") return bar("Saved as you type.", next("Next: script", "script"));
  if (cur.step === "script") {
    if (!v.script) return bar("Pick how the script gets written.");
    const fixes = v.report.notes.filter((n) => n.level === "fix").length;
    return bar(fixes ? `${fixes} thing${fixes > 1 ? "s" : ""} to fix first.` : "Saved as you type. The checks are free.", next("Next: look over the shots", "shots"));
  }
  if (!v.script) return bar("This step needs a script.", next("Go to the script", "script"));
  if (cur.step === "shots") {
    const fix = v.report.notes.find((n) => n.level === "fix");
    return bar(ready ? "Happy with every shot?" : `Fix first${fix.shot === null ? "" : `, shot ${fix.shot + 1}`}: ${fix.text}`, h("button", { type: "button", class: "main", disabled: !ready, onclick: async (e) => {
      const button = e.currentTarget;
      button.disabled = true;
      if (await change("", { method: "PATCH", body: { shots_ok: true } })) go("pictures");
    } }, "Shots look right"));
  }
  if (cur.step === "pictures") {
    const left = waiting();
    const make = left.filter((s) => !s.needs_file);
    const mine = left.length - make.length;
    if (!left.length) return bar(v.style === "talking_head" ? "This look has no pictures." : "Every shot has what it needs.", next("Next: make the video", "preview"));
    if (!make.length) return bar(`${mine} shot${mine > 1 ? "s" : ""} still need${mine > 1 ? "" : "s"} your own file.`);
    const options = drawn() ? {} : maker();
    const button = h("button", { type: "button", class: "main", onclick: (e) => run("pictures", options, e.currentTarget) }, `Make ${make.length} picture${make.length > 1 ? "s" : ""}`);
    api(`videos/${v.id}/quote`, { method: "POST", body: { step: "pictures", options } }).then((q) => {
      if (q.paid) button.className = "money";
      button.append(h("span", { class: "price" }, q.text));
    }).catch(() => {});
    return bar(mine ? `${mine} more need${mine > 1 ? "" : "s"} your own file.` : "You can change any of them after.", button);
  }
  if (cur.step === "preview") {
    const take = currentTake();
    const own = v.uploads.footage || drawn();
    const make = h("button", { type: "button", class: take && !take.old && !cur.setup ? "" : "main", onclick: (e) => run("render", drawn() ? {} : { stand_in: !own }, e.currentTarget) },
      `${take ? "Make it again" : own ? "Make the video" : "Make a draft"}`, h("span", { class: "price" }, "Free"));
    if (take && !take.old && !take.stand_in) return bar(take.silent ? "It has no sound yet. Add music here, or your voice later." : "Watch it once with sound and once without.", make, next("Next: finish", "finish"));
    if (take && !take.old) return bar("This is a draft with a stand-in for you. Add your clip to make the real one.", make);
    return bar(take ? "The script changed after this was made." : v3d().length ? v.stage_note : own ? "Made on this PC. Nothing is uploaded." : "No clip yet, so a plain figure stands in for you.", make);
  }
  const take = currentTake();
  if (!take) return bar("There's no finished video yet.", next("Go to preview", "preview"));
  return bar("Posting it is up to you. This app never uploads anything.", h("button", { type: "button", class: "main", onclick: (e) => openFolder(take, e.currentTarget) }, icon("folder"), "Open the folder"));
}

async function openFolder(take, button) {
  if (await attempt(() => api("open", { method: "POST", body: { what: "folder", video: vid(), take: take.n } }), button)) toast("Opened on your PC");
}

// ── 1. idea ───────────────────────────────────────────────────────────────────

function idea() {
  const v = cur.view;
  const save = (body) => change("", { method: "PATCH", body }).then((ok) => ok && around());
  const brief = h("textarea", { rows: 4, lang: lang(v.brief), onchange: () => save({ brief: brief.value }) }, v.brief);
  return [
    field("What it's about", brief, "Say who it's for and what they should walk away with. Numbers you want on screen go here too."),
    choices("How it looks", "style", state.boot.styles, v.style, (style) => save({ style })),
    field("Where it's going", select(state.boot.channels.map((c) => ({ id: c.id, name: `${c.name}, up to ${c.max_seconds}s` })), v.channel, (c) => save({ channel: c }))),
    h("section", { class: "block" }, h("h2", {}, "A reel to learn from"),
      h("p", {}, v.reference_notes ? "The script writer will match this pace. It copies the rhythm, never the words." : "Optional. Add a reel you like and this app measures its pace: how long the shots are, how fast it cuts. Free, on this PC."),
      v.reference_notes && h("p", { class: "measured" }, v.reference_notes),
      uploader("reference", v.uploads.reference ? "Change the reel" : "Add a reel", ".mp4,.mov,.webm,.mkv,.m4v", {}, () => run("reference"))),
  ];
}

function uploader(kind, label, accept, query = {}, then) {
  const input = h("input", { type: "file", accept, hidden: true, onchange: async () => {
    const file = input.files[0];
    if (!file) return;
    const more = typeof query === "function" ? await query(file) : query;
    input.value = "";
    if (!more) return;
    button.disabled = true;
    button.replaceChildren(`Adding ${file.name}…`);
    const q = new URLSearchParams({ name: file.name, ...more });
    const view = await change(`/files/${kind}?${q}`, { method: "PUT", file });
    if (view) { copyScript(); toast("Added"); }
    render();
    if (view && then) then();
  } });
  const button = h("button", { type: "button", onclick: () => input.click() }, kind !== "picture" && icon("plus"), label);
  return h("span", { class: "uploader" }, button, input);
}

// ── 2. script ─────────────────────────────────────────────────────────────────

function script() {
  return cur.script ? scriptEditor() : scriptStart();
}

function scriptStart() {
  const claude = isReady("claude");
  const off = !claude && "Claude isn't signed in yet.";
  const id = vid();
  const own = h("textarea", { rows: 9, oninput: () => { typed.set(id, own.value); }, placeholder: "[3 FREE tools] Three free tools that replace your paid video apps.\n\nNumber one. OpenFilm. It edits the whole video for you.\n\nComment TOOLS and I'll send you the links." }, typed.get(id) || "");
  const paid = (step, name, about) => {
    const price = h("span", { class: "price" });
    api(`videos/${vid()}/quote`, { method: "POST", body: { step, options: {} } }).then((q) => { price.textContent = q.text; }).catch(() => {});
    return h("div", { class: "way" }, h("div", {}, h("h3", {}, name), h("p", {}, about)),
      h("button", { type: "button", class: "money", disabled: Boolean(off), onclick: (e) => run(step, {}, e.currentTarget) }, "Write it", price));
  };
  const crew = state.services.filter((s) => ["crew:sonnet", "crew:chatgpt", "crew:gemini"].includes(s.id));
  const signedIn = crew.some((s) => s.state === "ready");
  return [
    crew.length > 0 && h("section", { class: "block" }, h("h2", {}, "Have your crew write it"),
      h("div", { class: "way" }, h("p", {}, signedIn ? "Runs on your own accounts. No bill, but it counts toward your plan's limits." : ["Claude, Gemini and ChatGPT can write on the plans you already have, with no bill. ", h("a", { href: "#/tools" }, "Connect one in Tools")]),
        h("button", { type: "button", class: signedIn ? "main" : "", disabled: !signedIn, onclick: (e) => run("write_signin", {}, e.currentTarget) }, "Write it", h("span", { class: "price" }, "On your plan")))),
    h("section", { class: "block" }, h("h2", {}, "Write it yourself"),
      field("Your words, one paragraph for each shot", own, "Put on-screen words in [square brackets] at the start. A script that Claude gave you in a chat can be pasted here as it is."),
      h("div", { class: "row" },
        h("button", { type: "button", class: "main", onclick: async (e) => { const button = e.currentTarget; button.disabled = true; if (await change("/paste", { method: "POST", body: { text: own.value } })) { typed.delete(id); copyScript(); render(); } button.disabled = false; } }, "Turn into shots", h("span", { class: "price" }, "Free")),
        h("button", { type: "button", class: "quiet", onclick: async (e) => { e.currentTarget.disabled = true; if (await change("/blank", { method: "POST", body: {} })) { copyScript(); render(); } } }, "Start with empty shots"))),
    h("section", { class: "block" }, h("h2", {}, "Have Claude write it with a key"),
      off && h("p", { class: "aside" }, off, " ", h("a", { href: "#/tools" }, "See how in Tools")),
      paid("write_crew", "The whole crew", "A director plans it, a writer drafts it, fresh readers pick holes in it, and it's rewritten until the director is happy."),
      paid("write_quick", "One writer, quickly", "A single draft with one round of fixes. Good for trying an idea.")),
  ];
}

let saving;                              // the timer for the next save
let unsaved = false;
let sending = Promise.resolve(true);     // saves go one after another, never side by side

function saveSoon() {
  clearTimeout(saving);
  unsaved = true;
  saving = setTimeout(saveScript, 500);
}

function saveScript() {
  clearTimeout(saving);
  unsaved = false;
  const at = cur;                        // you may open another screen before this is through
  sending = sending.then(() => send(at));
  return sending;
}

/** Everything typed so far is saved once this settles. Called before another screen opens or a step runs. */
export const flush = () => (unsaved ? saveScript() : sending);

async function send(at) {
  if (!at?.script) return true;
  const sent = at.order;
  at.order = at.script.beats.map((_b, i) => i);          // moves made from here on count from what is being saved
  const view = await attempt(() => api(`videos/${at.view.id}/script`, { method: "PUT", body: { script: at.script, order: sent } }));
  if (!view) {
    at.order = at.order.map((from) => (from === null ? null : sent[from]));
    unsaved = true;
    return false;
  }
  at.view = view;
  if (at !== cur) return true;
  around();
  drawNotes();
  if (!job()) drawDock();
  return true;
}

function drawNotes() {
  const notes = cur.view.report?.notes || [];
  for (const el of document.querySelectorAll("[data-notes]")) {
    const shot = el.dataset.notes === "all" ? null : Number(el.dataset.notes);
    fill(el, notes.filter((n) => n.shot === shot && n.level !== "tip").map((n) => h("li", { class: n.level }, n.level === "fix" ? icon("warn") : null, n.text)));
  }
  const score = document.getElementById("score");
  if (score) score.textContent = cur.view.report.score;
}

const grow = (el) => { el.style.height = "auto"; el.style.height = `${el.scrollHeight + 2}px`; };

/** A text field tied to one part of one shot. */
function tied(beat, key, props = {}) {
  const area = props.rows !== undefined;
  const el = h(area ? "textarea" : "input", { ...props, value: area ? undefined : beat[key] || "", lang: lang(beat[key]), onfocus: () => { const i = cur.script.beats.indexOf(beat); if (i !== cur.shot) pick(i, { scroll: false }); },
    oninput: () => { beat[key] = el.value; el.lang = lang(el.value) || ""; if (area) grow(el); saveSoon(); } }, area ? beat[key] || "" : null);
  if (area) requestAnimationFrame(() => grow(el));
  return el;
}

function scriptEditor() {
  const { beats } = cur.script;
  const redo = async () => { if (await saveScript()) render(); };
  const swap = (i, j) => { for (const list of [beats, cur.order]) [list[i], list[j]] = [list[j], list[i]]; cur.shot = j; redo(); };
  const insert = (i) => { beats.splice(i, 0, { kind: "setup", vo: "", on_screen: "", label: "", shot: "", broll: "" }); cur.order.splice(i, 0, null); cur.shot = i; redo(); };
  requestAnimationFrame(drawNotes);
  return [
    h("div", { class: "script-head" },
      h("p", { class: "score" }, h("strong", { id: "score" }, cur.view.report.score), " out of 100 on the free script check"),
      h("ul", { class: "notes", "data-notes": "all" })),
    h("ol", { class: "beats" }, beats.map((b, i) => h("li", { id: `shot-${i}`, class: "beat" },
      h("div", { class: "beat-side" }, h("span", { class: "beat-n" }, i + 1),
        h("label", { class: "sr", for: `kind-${i}` }, `What shot ${i + 1} does`),
        Object.assign(select(state.boot.kinds, b.kind, (k) => { b.kind = k; redo(); }), { id: `kind-${i}` })),
      h("div", { class: "beat-main" },
        field("Say", tied(b, "vo", { rows: 2 })),
        h("div", { class: "pair" }, field("On screen", tied(b, "on_screen", { maxlength: 80 })), field("Small line under it", tied(b, "label", { maxlength: 80 }))),
        h("ul", { class: "notes", "data-notes": i })),
      h("div", { class: "beat-tools" },
        h("button", { type: "button", class: "icon-button", disabled: i === 0, title: "Move up", "aria-label": `Move shot ${i + 1} up`, onclick: () => swap(i, i - 1) }, icon("up")),
        h("button", { type: "button", class: "icon-button", disabled: i === beats.length - 1, title: "Move down", "aria-label": `Move shot ${i + 1} down`, onclick: () => swap(i, i + 1) }, icon("down")),
        h("button", { type: "button", class: "icon-button", title: "Add a shot after this", "aria-label": `Add a shot after shot ${i + 1}`, onclick: () => insert(i + 1) }, icon("plus")),
        h("button", { type: "button", class: "icon-button", disabled: beats.length < 2, title: "Delete", "aria-label": `Delete shot ${i + 1}`, onclick: () => { beats.splice(i, 1); cur.order.splice(i, 1); cur.shot = Math.max(0, i - 1); redo(); } }, icon("bin")))))),
    h("details", { class: "block" }, h("summary", {}, "Caption and hashtags for the post"),
      field("Caption", tied(cur.script, "caption", { rows: 3 })),
      field("Hashtags", Object.assign(h("input", { value: (cur.script.hashtags || []).join(" ") }), { oninput: (e) => { cur.script.hashtags = e.target.value.split(/[\s,]+/).filter(Boolean).map((t) => (t.startsWith("#") ? t : `#${t}`)); saveSoon(); } }), "Separate them with spaces."),
      field("Word to comment", tied(cur.script, "comment_keyword"), "If your ask is \"Comment TOOLS\", put TOOLS here.")),
    h("p", {}, h("button", { type: "button", class: "quiet", onclick: startOver }, "Start the script over")),
  ];
}

async function startOver() {
  const yes = await dialog("Start the script over?", h("p", {}, "You'll go back to writing or pasting a new one. This script is replaced once the new one is ready."), [{ text: "Start over", class: "main", result: true }, { text: "Keep this script", class: "quiet", focus: true }]);
  if (!yes) return;
  cur.script = null;
  render();
}

// ── 3. shots ──────────────────────────────────────────────────────────────────

function shots() {
  if (!cur.script) return h("p", {}, "Write the script first, then plan the shots here.");
  const o = cur.view.options;
  const lead = state.services.find((s) => s.id === "crew:opus");
  return [
    h("p", { class: "lead" }, drawn() ? "The director picked what people see and how the camera moves, from what's ready on this PC. Change anything you like." : "For each shot, choose what people see and how the camera moves.", !o.camera_renders && " Camera moves are notes for filming here. The editor adds its own closer and wider views between shots."),
    drawn() && lead?.state === "ready" && h("div", { class: "way" }, h("p", {}, "Want a second opinion? Opus can go over every shot and plan it again. It replaces your own changes."),
      h("button", { type: "button", onclick: (e) => run("direct", {}, e.currentTarget) }, "Ask the lead director", h("span", { class: "price" }, "On your plan"))),
    drawn() && v3d().length > 0 && h("section", { class: "block stage-size" }, qualityField(o.stage, cur.view.settings.stage_quality, (stage_quality) => change("", { method: "PATCH", body: { settings: { stage_quality } } }).then((ok) => ok && render())),
      h("p", { class: "hint" }, cur.view.stage_note)),
    h("div", { class: "plan" }, cur.script.beats.map((b, i) => planRow(b, i))),
  ];
}

const v3d = () => cur.view.shots.filter((s) => s.stage?.kind === "set");
const EMPTY_TOP = "The top half is empty in this shot. A word card would fill it, free.";

function planRow(b, i) {
  const v = cur.view;
  const s = v.shots[i];
  const o = v.options;
  const set = async (body) => {
    const at = cur;
    const done = saveScript().then((ok) => ok && change(`/shots/${i}`, { method: "PATCH", body }, at));
    sending = done.then(Boolean);
    if (!(await done)) return;
    copyScript();
    around();
    drawDock();
    const row = planRow(cur.script.beats[i], i);
    document.getElementById(`shot-${i}`).replaceWith(row);
    row.open = true;
  };
  const chosen = drawn() ? s.chosen.tool || "" : b.visual || "";
  const only = v.style === "talking_head";
  const inPicture = b.visual ? "visual_proof" : "broll";
  const animated = b.motion && (b.visual === "motion" || ["three", "manim"].includes(s.tool));
  return h("details", { class: "plan-row", id: `shot-${i}`, open: i === cur.shot, ontoggle: (e) => { if (e.target.open && cur.shot !== i) pick(i, { scroll: false }); } },
    h("summary", {}, h("span", { class: "beat-n" }, i + 1), h("span", { class: "plan-words", lang: lang(b.on_screen || b.vo) }, b.on_screen || b.vo || "No words yet"),
      h("span", { class: `plan-tool ${s.cost}` }, s.tool_name),
      h("span", { class: "plan-cam" }, s.camera.move && moveDemo(s.camera.move), s.camera.name || "No move set")),
    h("div", { class: "plan-body" },
      s.why && h("p", { class: "why" }, s.why, s.layers?.length ? ` With ${s.layers.join(" and ").toLowerCase()} on top.` : "", s.worker && ` Made by ${WHO[s.worker] || s.worker}.`),
      only ? h("p", {}, "This look shows only you, so there's no picture to choose.") : choices("What people see", `tool-${i}`, o.tools.map((t) => (t.id === chosen ? { ...t, off: "" } : t)), chosen, (tool) => set({ tool })),
      animated && motionFields(b, saveSoon),
      s.stage?.kind === "set" && setFields(s, i, o.stage, set, (what, button) => run("stage", { shot: i, what }, button)),
      s.stage?.kind === "guide" && guideFields(s, i, o.stage, set),
      s.needs_file && s.waiting && h("p", { class: "aside" }, "Add your file for this shot in the Pictures step."),
      !only && s.tool !== "face" && s.tool !== "blender" && h("div", { class: "pair" }, field("What's in the picture", tied(b, inPicture, { rows: 2 }), "Name the things in it and where the light comes from."),
        b.visual && field("What it proves", tied(b, "claim", { rows: 2 }))),
      field("Where the fact comes from", tied(b, "source"), "Only if this shot shows a number or a proof, for example: Reuters, 2026."),
      h("fieldset", { class: "choices" }, h("legend", {}, "Camera move"), h("div", { class: "moves" }, (s.tool === "blender" ? o.stage.moves : o.camera).map((c) =>
        h("label", { class: "move" }, h("input", { type: "radio", name: `move-${i}`, value: c.id, checked: c.id === s.camera.move, onchange: () => set({ move: c.id }) }), moveDemo(c.id), h("strong", {}, c.name), h("span", {}, c.about))))),
      o.transitions.length > 0 && i < v.shots.length - 1 && field("How it changes to the next shot", select(o.transitions, s.transition, (transition) => set({ transition }))),
      !drawn() && field("Note for filming", tied(b, "shot"), "MCU means from the chest up."),
      h("ul", { class: "notes" }, s.empty_top && h("li", { class: "improve" }, EMPTY_TOP), v.report.notes.filter((n) => n.shot === i && !(drawn() && n.level === "tip")).map((n) => h("li", { class: n.level }, n.text)))));
}

const WHO = { opus: "Opus", sonnet: "Sonnet", haiku: "Haiku", gemini: "Gemini", chatgpt: "ChatGPT" };
const SCENES = { manim: [["counter", "A number counting up"], ["bars", "A bar chart"], ["steps", "Steps joined by arrows"]], three: [["windows", "Windows piling up (3D)"], ["debris", "Bits flying off (3D)"], ["bars", "Bars (3D)"]] };

function motionFields(b, saveNow) {
  const m = b.motion;
  const options = Object.entries(SCENES).flatMap(([r, kinds]) => kinds.map(([k, name]) => ({ id: `${r}:${k}`, name, r })))
    .filter((o) => state.services.find((s) => s.id === o.r)?.state === "ready" || o.id === `${m.renderer}:${m.kind}`);
  const list = (key, parse) => { const el = h("input", { value: (m[key] || []).join(", "), onchange: () => { m[key] = el.value.split(",").map((x) => x.trim()).filter(Boolean).map(parse).filter((x) => x === x); saveSoon(); } }); return el; };
  return h("div", { class: "pair" }, field("Animation", select(options, `${m.renderer}:${m.kind}`, (v) => { [m.renderer, m.kind] = v.split(":"); saveNow(); })),
    field("Title", tied(m, "title")), field("Labels", list("labels", String), "Separate with commas."), field("Numbers", list("values", Number), "Separate with commas."));
}

// ── 4. pictures ───────────────────────────────────────────────────────────────

const waiting = () => cur.view.shots.filter((s) => s.waiting);

/** Who makes the pictures: what you picked while it still works, else your own account, else this PC. */
function maker() {
  const works = { local: true, gemini: isReady("gemini"), openai: isReady("openai"), gemini_signin: isReady("signin:gemini"), chatgpt_signin: isReady("signin:chatgpt") };
  const provider = works[picks.provider] ? picks.provider : ["gemini_signin", "chatgpt_signin", "local"].find((p) => works[p]);
  return { provider, clips: picks.clips && provider === "gemini" };
}

function pictures() {
  if (!cur.script) return h("p", {}, "Write the script first.");
  const v = cur.view;
  if (v.style === "talking_head") return h("p", {}, "This look shows only you, so there are no pictures to make. You can still pick another look under Idea.");
  const off = (id) => (isReady(id) ? "" : "Needs a key, see Tools");
  const mine = (id) => (isReady(`signin:${id}`) ? "" : "Not connected, see above");
  const { provider } = maker();
  const own = accounts(["gemini", "chatgpt"]);
  const missing = own.some((s) => s.state !== "ready");
  const last = v.jobs.find((j) => j.step === "pictures" && j.state === "done");
  const look = () => field("Light and look", select(state.boot.looks, v.settings.look, (id) => change("", { method: "PATCH", body: { settings: { look: id } } }).then((ok) => ok && render())), state.boot.looks.find((l) => l.id === v.settings.look)?.about);
  return [
    own.length > 0 && h("details", { class: "block own", open: missing }, h("summary", {}, missing ? "Your accounts for pictures" : "Gemini and ChatGPT are connected"),
      h("p", {}, "Pictures made here cost no extra money. They count toward your plan's limits."),
      h("ul", { class: "tools accounts" }, own.map(accountRow))),
    drawn() ? h("section", { class: "block" }, h("p", {}, "Word cards, drawn scenes and 3D sets are made with the video, free. Only pictures from a service, or from you, are added here."),
      v.shots.some((s) => s.cost !== "free") && h("div", { class: "pair" }, look()))
      : h("section", { class: "block" },
        choices("Who makes them", "provider", [
          { id: "local", name: "This PC", cost: "said", about: "Word cards and drawn animations. Good enough for a first draft." },
          { id: "gemini_signin", name: "Gemini", cost: "plan", about: "AI pictures on your Google account, about 2 minutes each.", off: mine("gemini") },
          { id: "chatgpt_signin", name: "ChatGPT", cost: "plan", about: "AI pictures on your ChatGPT account, about 2 minutes each.", off: mine("chatgpt") },
          { id: "gemini", name: "Gemini, with a key", cost: "paid", about: "AI pictures, about ₹3 each.", off: off("gemini") },
          { id: "openai", name: "OpenAI, with a key", cost: "paid", about: "AI pictures, priced by OpenAI.", off: off("openai") }], provider, (p) => { picks.provider = p; render(); }),
        provider !== "local" && h("div", { class: "pair" }, look(),
          provider === "gemini" && toggle("Make them move", "Gemini turns each picture into a short clip. This costs much more.", picks.clips, (on) => { picks.clips = on; drawDock(); }))),
    last?.result?.problems?.length > 0 && h("div", { class: "aside" }, h("strong", {}, "Some pictures weren't made as planned."), h("ul", {}, last.result.problems.map((p) => h("li", {}, p)))),
    h("ul", { class: `pics${drawn() ? " story" : ""}` }, v.shots.map((s, i) => picture(s, i))),
  ];
}

function picture(s, i) {
  const pic = cur.view.pictures[i];
  const empty = s.empty_top ? "You below, empty on top" : s.needs_file ? "Add your file" : s.waiting ? "Not made yet" : s.tool === "screen" ? "Add your recording" : "You on camera";
  const service = drawn() ? s.cost !== "free" : !["face", "screen"].includes(s.tool);
  return h("li", { id: `shot-${i}`, class: s.waiting ? "pic" : "pic none" },
    drawn() && !s.waiting && !pic ? frame(s, "pictures") : h("div", { class: `pic-box${drawn() ? " tall" : ""}` }, pic ? (pic.clip ? h("video", { src: pic.url, muted: true, loop: true, playsInline: true, controls: true }) : h("img", { src: pic.url, alt: `Picture for shot ${i + 1}` })) : h("span", {}, empty)),
    h("div", { class: "pic-text" }, h("strong", {}, `Shot ${i + 1}`), " ", h("span", { lang: lang(s.on_screen || s.vo) }, s.on_screen || s.vo)),
    h("div", { class: "row" },
      uploader("picture", pic ? "Use mine" : "Add mine", "image/*,video/*", { shot: i }),
      pic && service && h("button", { type: "button", onclick: (e) => run("pictures", drawn() ? { only: [i] } : { ...maker(), only: [i] }, e.currentTarget) }, "Remake"),
      pic && h("button", { type: "button", class: "icon-button", title: "Take it off this shot", "aria-label": `Take the picture off shot ${i + 1}`, onclick: async () => { if (await change(`/files/picture?shot=${i}`, { method: "DELETE" })) render(); } }, icon("bin"))));
}

// ── 5. preview ────────────────────────────────────────────────────────────────

const currentTake = () => cur.view.takes.find((t) => t.n === cur.take);

function player(take) {
  const video = h("video", { src: take.url, controls: true, playsInline: true, preload: "metadata", "aria-label": `Take ${take.n}` });
  video.addEventListener("timeupdate", () => {
    const at = take.spans.find((s) => video.currentTime >= s.start && video.currentTime < s.end);
    if (at && at.index !== cur.shot && !video.seeking) { cur.shot = at.index; drawStrip(); }
  });
  cur.player = video;
  const takes = cur.view.takes;
  fill(cur.side, h("div", { class: "frame film" }, video),
    h("div", { class: "side-note" }, takes.length > 1 ? field("Take", select(takes.map((t) => ({ id: String(t.n), name: `Take ${t.n}${t.stand_in ? ", draft" : ""}${t.old ? ", older script" : ""}` })), String(take.n), (n) => { cur.take = Number(n); render(); }))
      : `Take ${take.n}${take.stand_in ? ", a draft" : ""}, ${clock(take.duration)}`));
}

function preview() {
  if (!cur.script) return h("p", {}, "Write the script first.");
  const take = currentTake();
  return [take && checks(take), take && !cur.setup ? h("p", {}, h("button", { type: "button", onclick: () => { cur.setup = true; render(); } }, drawn() ? "Change the music or words" : "Change your clip, colour, music or sound")) : setup()];
}

function setup() {
  const v = cur.view;
  const s = v.settings;
  const set = (settings) => change("", { method: "PATCH", body: { settings } });
  if (drawn()) {
    return [
      h("section", { class: "block" }, h("h2", {}, "Music"), h("p", {}, v.uploads.music ? "Cuts land on its beat." : "Optional. Add a track and the cuts land on its beat. Without one the video is silent."), musicRow(v)),
      h("section", { class: "block" }, h("h2", {}, "Words"),
        toggle("Show the words on screen", "Three at a time, so it works with the sound off.", s.captions, (on) => set({ captions: on })),
        toggle("Name each camera move on screen", "A small card such as \"Slow push-in\". For how-to videos about filming.", s.technique_cards, (on) => set({ technique_cards: on }))),
    ];
  }
  return [
    h("section", { class: "block" }, h("h2", {}, "Your clip"),
      v.uploads.footage ? h("div", { class: "have" }, h("video", { src: v.upload_urls.footage, muted: true, controls: true, preload: "metadata", playsInline: true }), h("p", {}, "Your clip is in. Pauses are cut out and the shots follow your words."))
        : h("p", {}, "Film yourself saying the script, upright, in one go. Mistakes are fine: leave a pause and say the line again. Without a clip you get a silent draft with a plain figure in your place."),
      h("div", { class: "row" }, uploader("footage", v.uploads.footage ? "Use another clip" : "Add your clip", ".mp4,.mov,.webm,.mkv,.m4v"),
        v.uploads.footage && h("button", { type: "button", class: "quiet", onclick: async () => { if (await change("/files/footage", { method: "DELETE" })) render(); } }, "Remove"))),
    h("section", { class: "block" }, h("h2", {}, "Colour"),
      h("fieldset", { class: "choices" }, h("legend", { class: "sr" }, "Colour of your clip"), h("div", { class: "grades" }, state.boot.grades.map((g) =>
        h("label", { class: "grade" }, h("input", { type: "radio", name: "grade", value: g.id, checked: g.id === s.grade, onchange: () => set({ grade: g.id }) }), h("span", { class: "swatch", "data-grade": g.id }), g.name))))),
    h("section", { class: "block" }, h("h2", {}, "Sound"),
      toggle("Sound effects on each new shot", "Soft whooshes and pops, made on this PC.", s.sound_design, (on) => set({ sound_design: on })),
      musicRow(v), v.uploads.music && volume(s, set), v.uploads.music && h("p", { class: "hint" }, "It dips while you speak.")),
    h("section", { class: "block" }, h("h2", {}, "Extras"),
      toggle("Cut out pauses", "Removes silence between your sentences.", s.cut_silence, (on) => set({ cut_silence: on })),
      toggle("Progress bar", "Fills as the video plays, so people see how much is left.", s.progress_bar, (on) => set({ progress_bar: on }))),
  ];
}

const musicRow = (v) => [
  h("div", { class: "row" }, uploader("music", v.uploads.music ? "Change the music" : "Add music", ".mp3,.wav,.m4a,.aac,.ogg,.flac", askLicense),
    v.uploads.music && h("button", { type: "button", class: "quiet", onclick: async () => { if (await change("/files/music", { method: "DELETE" })) render(); } }, "Remove the music")),
  v.uploads.music && h("p", { class: "hint" }, `Music: ${state.boot.licenses.find((l) => l.id === v.music_license)?.name || ""}${v.music_credit ? `, ${v.music_credit}` : ""}.`),
];

function volume(s, set) {
  const el = h("input", { type: "range", min: "0", max: "0.6", step: "0.02", value: String(s.music_volume), onchange: () => set({ music_volume: Number(el.value) }) });
  return field("How loud the music is", el);
}

async function askLicense() {
  const kinds = select(state.boot.licenses, "own", () => { credit.closest(".field").hidden = !kinds.value.startsWith("cc-by"); });
  const credit = h("input", { placeholder: "Song by Artist, CC BY 4.0, link" });
  const creditField = field("Credit line", credit, "Free-with-credit music needs this in your post.");
  creditField.hidden = true;
  return dialog("Where is this music from?", [field("Source", kinds), creditField, h("p", { class: "hint" }, "Songs from films, albums or Instagram's own library can't be used. They get videos muted or taken down.")],
    [{ text: "Add the music", class: "main", value: () => ({ license: kinds.value, credit: credit.value }) }, { text: "Cancel", class: "quiet" }]);
}

function checks(take) {
  const by = (s) => take.quality.filter((r) => r.status === s);
  const failed = by("fail"), passed = by("pass"), skipped = by("skip");
  const v = take.verdict;
  const watch = h("button", { type: "button", class: "money", onclick: (e) => run("inspect", { take: take.n }, e.currentTarget) }, "Have the crew watch it");
  if (!v && isReady("claude")) api(`videos/${vid()}/quote`, { method: "POST", body: { step: "inspect", options: { take: take.n } } }).then((q) => watch.append(h("span", { class: "price" }, q.text))).catch(() => {});
  const line = (r) => h("li", { class: r.status }, icon({ pass: "tick", fail: "warn", skip: "skip" }[r.status]), h("div", {}, h("strong", {}, r.title), r.status === "fail" ? h("p", {}, r.fix || r.means, r.detail && h("small", {}, ` Measured: ${r.detail}`)) : h("p", {}, r.means)));
  return h("section", { class: "block checks" },
    h("h2", {}, failed.length ? `${failed.length} thing${failed.length > 1 ? "s" : ""} could be better` : "Every check passed"),
    take.stand_in && h("p", {}, "This is a silent draft. Checks on your voice and your picture wait until your clip is in."),
    h("ul", { class: "check-list" }, failed.map(line)),
    h("details", {}, h("summary", {}, `${passed.length} passed, ${skipped.length} not checked`), h("ul", { class: "check-list" }, passed.map(line), skipped.map(line))),
    take.notes.length > 0 && h("details", {}, h("summary", {}, "What the editor did"), h("ul", {}, take.notes.map((n) => h("li", {}, n)))),
    v ? h("div", { class: `verdict ${v.ship ? "yes" : "no"}` }, h("h3", {}, v.ship ? "The director says it's ready" : "The director wants changes"), h("p", {}, v.summary), v.fixes.length > 0 && h("ul", {}, v.fixes.map((f) => h("li", {}, f))))
      : isReady("claude") && h("p", { class: "row" }, watch));
}

// ── 6. finish ─────────────────────────────────────────────────────────────────

function finish() {
  const take = currentTake();
  if (!take) return h("p", {}, "Make the video first. Then its file, caption and hashtags are here.");
  const text = (key, name) => take.texts[key] && h("section", { class: "block" }, h("div", { class: "block-head" }, h("h2", {}, name), h("button", { type: "button", onclick: () => copy(take.texts[key], name) }, icon("copy"), "Copy")), h("p", { class: "post-text", lang: lang(take.texts[key]) }, take.texts[key]));
  const command = take.openfilm && `npx -y openfilm@latest open "${take.openfilm}"`;
  return [
    take.stand_in && h("p", { class: "aside" }, "This take is a draft with a stand-in for you. ", h("a", { href: `#/v/${vid()}/preview` }, "Add your clip to make the real one.")),
    take.old && h("p", { class: "aside" }, "The script changed after this take. ", h("a", { href: `#/v/${vid()}/preview` }, "Make it again to match.")),
    h("section", { class: "block" }, h("h2", {}, "Your video"), h("p", { class: "path" }, `${take.folder}`), h("p", {}, `final.mp4, ${clock(take.duration)}, upright 1080 by 1920.`),
      h("p", {}, h("a", { class: "button", href: take.url, download: `${vid()}-take-${take.n}.mp4` }, "Save a copy"))),
    text("caption", "Caption"), text("first_comment", "First comment"),
    !take.texts.caption && h("p", { class: "aside" }, "There's no caption yet. ", h("a", { href: `#/v/${vid()}/script` }, "Add one under the script"), ", then make the video again."),
    command && h("details", { class: "block" }, h("summary", {}, "Fine-tune it by hand"), h("p", {}, "The cuts, captions and titles are also saved as an OpenFilm project, a free editor. It needs Node.js. Paste this in a terminal:"),
      h("pre", {}, command), h("button", { type: "button", onclick: () => copy(command, "Command") }, icon("copy"), "Copy")),
  ];
}
