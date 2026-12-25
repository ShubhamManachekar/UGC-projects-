// What's signed in and installed, and what has run.
import { ago, api, attempt, fill, h, icon, rupees, toast } from "./ui.js";
import { accountRow, accounts, checkAgain } from "./accounts.js";
import { loadServices, poll, state } from "./app.js";

const GROUPS = [
  ["ai", "Optional: services with a key", "You don't need these when your own accounts are connected. These write, direct and draw. Each one bills your own account, and this app asks before every paid step."],
  ["crew", "Your crew", "Who does which job once its account above is connected."],
  ["tool", "On this PC", "Free. They do the cutting, captions, animations and sound."],
  ["other", "Only for the automatic pipeline", "Used by the ugc run command, not by the screens here."],
];
const STATES = { ready: ["tick", "Ready"], needs_sign_in: ["cross", "Not signed in"], not_installed: ["cross", "Not installed"], off: ["stop", "Switched off"] };

/** Text with `commands` in backticks shown as code. */
export const coded = (text) => text.split(/(`[^`]+`)/).map((t) => (t.startsWith("`") ? h("code", {}, t.slice(1, -1)) : t));

export async function tools(main) {
  if (!state.services.length) {
    fill(main, h("div", { class: "page" }, h("h1", {}, "Tools"), h("p", { class: "loading" }, "Checking what's on this PC…")));
    await loadServices();
  }
  const keys = async (button) => {
    if (await attempt(() => api("open", { method: "POST", body: { what: "keys" } }), button)) toast("Opened. Save the file, then press Check again.");
  };
  fill(main, h("div", { class: "page" },
    h("div", { class: "page-head" }, h("div", {}, h("h1", {}, "Tools"), h("p", {}, "What's ready to use and what's missing. Keys stay in one file on this PC. This app only checks that they're filled in and never shows them.")),
      h("div", { class: "head-buttons" }, h("button", { type: "button", onclick: (e) => checkAgain(e.currentTarget) }, icon("redo"), "Check again"),
        h("button", { type: "button", onclick: (e) => keys(e.currentTarget) }, icon("file"), "Open keys file"))),
    accounts().length > 0 && h("section", { class: "tool-group" }, h("h2", {}, "Your accounts"),
      h("p", {}, "Connect once, on the company's own sign-in page. No key and no bill. This app never sees your password."),
      h("ul", { class: "tools accounts" }, accounts().map(accountRow))),
    GROUPS.map(([id, name, about]) => {
      const rows = state.services.filter((s) => s.group === id);
      return rows.length > 0 && h("section", { class: "tool-group" }, h("h2", {}, name), h("p", {}, about),
        h("ul", { class: "tools" }, rows.map((s) => h("li", { class: s.state },
          h("span", { class: "state" }, icon(STATES[s.state][0]), s.how && s.state === "ready" ? `Ready, ${s.how.charAt(0).toLowerCase()}${s.how.slice(1)}` : s.group === "ai" && s.state === "needs_sign_in" ? "No key yet" : STATES[s.state][1]),
          h("div", {}, h("strong", {}, s.name), h("span", { class: "sub" }, coded(s.use), s.cost && `. ${s.cost}`),
            s.fix && h("p", { class: "fix" }, coded(s.fix)), s.id === "mascot" && packButton(s.state))))));
    })));
}

/** Adds the mascot's ready-made pictures from a zip. */
function packButton(now) {
  const input = h("input", { type: "file", accept: ".zip", hidden: true, onchange: async () => {
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    button.textContent = "Adding…";
    const rows = await attempt(() => api(`mascot/pack?${new URLSearchParams({ name: file.name })}`, { method: "PUT", file }), button);
    if (rows) { await loadServices(); toast("The pictures are in"); }
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } });
  const button = h("button", { type: "button", onclick: () => input.click() }, now === "ready" ? "Add a newer pack" : "Add the pack");
  return h("p", {}, button, input);
}

const MARK = { done: ["tick", "Done"], failed: ["warn", "Didn't work"], stopped: ["stop", "Stopped"], running: ["play", "Running"], waiting: ["play", "Waiting"] };

export async function activity(main) {
  const jobs = await api("jobs");
  const spent = jobs.reduce((n, j) => n + (j.spent_usd || 0), 0);
  fill(main, h("div", { class: "page" }, h("h1", {}, "Activity"),
    h("p", {}, jobs.length ? `Everything that ran, newest first. ${spent ? `These steps cost ${rupees(spent, state.boot.inr_per_usd)}.` : "None of it cost money."}` : "Nothing has run yet. When you make pictures or a video, it shows here."),
    h("ul", { class: "jobs" }, jobs.map((j) => h("li", { class: j.state },
      h("span", { class: "state" }, icon(MARK[j.state][0]), MARK[j.state][1]),
      h("div", {}, h("strong", {}, j.name), h("span", { class: "sub" }, h("a", { href: `#/v/${j.video}` }, j.video_title), `, ${ago(j.created_at)}`, j.spent_usd > 0 && `, ${rupees(j.spent_usd, state.boot.inr_per_usd)}`),
        j.state === "running" && h("p", {}, j.doing),
        j.error && h("p", { class: "fix" }, j.error.what, " ", j.error.todo),
        logBox(j)),
      ["running", "waiting"].includes(j.state) && h("button", { type: "button", onclick: async (e) => { await attempt(() => api(`jobs/${j.id}/stop`, { method: "POST", body: {} }), e.currentTarget); poll(); } }, icon("stop"), "Stop"))))));
}

export function logBox(job) {
  const pre = h("pre", { tabindex: "0" }, "Loading…");
  const box = h("details", { class: "log", ontoggle: async () => {
    if (!box.open) return;
    const full = await api(`jobs/${job.id}`).catch((e) => ({ log: e.message }));
    pre.textContent = [full.error?.detail, full.log].filter(Boolean).join("\n\n") || "Nothing was written.";
  } }, h("summary", {}, "Details"), pre);
  return box;
}
