// My sounds (the sound map), progress and family summary. The report page reuses the pieces.
import { guide, speak } from "./audio.js";
import { button, choices, fmt, getJSON, go, guarded, h, helpButton, icon, langCfg, native, onboarded, pct, query, screen, sendJSON, sheet, show, state, viewer } from "./core.js";

export const STATUS = {
  clear: { icon: "check", word: "Clear", cls: "s-clear" },
  improving: { icon: "up", word: "Working on it", cls: "s-improving" },
  needs_work: { icon: "down", word: "Needs work", cls: "s-weak" },
  step_back: { icon: "down", word: "Needs work", cls: "s-weak" },
  unsure: { icon: "info", word: "Cannot tell yet", cls: "s-unknown" },
  unknown: { icon: "dots", word: "Not enough tries", cls: "s-unknown" },
};
const ADVICE = {
  very_low: "Many sounds were hard to recognise. This may be the recording, but it is worth talking to a speech therapist.",
  sudden_drop: "Your last session was much lower than usual. If your speech has changed suddenly, please contact a doctor or speech therapist soon.",
};
const UNSURE = "We cannot hear this difference reliably yet, so we do not judge it.";
const tries = (n) => (n === 1 ? "1 try" : `${n} tries`);
const status = (s) => h("span.status", {}, icon(STATUS[s].icon), STATUS[s].word);

const header = (title) => [h("header.bar", {}, h("span"), helpButton(guide)), h("h1", {}, title)];
const sampleFlag = () => state.sample && h("p.banner", {}, "Demo data: these results are made up, to show how the screens look. ",
  h("button.link", { type: "button", onclick: () => { state.sample = false; go(onboarded() ? "progress" : "welcome", undefined, true); } }, onboarded() ? "Show my own results" : "Start for myself"));

// ------------------------------------------------------------ sound map
export function patternCard(p) {
  return h(`article.pattern.${STATUS[p.status].cls}`, {}, h("h3", {}, p.label, " ", native("small", p.example)),
    p.status === "unsure" ? h("p", {}, status("unsure"), ` ${tries(p.n)}`) : p.n ? [h("div.track", {}, h("div.fill", { style: `width:${pct(p.accuracy)}` })), h("p", {}, status(p.status), ` ${pct(p.accuracy)}, ${tries(p.n)}`)] : h("p", {}, status("unknown")),
    p.uncertain && p.n ? h("p.small", {}, UNSURE) : null, p.note && h("p.small", {}, p.note));
}

screen("sounds", async ({ fresh } = {}) => {
  const p = await getJSON("/api/profile?" + query());
  const known = p.patterns.filter((x) => x.n);
  show([...header("My sounds"), sampleFlag(),
    p.advice && h("p.banner", { role: "alert" }, ADVICE[p.advice]),
    fresh && h("p.lead", {}, "Thank you. This is what we heard. Your practice now follows it."),
    h("section.block", {}, h("h2", {}, "In plain words"),
      known.length ? known.map(patternCard) : h("p.empty", {}, "Nothing here yet. Do the check-in or a practice session first.")),
    h("section.block", {}, h("h2", {}, "Sound map"), h("p.note", {}, "Tap a letter to see more."),
      p.chart.map((row) => h("div.map-row", {}, h("h3", {}, row.label), h("div.map", {}, row.cells.map(cell))))),
    h("p.small", {}, "This is a practice guide, not a diagnosis. A noisy room or a regional accent can change the results."),
    !state.sample && h("div.actions", {}, button("primary", null, "Start practice", () => go("practice"))),
  ], "This map shows how clearly each sound came through, and how many times you tried it. Tap a letter to practise it.");
});

function cell(c) {
  const st = STATUS[c.status];
  return h(`button.cell.${st.cls}`, { type: "button", onclick: () => detail(c), "aria-label": `${fmt(c.letter)} ${st.word} ${tries(c.n)}` },
    native("span.sym", fmt(c.letter)), " ", h("span.what", {}, icon(st.icon), st.word), " ", h("span.n", {}, tries(c.n)));
}

