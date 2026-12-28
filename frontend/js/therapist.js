// The therapist's page: people who said yes, what they practised between sessions, and a plan for the week.
import { button, getJSON, guarded, h, icon, native, sendJSON } from "./core.js";
import { compareList, dailyChart, patternCard, sessionLog } from "./results.js";

const view = document.getElementById("view");
const demo = new URLSearchParams(location.search).has("demo");
let account = null;
/** The login, or this device's own key. Both are separate from the id used for practice. */
function key() {
  if (demo) return "demo";
  if (account) return "me";
  let id = localStorage.getItem("sh_therapist");
  if (!id) {
    id = "t" + [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("sh_therapist", id);
  }
  return id;
}
const q = () => "?" + new URLSearchParams({ therapist: key() });
const draw = (...parts) => { view.replaceChildren(...parts.flat(Infinity).filter(Boolean)); scrollTo(0, 0); const t = view.querySelector("h1"); t.tabIndex = -1; t.focus({ preventScroll: true }); };
const ago = (ts) => { const d = Math.floor((Date.now() / 1000 - ts) / 86400); return d < 1 ? "today" : d === 1 ? "yesterday" : `${d} days ago`; };
const brand = () => h("header.bar", {}, h("a.brand", { href: "/" }, h("img", { src: "/icon.svg", alt: "", width: 36, height: 36 }), "SpeechHab"), h("span.step", {}, "For therapists"));
const demoFlag = () => demo && h("p.banner", {}, "Demo: these three people and their results are made up, and nothing can be saved here. ", h("a", { href: "/therapist" }, "Open the real page"));

async function list() {
  const people = await getJSON("/api/therapist/people" + q());
  const line = (p) => h("li", {}, p.status === "asked" ? h("span", {}, h("strong", {}, p.label), h("small", {}, `${p.language}. Waiting for them to say yes.`))
    : [h("span", {}, h("strong", {}, p.label), h("small", {}, `${p.language}. ${p.last ? `Last practised ${ago(p.last)}` : "No practice yet"}. ${p.this_week} of ${p.target} sessions this week.`)),
      button("secondary", "next", "Open", guarded(() => person(p.id)), { "aria-label": `Open ${p.label}` })]);
  draw(brand(), demoFlag(), h("h1", {}, "People you support"),
    h("p.lead", {}, "A way to see practice between sessions. The results come from an automatic speech recogniser. They are not an assessment."),
    people.length ? h("ul.access", {}, people.map(line)) : h("p.empty", {}, "Nobody yet. Ask the person to open Progress, then Share with someone, and to make a code for you."),
    demo ? null : joinForm(), demo ? null : signedAs());
}

function signedAs() {
  const demoLink = h("a", { href: "/therapist?demo" }, "See the demo");
  if (account) return h("p", {}, "Logged in as ", h("strong", {}, account.name || account.email), ". ", button("link", null, "Log out", guarded(async () => {
    await sendJSON("/api/auth/logout", {});
    location.reload();
  })), " ", demoLink);
  return h("p", {}, "Without an account, this page remembers you on this device only. ", h("a", { href: "/signup?next=/therapist" }, "Sign up"), " or ",
    h("a", { href: "/login?next=/therapist" }, "log in"), " to open it anywhere. ", demoLink);
}

function joinForm() {
  const name = h("input", { type: "text", id: "t-name", maxlength: 60, autocomplete: "name", value: account && account.name });
  const code = h("input", { type: "text", id: "t-code", maxlength: 12, autocomplete: "off", autocapitalize: "characters" });
  const status = h("p.lead", { role: "status" });
  return h("section.block.card", {}, h("h2", {}, "Add a person"), h("label.field", { for: "t-name" }, "Your name, as they will see it"), name,
    h("label.field", { for: "t-code" }, "The code they gave you"), code, status,
    h("div.actions", {}, button("primary", "check", "Ask for access", async () => {
      if (!name.value.trim() || code.value.trim().length < 8) { status.textContent = "Please fill in your name and the 8-letter code."; return; }
      try {
        await sendJSON("/api/therapist/join", { therapist: key(), name: name.value.trim(), code: code.value.trim() });
        await list();
      } catch (e) { status.textContent = e.message; }
    })));
}

async function person(id) {
  const p = await getJSON(`/api/therapist/people/${id}` + q());
  const patterns = p.profile.patterns.filter((x) => x.n);
  draw(brand(), demoFlag(), h("div.no-print", {}, button("link", "back", "Everyone", guarded(list))), h("h1", {}, p.label || "Person"),
    h("p.lead", {}, `${p.progress.attempts} words tried on ${p.progress.daily.length} days.`),
    h("div.columns", {}, h("div", {},
      h("section.block", {}, h("h2", {}, "Then and now"), p.progress.compare.length ? compareList(p.progress.compare) : h("p.empty", {}, "Not enough tries yet to compare.")),
      h("section.block", {}, h("h2", {}, "Clear sounds by day"), dailyChart(p.progress.daily)),
      h("section.block", {}, h("h2", {}, "Sessions"), sessionLog(p.progress.sessions))),
    h("div", {}, h("section.block", {}, h("h2", {}, "Sounds by pattern"), patterns.length ? patterns.map(patternCard) : h("p.empty", {}, "No results yet.")),
      planForm(p), notesForm(p))),
    h("div.actions.no-print", {}, button("secondary", "text", "Save or print", () => print())),
    h("p.small", {}, "The recogniser can miss errors and can flag correct speech. It has not been clinically validated, and percentages from few tries are rough."));
}

/** A form that says when it is saved. In the demo it explains itself instead of failing. */
function saver(label, save) {
  const status = h("p.lead", { role: "status" });
  return [status, h("div.actions.no-print", {}, button("primary", "check", label, async () => {
    if (demo) { status.textContent = "This is the demo, so nothing is saved."; return; }
    try { await save(); status.textContent = "Saved."; } catch (e) { status.textContent = e.message; }
  }))];
}

function planForm(p) {
  const boxes = p.profile.patterns.map((x) => h("label.switch", {}, h("input", { type: "checkbox", value: x.id, checked: p.plan.units.includes(x.id) }), h("span", {}, x.label, " ", native("small", x.example, p.lang))));
  const target = h("input", { type: "number", id: "t-target", min: 1, max: 7, value: p.plan.sessions });
  const note = h("textarea", { id: "t-note", maxlength: 300, rows: 3 }, p.plan.note);
  return h("section.block.card", {}, h("h2", {}, "Plan for the week"), h("p.note", {}, "They see this on their Today page, with your name."), h("fieldset", {}, h("legend.field", {}, "Sounds to focus on, up to three"), boxes),
    h("label.field", { for: "t-target" }, "Sessions a week"), target, h("label.field", { for: "t-note" }, "A note for them"), note,
    saver("Save the plan", () => {
      const units = boxes.map((b) => b.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
      if (units.length > 3) throw new Error("Please choose up to three sounds.");
      return sendJSON(`/api/therapist/people/${p.id}/plan`, { therapist: key(), units, sessions: Math.min(7, Math.max(1, Number(target.value) || 3)), note: note.value });
    }));
}

function notesForm(p) {
  const label = h("input", { type: "text", id: "t-label", maxlength: 60, value: p.label, autocomplete: "off" });
  const text = h("textarea", { id: "t-private", maxlength: 1000, rows: 4 }, p.private);
  return h("section.block.card.no-print", {}, h("h2", {}, "Only for you"), h("p.note", {}, "The person never sees this part."), h("label.field", { for: "t-label" }, "What you call this person"), label,
    h("label.field", { for: "t-private" }, "Your notes"), text,
    saver("Save my notes", () => sendJSON(`/api/therapist/people/${p.id}/notes`, { therapist: key(), label: label.value, private: text.value })));
}

async function start() {
  account = (await getJSON("/api/config")).account;
  await list();
}
start().catch((e) => draw(brand(), h("h1", {}, "We could not open this page"), h("p.lead", {}, icon("info"), " " + e.message)));
