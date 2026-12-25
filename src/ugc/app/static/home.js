// The first screen: start a video, or carry on with one.
import { ago, api, attempt, choices, clock, dialog, field, fill, h, icon, select, toast } from "./ui.js";
import { isReady, poll, refresh, state } from "./app.js";
import { lang } from "./frame.js";

export const STEPS = [["idea", "Idea"], ["script", "Script"], ["shots", "Shots"], ["pictures", "Pictures"], ["preview", "Preview"], ["finish", "Finish"]];
const NEXT = { idea: "Say what it's about", script: "Write the script", shots: "Look over the shots", pictures: "Make the pictures",
  preview: "Make the video", finish: "Get it ready to post" };

const draft = { brief: "", style: "", channel: "" };

export async function home(main) {
  const list = await api("videos");
  const { boot } = state;
  draft.channel ||= boot.channels[0].id;
  draft.style ||= boot.styles[0].id;
  const brief = h("textarea", { id: "brief", rows: 3, placeholder: "For example: 3 free tools that replace paid video apps", oninput: () => { draft.brief = brief.value; } }, draft.brief);
  const begin = async (button) => {
    if (!brief.value.trim()) { brief.focus(); return toast("Say in a line what the video is about.", true); }
    const video = await attempt(() => api("videos", { method: "POST", body: draft }), button);
    if (video) { draft.brief = ""; location.hash = `#/v/${video.id}/script`; }
  };
  const example = async (button) => {
    const video = await attempt(() => api("videos", { method: "POST", body: { example: true } }), button);
    if (video) location.hash = `#/v/${video.id}/script`;
  };
  const start = h("section", { class: "start" },
    h("h1", {}, h("label", { for: "brief" }, "What's the next video about?")),
    brief,
    h("p", { class: "hint" }, "English या हिन्दी, both work. One or two sentences are enough."),
    h("div", { class: "start-row" },
      choices("How it looks", "style", boot.styles, draft.style, (v) => { draft.style = v; }),
      h("div", { class: "start-go" },
        field("Where it's going", select(boot.channels, draft.channel, (v) => { draft.channel = v; })),
        h("button", { type: "button", class: "main big", onclick: (e) => begin(e.currentTarget) }, "Start this video"))));
  const claudeOff = state.services.length > 0 && !isReady("claude") && !["sonnet", "chatgpt", "gemini"].some((n) => isReady(`crew:${n}`));
  fill(main, h("div", { class: "page" }, start,
    claudeOff && h("p", { class: "aside" }, "No writer is connected yet. You can still write or paste a script and make a free draft. ", h("a", { href: "#/tools" }, "Connect your accounts")),
    h("section", { class: "videos" },
      h("h2", {}, "Your videos"),
      list.length ? h("ul", { class: "video-list" }, list.map(row))
        : h("div", { class: "empty" }, h("p", {}, "Nothing here yet. Want to see how it works first? The example is a finished 5-shot script that you can take all the way to a video, free."),
          h("button", { type: "button", onclick: (e) => example(e.currentTarget) }, "Open the example")),
      list.length > 0 && h("button", { type: "button", class: "quiet", onclick: (e) => example(e.currentTarget) }, "Open the example again"))));
}

function row(v) {
  const done = STEPS.filter(([id]) => v.steps[id] === "done").length;
  return h("li", {},
    h("a", { class: "video-row", href: `#/v/${v.id}/${v.next}` },
      h("span", { class: "thumb" }, v.picture ? h("img", { src: v.picture, alt: "", loading: "lazy" }) : icon("play")),
      h("span", { class: "video-main" }, h("strong", { lang: lang(v.title) }, v.title),
        h("span", { class: "sub" }, v.job ? `${v.job.name}…` : `Next: ${NEXT[v.next].toLowerCase()}`)),
      h("span", { class: "video-facts" },
        h("span", { class: "dots", role: "img", "aria-label": `${done} of 6 steps done` }, STEPS.map(([id]) => h("i", { class: v.steps[id] }))),
        h("span", { class: "sub" }, v.shots ? `${v.shots} shots, ${clock(v.seconds)}` : "No script yet", ", ", ago(v.updated_at)))),
    h("button", { type: "button", class: "icon-button", title: "Remove", "aria-label": `Remove ${v.title}`, onclick: () => remove(v) }, icon("bin")));
}

async function remove(v) {
  const yes = await dialog("Remove this video?", h("p", {}, `“${v.title}” leaves this list. Its files stay on your PC, in the _bin folder next to your videos.`),
    [{ text: "Remove it", class: "main", result: true }, { text: "Keep it", class: "quiet", focus: true }]);
  if (!yes) return;
  if (await attempt(() => api(`videos/${v.id}`, { method: "DELETE" }))) { toast("Removed"); await refresh(); poll(); }
}