function detail(c) {
  const s = sheet("One sound", [
    h("p.detail-letter", {}, native("span", fmt(c.letter)), status(c.status)),
    c.status === "unsure" ? h("p.lead", {}, "You have tried this sound, but we cannot tell how clear it was.") : c.n ? h("p.lead", {}, `${pct(c.accuracy)} clear, from ${tries(c.n)}.`, c.heard_letter ? [" Often heard as ", native("strong", fmt(c.heard_letter)), "."] : "") : h("p.lead", {}, "You have not tried this sound yet."),
    c.n > 0 && c.n < 3 && c.status !== "unsure" && h("p.small", {}, "We need at least 3 tries before saying more."),
    h("p.lead", {}, "Tip: " + c.tip), c.uncertain && h("p.small", {}, UNSURE),
    state.sample ? null : c.practise ? h("div.actions", {}, button("primary", null, "Practise this sound", () => { s.close(); go("practice", { sound: c.sound }); }))
      : h("p.small", {}, "We have no practice words for this sound yet."),
  ]);
}

// ------------------------------------------------------------ progress
export function compareList(rows) {
  return rows.map((c) => h("article.compare", {}, h("h3", {}, c.label),
    h("p", {}, h("strong", {}, `${pct(c.before)} to ${pct(c.now)}`), `, based on ${c.before_n} and ${tries(c.now_n)}`),
    [["First check-in", c.before], ["Now", c.now]].map(([label, v]) => h("div.versus", {}, h("span", {}, label), h("div.track", {}, h("div.fill", { style: `width:${pct(v)}` })))),
    ));
}

const niceDay = (d) => new Date(d + "T00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export function dailyChart(days) {
  if (!days.length) return h("p.empty", {}, "No practice yet. Your first session will show up here.");
  const ns = "http://www.w3.org/2000/svg";
  const W = 360, H = 200, L = 44, R = 12, T = 14, B = 34;
  const add = (parent, tag, attrs, text) => {
    const el = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    if (text) el.textContent = text;
    parent.append(el);
    return el;
  };
  const time = (d) => new Date(d.day + "T00:00").getTime();
  const [from, to] = [time(days[0]), time(days[days.length - 1])];
  // Placed by date, so rest days show as space and not as a drop.
  const x = (d) => (from === to ? (L + W - R) / 2 : L + 8 + ((time(d) - from) / (to - from)) * (W - L - R - 16));
  const y = (v) => H - B - v * (H - T - B);
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("aria-hidden", "true"); // the sentence below says the same
  for (const g of [0, 0.5, 1]) {
    add(svg, "line", { x1: L, x2: W - R, y1: y(g), y2: y(g), class: "grid" });
    add(svg, "text", { x: L - 6, y: y(g) + 4, "text-anchor": "end" }, pct(g));
  }
  add(svg, "polyline", { points: days.map((d) => `${x(d)},${y(d.accuracy)}`).join(" "), class: "line" });
  days.forEach((d) => add(svg, "circle", { cx: x(d), cy: y(d.accuracy), r: 5 }));
  add(svg, "text", { x: L, y: H - 10 }, niceDay(days[0].day));
  if (days.length > 1) add(svg, "text", { x: W - R, y: H - 10, "text-anchor": "end" }, niceDay(days[days.length - 1].day));
  const first = days[0], last = days[days.length - 1];
  const words = days.length === 1 ? `${niceDay(first.day)}: ${pct(first.accuracy)} of sounds were clear.`
    : `Sounds that were clear: ${pct(first.accuracy)} on ${niceDay(first.day)}, ${pct(last.accuracy)} on ${niceDay(last.day)}. ${days.length} days practised.`;
  return h("figure.chart", {}, svg, h("figcaption", {}, words));
}

const KIND = { checkin: "Check-in", practice: "Say It", name: "Name It", check: "Re-check", pick: "Pick and Say", pairs: "Which Word?", onair: "On Air", build: "Say to Build", sentence: "Sentences" };
const FEEL = ["", "very hard", "hard", "okay", "good", "very good"];
export function sessionLog(log) {
  const row = (s) => h("li", {}, h("strong", {}, KIND[s.kind] || "Practice"), ` ${new Date(s.ts * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}, `
    + `${Math.max(1, Math.round(s.seconds / 60))} min, ${tries(s.tries)}` + (s.clear === null ? "" : `, ${pct(s.clear)} clear`),
  s.feel && h("span.small.felt", {}, `Felt ${FEEL[s.feel]}.${s.note ? " " + s.note : ""}`));
  if (!log.length) return h("p.empty", {}, "Your sessions will be listed here.");
  return [h("ul.log", {}, log.slice(0, 5).map(row)), log.length > 5 && h("details", {}, h("summary", {}, "Show older sessions"), h("ul.log", {}, log.slice(5).map(row)))];
}

