// Your own Gemini, ChatGPT and Claude accounts: connected or not, connect, and on or off.
import { announce, api, attempt, h, icon, toast, toggle } from "./ui.js";
import { loadServices, refresh, state } from "./app.js";

const SHOWN = { ready: ["tick", "Connected"], needs_sign_in: ["cross", "Not connected"], not_installed: ["cross", "Not installed"], off: ["stop", "Switched off"] };
const asking = new Map();          // account -> when its sign-in was started
const LONGEST = 5 * 60 * 1000;

export const accounts = (ids) => state.services.filter((s) => s.group === "signin" && (!ids || ids.includes(s.account)));

/** Wait for the sign-in in the other tab. The tool itself says when it worked. */
async function wait(row) {
  const began = asking.get(row.account);
  let now = { waiting: true };
  while (now.waiting && Date.now() - began < LONGEST) {
    await new Promise((done) => { setTimeout(done, 2500); });
    if (asking.get(row.account) !== began) return;          // started again meanwhile
    now = await api(`accounts/${row.account}`).catch(() => ({ waiting: true }));
  }
  asking.delete(row.account);
  if (now.ready) {
    await loadServices().catch(() => {});
    toast(`${row.name} is connected`);
    announce(`${row.name} is connected`);
  } else {
    toast(`${row.name} isn't connected yet. Press Connect to try again.`, true);
  }
  await refresh();
}

async function connect(row, button) {
  if (!await attempt(() => api(`accounts/${row.account}/connect`, { method: "POST", body: {} }), button)) return;
  asking.set(row.account, Date.now());
  wait(row);
  await refresh();
}

async function use(row, on) {
  toast(on ? `Switching ${row.name} on…` : `Switching ${row.name} off…`);
  const rows = await attempt(() => api(`accounts/${row.account}/use`, { method: "POST", body: { on } }));
  if (rows) {
    state.services = rows;
    toast(on ? `${row.name} is on` : `${row.name} is off. Nothing here will use it.`);
  }
  await refresh();
}

function install(row, again) {
  return h("div", { class: "install" }, h("p", {}, "Run this once in a terminal, then check again:"),
    h("div", { class: "row" }, h("code", {}, row.install),
      h("button", { type: "button", class: "quiet", "aria-label": `Copy the command that installs ${row.name}`, onclick: async (e) => { if (await attempt(() => navigator.clipboard.writeText(row.install).then(() => true), e.currentTarget)) toast("Copied"); } }, icon("copy"), "Copy"),
      h("button", { type: "button", class: "quiet", "aria-label": `Check again for ${row.name}`, onclick: (e) => again(e.currentTarget) }, icon("redo"), "Check again")));
}

export async function checkAgain(button) {
  if (button) button.lastChild.textContent = "Checking…";
  await attempt(() => loadServices(true), button);
  toast("Checked again");
  await refresh();
}

export function accountRow(row) {
  const waiting = asking.has(row.account);
  const [mark, word] = waiting ? ["play", "Waiting for you"] : SHOWN[row.state];
  return h("li", { class: row.state }, h("span", { class: "state" }, icon(mark), word),
    h("div", {}, h("strong", {}, row.name), h("span", { class: "sub" }, `${row.use}. ${row.cost}.`),
      waiting ? h("p", { class: "fix", role: "status" }, "Finish signing in, in the browser tab or window that opened. This changes by itself.")
        : row.state === "needs_sign_in" && ["with_key", "unclear"].includes(row.why) && h("p", { class: "fix" }, row.fix, row.why === "with_key" && " Connect to use your plan instead."),
      row.state === "not_installed" && install(row, checkAgain)),
    row.state === "needs_sign_in" ? h("button", { type: "button", class: waiting ? "" : "main", "aria-label": `${waiting ? "Open the sign-in again" : "Connect"}: ${row.name}`, onclick: (e) => connect(row, e.currentTarget) }, waiting ? "Open it again" : "Connect")
      : ["ready", "off"].includes(row.state) && toggle(h("span", {}, "Use it", h("span", { class: "sr" }, ` (${row.name})`)), "", row.state === "ready", (on) => use(row, on)));
}
