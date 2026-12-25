// Starts the app, picks the screen from the address and keeps an eye on running work.
import { announce, api, attempt, dialog, fill, h } from "./ui.js";
import { home } from "./home.js";
import { activity, tools } from "./tools.js";
import { flush, onJobs, videoScreen } from "./video.js";

export const state = { boot: null, services: [], jobs: [] };
const main = document.getElementById("main");
let seen = new Map();
let timer;

async function route(moved = true) {
  await flush();
  const [name = "", id, step] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const nav = { "": "home", v: "home", tools: "tools", activity: "activity" }[name];
  for (const a of document.querySelectorAll("[data-nav]")) {
    if (a.dataset.nav === nav) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  try {
    if (name === "v" && id) await videoScreen(main, id, step);
    else if (name === "tools") await tools(main);
    else if (name === "activity") await activity(main);
    else await home(main);
  } catch (err) {
    fill(main, h("div", { class: "page" }, h("h1", {}, "That didn't open"), h("p", {}, err.message),
      h("p", {}, h("a", { class: "button", href: "#/" }, "Back to your videos"))));
  }
  const title = main.querySelector("h1")?.textContent;
  document.title = title ? `${title} · UGC studio` : "UGC studio";
  if (moved) {
    window.scrollTo(0, 0);
    main.focus({ preventScroll: true });
  }
}

export const refresh = () => route(false);

export async function loadServices(fresh = false) {
  state.services = await api(`services${fresh ? "?fresh=1" : ""}`);
  return state.services;
}

export const service = (id) => state.services.find((s) => s.id === id);
export const isReady = (id) => service(id)?.state === "ready";

/** Ask often while something runs, seldom when nothing does. */
export async function poll() {
  clearTimeout(timer);
  let wait = 4000;
  try {
    const jobs = await api("jobs");
    const active = jobs.filter((j) => j.state === "running" || j.state === "waiting");
    wait = active.length ? 900 : 4000;
    const dot = document.getElementById("running");
    dot.hidden = !active.length;
    dot.textContent = active.length ? `${active.length} running` : "";
    const ended = jobs.filter((j) => seen.has(j.id) && seen.get(j.id) !== j.state && !["running", "waiting"].includes(j.state));
    for (const j of ended) announce(`${j.name}: ${j.state === "done" ? "done" : j.doing}`);
    seen = new Map(jobs.map((j) => [j.id, j.state]));
    state.jobs = jobs;
    if (!onJobs(jobs, ended) && ended.length && !location.hash.startsWith("#/v/") && !main.contains(document.activeElement?.closest("textarea,input"))) await refresh();
  } catch { /* the next try will say if the app is really gone */ }
  timer = setTimeout(poll, document.hidden ? 8000 : wait);
}

document.getElementById("quit").addEventListener("click", async () => {
  const running = state.jobs.some((j) => j.state === "running");
  const yes = await dialog("Close the app?", h("p", {}, running ? "Something is still running and will be stopped. Your videos are saved." : "Your videos are saved. Open it again any time."),
    [{ text: "Close app", class: "main", result: true, focus: true }, { text: "Keep it open", class: "quiet" }]);
  if (!yes) return;
  await flush();
  await attempt(() => api("close", { method: "POST", body: {} }));
  clearTimeout(timer);
  window.removeEventListener("hashchange", route);
  fill(document.body, h("main", { class: "closed" }, h("h1", {}, "The app is closed"), h("p", {}, "You can close this tab.")));
});

async function begin() {
  state.boot = await api("boot");
  loadServices().then(() => { if (!main.contains(document.activeElement?.closest("textarea,input"))) refresh(); }).catch(() => {});
  window.addEventListener("hashchange", () => route());
  // Closing or reloading the tab within half a second of typing: the save still goes out.
  window.addEventListener("pagehide", () => { flush(); });
  await route(false);
  poll();
}

begin().catch((err) => fill(main, h("div", { class: "page" }, h("h1", {}, "The app didn't start"), h("p", {}, err.message))));