/** This month, one square per day. Empty days are just days. */
function month(daily) {
  const now = new Date(), days = new Set(daily.map((d) => d.day));
  const key = (n) => `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(n).padStart(2, "0")}`;
  const total = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
  const list = Array.from({ length: total }, (_, i) => i + 1);
  const count = list.filter((n) => days.has(key(n))).length;
  return [h("ol.month", { "aria-hidden": "true" }, list.map((n) => h(`li${days.has(key(n)) ? ".on" : ""}`, {}, String(n)))),
    h("p.small", {}, `${count === 1 ? "1 day" : `${count} days`} practised in ${now.toLocaleDateString("en-IN", { month: "long" })}. Rest days are part of practice.`)];
}

let familyLang = "Hindi";
screen("progress", async () => {
  const [p, path] = await Promise.all([getJSON("/api/progress?" + query()), getJSON("/api/path?" + query())]);
  const summary = h("p.summary", { "aria-live": "polite" }, p.summary || "");
  const picker = h("div");
  const draw = () => picker.replaceChildren(choices("Language of the summary", ["English", "Hindi", "Tamil"].map((v) => ({ value: v, label: v })), familyLang, (v) => { familyLang = v; draw(); }));
  draw();
  const write = guarded(async () => {
    summary.textContent = "Writing…";
    try { summary.textContent = (await (await sendJSON("/api/report", { user: viewer(), lang: state.lang, report_language: familyLang })).json()).text; } catch (e) { summary.textContent = p.summary || ""; throw e; }
  });
  show([...header("Progress"), sampleFlag(),
    !state.sample && !p.attempts && h("section.block.card", {}, h("p.lead", {}, "Want to see how this looks after ten days?"),
      button("secondary", "chart", "Try with sample data", () => { state.sample = true; go("progress", undefined, true); })),
    h("section.block", {}, h("h2", {}, "Then and now"),
      p.compare.length ? compareList(p.compare) : h("p.empty", {}, "After your check-in and a few sessions, you can compare here.")),
    h("section.block", {}, h("h2", {}, "Clear sounds by day"), dailyChart(p.daily)),
    h("section.block", {}, h("h2", {}, "Days practised"), month(p.daily)),
    h("section.block", {}, h("h2", {}, "Your sessions"), sessionLog(p.sessions)),
    h("section.block", {}, h("h2", {}, "Milestones"), h("ul.badges", {}, path.badges.map((b) => h(`li${b.got ? ".got" : ""}`, {}, icon(b.got ? "star" : "dots"), h("span", {}, b.label, h("small", {}, b.got ? "Done" : "Not yet")))))),
    h("section.block", {}, h("h2", {}, "For the family"), h("p.note", {}, "A short summary, written by Sarvam from these results."), picker,
      button("primary", "text", "Write summary", write), summary,
      button("secondary", "play", "Read it aloud", guarded(async () => {
        const code = { English: "en-IN", Hindi: "hi-IN", Tamil: "ta-IN" }[familyLang];
        for (const part of summary.textContent.match(/[^.।!?\n]+[.।!?]*/g) || []) if (part.trim()) await speak(part.trim().replace(/^• /, ""), code);
      }))),
    h("section.block", {}, h("h2", {}, "Share"), h("p.note", {}, "One page for a therapist or the family. You choose who sees it."),
      h("div.actions", {}, h("a.btn.secondary", { href: "/report?" + new URLSearchParams({ lang: state.lang, ...(state.sample ? { sample: "" } : {}) }) }, icon("text"), h("span", {}, "Open or print")),
        !state.sample && button("secondary", "heart", "Share with someone", () => go("people"))),
      h("p.small", {}, h("a.download", { href: "/api/export.csv?" + query(), download: "" }, "Download all tries as a table (CSV)"))),
    !state.sample && p.attempts > 0 && h("div.center", {}, button("link", "chart", "See sample data", () => { state.sample = true; go("progress", undefined, true); })),
    state.sample && h("div.center", {}, button("secondary", "map", "Sample sound map", () => go("sounds"))),
  ], `This shows how your ${langCfg().label} sounds have changed over time. Days without practice are fine.`);
});
