// Shared state, server calls and small building blocks for every screen.

const store = {
  get: (k, fallback) => localStorage.getItem("sh_" + k) ?? fallback,
  set: (k, v) => localStorage.setItem("sh_" + k, v),
};

/** Each device gets its own random id, so people do not share one profile. */
function deviceUser() {
  let id = store.get("user");
  if (!id) {
    id = [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, "0")).join("");
    store.set("user", id);
  }
  return id;
}

export const state = {
  cfg: null,
  demo: false,        // simulated voices and attempts
  sample: false,      // looking at made-up demo data
  user: deviceUser(),
  account: null,      // {name, email} when signed in
  lang: store.get("lang", "hi-IN"),
  langs: store.get("langs", "").split(",").filter(Boolean), // the languages this person chose, in that order
  minutes: Number(store.get("minutes", 3)),
  guide: store.get("voice", "0") === "1",
  size: store.get("size", "M"),
  contrast: store.get("contrast", "0") === "1",
  familyVoice: store.get("familyVoice", ""),
};

const KEYS = { lang: "lang", langs: "langs", minutes: "minutes", guide: "voice", size: "size", contrast: "contrast", familyVoice: "familyVoice" };
export function save(key, value) {
  state[key] = value;
  store.set(KEYS[key], typeof value === "boolean" ? (value ? "1" : "0") : value);
}
export const onboarded = () => store.get("onboarded") === "1";
export const setOnboarded = () => store.set("onboarded", "1");
export function forgetDevice() {
  Object.keys(localStorage).filter((k) => k.startsWith("sh_")).forEach((k) => localStorage.removeItem(k));
}

/** Signed in, the server goes by the login cookie. "me" only asks for that. */
export function useAccount(account) {
  state.account = account;
  state.user = account ? "me" : deviceUser();
  const chosen = account && account.setup;
  if (!chosen) return;
  save("langs", chosen.langs);
  save("minutes", chosen.minutes);
  if (!chosen.langs.includes(state.lang)) save("lang", chosen.langs.includes(account.lang) ? account.lang : chosen.langs[0]);
}

export const langCfg = () => state.cfg.languages.find((l) => l.code === state.lang);
export const viewer = () => (state.sample ? "sample" : state.user);
export const query = (extra) => new URLSearchParams({ user: viewer(), lang: state.lang, ...extra });
/** The length mark renders poorly in some fonts. */
export const fmt = (sound) => (sound || "").replace(/ː/g, ":");
export const pct = (x) => Math.round(x * 100) + "%";

// ------------------------------------------------------------ server
export class ApiError extends Error {
  constructor(message, code) { super(message); this.code = code; }
}

// A free host sleeps when nobody is using it, and answers 502 until the app is up again.
const asleep = (r) => r.status === 502 || r.status === 504;
const WAKING = "The app is waking up. This can take a minute.";
const WAKE_TRIES = 20, WAKE_WAIT = 4000;
let waiting = 0, bannerBefore = "";

async function untilAwake(ask) {
  if (!waiting++) { bannerBefore = document.getElementById("banner")?.textContent || ""; showBanner(WAKING); }
  let r;
  try {
    for (let i = 0; i < WAKE_TRIES; i++) {
      await new Promise((done) => setTimeout(done, WAKE_WAIT));
      r = await ask();
      if (!asleep(r)) break;
    }
  } finally {
    if (!--waiting) showBanner(bannerBefore);
  }
  return r;
}

export async function api(path, opts = {}) {
  let r;
  const ask = () => fetch(path, { ...opts, headers: { ...opts.headers, ...(state.demo ? { "X-Demo": "1" } : {}) } });
  try {
    r = await ask();
    if (asleep(r) && !opts.method) r = await untilAwake(ask); // only reading is repeated, so nothing is ever saved twice
  } catch (_) {
    throw new ApiError("You seem to be offline. Please check the connection and try again.", "offline");
  }
  if (r.ok) return r;
  if (asleep(r)) throw new ApiError("The app is waking up. Please try again in a minute.", "retry");
  let detail = null;
  try { detail = (await r.json()).detail; } catch (_) { /* no message in the reply */ }
  const message = (detail && detail.message) || (typeof detail === "string" ? detail : "Something went wrong. Please try again.");
  if (detail && detail.code === "demo") enterDemo(message);
  if (detail && detail.code === "login") location.assign("/login" + (location.pathname === "/therapist" ? "?next=/therapist" : "")); // the login ran out
  throw new ApiError(message, detail && detail.code);
}
let visit = 0; // goes up each time a screen is opened
/** For filling a screen. If the person has moved on by the time it arrives, it never resolves, so it cannot replace the new screen. */
export async function getJSON(path, opts) {
  const mine = visit;
  try {
    const data = await (await api(path, opts)).json();
    if (mine === visit) return data;
  } catch (e) { if (mine === visit) throw e; }
  return new Promise(() => {});
}
export const sendJSON = (path, body, method = "POST") =>
  api(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export function enterDemo(message) {
  state.demo = true;
  showBanner(message);
}
export function showBanner(text) {
  const b = document.getElementById("banner");
  if (!b) return;
  b.hidden = !text;
  b.textContent = text || "";
}

// ------------------------------------------------------------ building blocks
/** h("button.btn", {onclick}, "Text", child) -> element. Text is never read as HTML. */
export function h(spec, props = {}, ...children) {
  const [tag, ...classes] = spec.split(".");
  const el = document.createElement(tag || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el[k] = v;
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const PATHS = {
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM5 11a7 7 0 0 0 14 0M12 18v3",
  play: "M7 5l12 7-12 7Z", check: "M5 13l4 4L19 7", close: "M6 6l12 12M18 6L6 18",
  settings: "M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4", info: "M12 11v6M12 7.5v.5M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  help: "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 17v.2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z",
  back: "M15 5l-7 7 7 7", next: "M9 5l7 7-7 7", stop: "M7 7h10v10H7Z", ear: "M8 20c3 2 5-1 5-3 0-3 5-4 5-9a6 6 0 0 0-12 0M10 9a2 2 0 0 1 4 0c0 2-2 2-2 4",
  map: "M4 4h6v6H4ZM14 4h6v6h-6ZM4 14h6v6H4ZM14 14h6v6h-6Z", chart: "M4 20h16M6 16l4-5 3 3 5-7",
  heart: "M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10Z",
  text: "M5 7h14M5 12h14M5 17h8", eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12ZM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  radio: "M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2ZM8 16a6 6 0 0 1 0-8M16 8a6 6 0 0 1 0 8M5 19A10 10 0 0 1 5 5M19 5a10 10 0 0 1 0 14",
  blocks: "M4 13h7v7H4ZM13 13h7v7h-7ZM8.5 4h7v7h-7Z", home: "M4 11l8-7 8 7v9h-5v-6H9v6H4Z", star: "M12 4l2.400 5 5.600 .8-4 3.900 .9 5.500L12 16.600l-4.900 2.600 .9-5.500-4-3.900 5.600-.8Z",
  again: "M5 12a7 7 0 1 0 2-5M7 3v4h4",
  down: "M12 5v14M6 13l6 6 6-6", up: "M12 19V5M6 11l6-6 6 6", dots: "M6 12h.01M12 12h.01M18 12h.01", trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
};
/** Icons are decoration: a text label always sits next to them. */
export function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS(ns, "path");
  p.setAttribute("d", PATHS[name]);
  svg.append(p);
  return svg;
}

/** Our own little helper: a speech bubble with a sound wave on top. Decoration only. */
export function mascot(mood = "hello") {
  const face = {
    hello: '<circle cx="46" cy="58" r="5"/><circle cx="74" cy="58" r="5"/><path d="M48 72q12 10 24 0" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>',
    listen: '<circle cx="46" cy="58" r="5"/><circle cx="74" cy="58" r="5"/><circle cx="60" cy="74" r="6"/>',
    happy: '<path d="M39 60q7-9 14 0M67 60q7-9 14 0" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/><path d="M46 69h28q-3 14-14 14t-14-14Z"/>',
  }[mood];
  const box = h("span.mascot", { "aria-hidden": "true" });
  box.innerHTML = `<svg viewBox="0 0 120 120"><path d="M28 32h64a16 16 0 0 1 16 16v36a16 16 0 0 1-16 16H58l-20 15v-15H28a16 16 0 0 1-16-16V48a16 16 0 0 1 16-16Z" fill="var(--accent)"/><g stroke="var(--accent)" stroke-width="6" stroke-linecap="round"><path d="M44 24v-6M60 24V8M76 24v-6"/></g><g fill="#fff">${face}</g></svg>`; // fixed drawing, no outside text
  return box;
}

export const button = (kind, iconName, label, onclick, props) =>
  h(`button.btn.${kind}`, { type: "button", onclick, ...props }, iconName && icon(iconName), h("span", {}, label));

/** A word in its own script, so the right font and reading voice are used. */
export const native = (spec, text, lang = state.lang) => h(spec, { lang: lang.split("-")[0] }, text);

export function choices(label, items, selected, onPick) {
  return h("div.chips", { role: "group", "aria-label": label }, items.map((it) =>
    h("button.chip", { type: "button", "aria-pressed": String(it.value === selected), onclick: () => onPick(it.value) },
      it.value === selected && icon("check"), it.lang ? native("span", it.label, it.lang) : it.label)));
}

/** Bottom sheet. Escape or the close button always works. Returns {close}. */
export function sheet(title, content, { onClose, closeLabel = "Close" } = {}) {
  const box = h("dialog.sheet", { "aria-label": title });
  const close = () => box.close();
  box.append(h("div.sheet-top", {}, h("h2", { tabindex: "-1" }, title),
    h("button.link", { type: "button", onclick: close }, icon("close"), closeLabel)), h("div", {}, content));
  box.onclose = () => { box.remove(); if (onClose) onClose(); };
  box.onclick = (e) => { if (e.target === box) close(); };
  document.body.append(box);
  box.showModal();
  box.querySelector("h2").focus();
  return { close, box };
}
export function closeSheets() {
  for (const s of document.querySelectorAll("dialog.sheet")) { s.onclose = null; s.close(); s.remove(); }
}

export function notice(title, message) {
  sheet(title, h("p.lead", {}, message));
}
/** Run an action from a button, and say so in plain words if it fails. */
export const guarded = (action) => async (...args) => {
  try { await action(...args); } catch (e) {
    if (!(e instanceof ApiError)) console.error(e);
    notice(e.code === "demo" ? "Demo mode" : "That did not work",
      e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
  }
};

// ------------------------------------------------------------ screens
const screens = {};
let leave = null;
export const screen = (name, render) => { screens[name] = render; };
/** A screen can hand over a clean-up step, such as stopping the microphone. */
export const onLeave = (fn) => { leave = fn; };

export function show(content, helpText) {
  const view = document.getElementById("view");
  view.replaceChildren(...[content].flat(Infinity).filter(Boolean));
  view.dataset.help = helpText || "";
  view.classList.remove("enter");
  void view.offsetWidth; // restart the entrance animation
  view.classList.add("enter");
  window.scrollTo(0, 0);
  const title = view.querySelector("h1");
  if (title) { title.tabIndex = -1; title.focus({ preventScroll: true }); }
}
const TABS = [["home", "home", "Today"], ["games", "blocks", "Games"], ["sounds", "map", "Sounds"], ["progress", "chart", "Progress"]];
/** The tab bar (a side bar on a laptop). Hidden during a game, so there is one thing to do at a time. */
function drawTabs(name) {
  const nav = document.getElementById("tabs");
  const on = TABS.some(([id]) => id === name);
  nav.hidden = !on;
  document.body.dataset.view = on ? "tabs" : "focus";
  if (on) nav.replaceChildren(...TABS.map(([id, ic, label]) => h("button.tab", { type: "button", "aria-current": id === name ? "page" : null, onclick: () => go(id) }, icon(ic), h("span", {}, label))));
}

export async function go(name, params, replace = false) {
  visit += 1;
  if (leave) { const fn = leave; leave = null; fn(); }
  closeSheets();
  drawTabs(name);
  history[replace ? "replaceState" : "pushState"]({ name }, "");
  await guarded(() => screens[name](params))();
}
window.addEventListener("popstate", (e) => {
  const name = e.state && e.state.name;
  go(["games", "sounds", "progress", "voice", "people"].includes(name) ? name : "home", undefined, true);
});

// Laptop keys: space starts and stops recording, Enter takes the main step of an open sheet. Escape already closes it.
document.addEventListener("keydown", (e) => {
  if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.target.closest("button,input,textarea,a,select,summary,audio")) return;
  const open = document.querySelector("dialog.sheet[open]");
  const aim = e.key === " " && !open ? document.querySelector(".rec:not([hidden])") : e.key === "Enter" && open ? open.querySelector(".btn.primary") : null;
  if (aim) { e.preventDefault(); aim.click(); }
});

export const helpButton = (speak) => h("button.link", {
  type: "button",
  onclick: () => {
    const text = document.getElementById("view").dataset.help;
    sheet("Help", [h("p.lead", {}, text), button("secondary", "play", "Read this aloud", guarded(() => speak(text, "en-IN")))]);
  },
}, icon("help"), "Help");
