// Listen and Repeat, and the check-in: same screen, different feedback.
import { cancelRecording, guide, guideKey, postAudio, preload, recordButton, speakWord, stopSpeaking } from "./audio.js";
import { api, button, fmt, getJSON, go, guarded, h, helpButton, icon, langCfg, mascot, native, notice, onLeave, query, screen, sendJSON, sheet, show, state } from "./core.js";

const WORDS_PER_SESSION = { 3: 4, 5: 6, 10: 10 };
export const notSureText = "Not sure about this one. We cannot hear this difference reliably, so it does not count for or against you.";
const HELP = {
  practice: "Tap Listen to hear the word. Tap the round button and say it. You will see which sounds were clear. You can skip a word or rest at any time.",
  name: "Look at the picture and say what it is. Tap Hear it if the word does not come. You can skip a picture at any time.",
  check: "Say each word once. We do not show results until the end, so you can just speak.",
  checkin: "Say each word once, the way you normally do. There is no right or wrong here. It helps us choose words for you.",
};
let game = null;

export const quietError = (again) => (e) => {
  if (e.code === "demo") again(); // the banner explains it; the same word comes back in demo mode
  else notice("That did not work", e.message);
};

/** Letters with their sounds underneath. After a try, each letter also says how it went. */
export function letterRow(word, letters) {
  return h("div.letters", {}, (letters || word.graphemes).map((g) => {
    const unsure = letters && !g.ok && g.problem.status === "unsure";
    const state3 = letters ? (g.ok ? "ok" : unsure ? "unsure" : "off") : "plain";
    return h(`div.letter.${state3}`, {}, native("span.sym", g.text, word.lang),
      h("span.snd", {}, fmt(g.phonemes.join(" "))),
      letters && h("span.mark", {}, icon(g.ok ? "check" : "info"), g.ok ? "clear" : unsure ? "not sure" : g.problem.status === "missing" ? "missing" : "different"));
  }));
}

export function wordCard(word, letters) {
  if (game && game.mode === "name") return h("section.word-card.picture", {}, h("div.emoji", { role: "img", "aria-label": word.gloss }, word.emoji), h("p.gloss", {}, "What is this?"));
  return h("section.word-card", {}, h("div.emoji", { "aria-hidden": "true" }, word.emoji), native("p.word", word.text, word.lang),
    h("p.gloss", {}, word.gloss), letterRow(word, letters));
}

/** One screen for four activities: Say It, Name It, a lesson of the path, and its short re-check. */
screen("practice", async ({ sound, unit, step, pictures, tricky } = {}) => {
  const mode = pictures ? "name" : step === "check" ? "check" : "practice";
  const wanted = Object.fromEntries(Object.entries({ sound, unit, pictures, tricky }).filter(([, v]) => v));
  let plan;
  try { plan = await getJSON("/api/session?" + query({ n: WORDS_PER_SESSION[state.minutes] || 4, ...wanted })); } catch (e) { await go("home", undefined, true); throw e; }
  game = { mode, session: `${mode}-${Date.now()}`, lesson: unit && { unit, step }, queue: plan.items, at: 0, clear: 0, tried: 0, skipped: [], misses: 0,
    note: plan.focus.length ? "Today: " + plan.focus.join(", ") : "Today: easy everyday words" };
  preload(plan.items);
  render();
});

/** `resume` is a half-finished check-in from the server: same session, same skipped words. */
screen("checkin", async (resume) => {
  const { session = `checkin-${Date.now()}`, skipped = [] } = resume || {};
  game = { mode: "checkin", session, queue: [], at: 0, skipped: [...skipped], misses: 0,
    note: langCfg().early ? `Say each word once. The ${langCfg().label} check-in is an early version and makes more mistakes.` : "Say each word once, the way you normally do." };
  await nextCheckinWord();
});

async function nextCheckinWord() {
  const r = await getJSON("/api/checkin/next?" + query({ session: game.session, skip: game.skipped.join(",") }));
  if (!r.word) return go("sounds", { fresh: true }, true);
  game.queue = [r.word];
  game.at = 0;
  game.step = `Word ${r.step}, up to ${r.most}`;
  render();
}

const current = () => game.queue[game.at];

function render() {
  const w = current();
  game.misses = 0;
  game.asked = false;
  const heading = { checkin: "Check-in", name: "Name It", check: "Short re-check" }[game.mode] || "Say It";
  const naming = game.mode === "name";
  show([
    h("header.bar", {}, button("link", "close", "Rest", () => go("home")),
      h("span.step", {}, game.step || `${game.at + 1} of ${game.queue.length}`), helpButton(guide)),
    h("h1.small-title", {}, heading), h("p.note", {}, game.note),
    wordCard(w),
    h("div.actions", {}, button("secondary", "play", naming ? "Hear it" : "Listen", guarded(() => speakWord(w, w.pace || 1))),
      !naming && button("secondary", "play", "Slowly", guarded(() => speakWord(w, 0.65)))),
    recorder(),
    h("div.center", {}, button("link", "next", "Skip this word", guarded(skip))),
  ], HELP[game.mode]);
  onLeave(() => { cancelRecording(); stopSpeaking(); });
  if (naming) return;
  (async () => {
    await guideKey("listen");
    if (current() === w) await speakWord(w, w.pace || 1).catch(() => {});
    if (current() === w) await guideKey("your_turn");
  })();
}

function recorder() {
  return recordButton({
    onBlob: (blob) => submit(blob), onSimulate: state.demo ? (how) => submit(null, how) : null, onError: quietError(render),
  });
}

async function submit(blob, mock = "right") {
  const w = current();
  const res = await postAudio("/api/attempt", { word_id: w.id, lang: w.lang, user: state.user, cue_level: game.misses, mock, session: game.session, kind: game.mode }, blob);
  if (!res.usable) return notHeard();
  if (game.mode === "checkin" || game.mode === "check") { game.tried += 1; if (res.perfect) game.clear += 1; return thanks(); }
  result(w, res);
}

async function advance() {
  if (game.mode === "checkin") return nextCheckinWord();
  if (game.at + 1 >= game.queue.length) return go("done", { summary: game.tried ? `${game.clear} of ${game.tried} words were clear today.` : "You showed up today. That counts.",
    session: game.tried && game.session, lesson: game.lesson }, true);
  game.at += 1;
  render();
}
async function skip() {
  stopSpeaking();
  if (game.mode === "checkin") game.skipped.push(current().id);
  await advance();
}

/** Sheet with one clear way forward. Closing it any other way means "try again". */
function outcome(title, content, actions) {
  const s = sheet(title, [content, h("div.actions", {}, actions.map(([kind, ic, label, fn]) =>
    button(kind, ic, label, guarded(async () => { s.close(); if (fn) await fn(); }))))], { closeLabel: "Back to the word" });
  return s;
}

/** Noise, silence or another word: ask again, and never count it as a mistake. */
function notHeard() {
  outcome("We could not hear that clearly", h("p.lead", {}, game.mode === "name" ? "We heard a different word, or could not hear you. This does not count. Tap Hear it, or try again." : "This does not count. Move a little closer and try again, or skip the word."),
    [["primary", "again", "Try again"], ["secondary", "next", "Skip", skip]]);
}

/** The check-in never says right or wrong: it is not a test to pass. */
function thanks() {
  const s = outcome("Thank you", h("p.lead", {}, "On to the next one when you are ready."), [["primary", "next", "Next word", advance]]);
  s.box.onclose = () => s.box.remove();
  s.box.addEventListener("cancel", (e) => e.preventDefault()); // this word is done, so there is no going back to it
  s.box.onclick = null;
  s.box.querySelector(".sheet-top .link").remove();
}

/** We do not call a difference we cannot hear a mistake. One more try is offered, never required. */
function notSure(w, res) {
  const again = !game.asked;
  game.asked = true;
  outcome("Your try", [h("p.lead", {}, notSureText), letterRow(w, res.letters),
    h("div.actions", {}, button("secondary", "play", "Hear it again", guarded(() => speakWord(w, 1))), button("secondary", "play", "Slowly", guarded(() => speakWord(w, 0.65))))],
  again ? [["primary", "next", "Next word", advance], ["secondary", "again", "Try once more"]] : [["primary", "next", "Next word", advance]]);
}

function result(w, res) {
  const headline = res.perfect ? langCfg().ui.great : langCfg().ui.try_again;
  if (res.unsure) return notSure(w, res);
  const problem = res.letters.map((g) => g.problem).find(Boolean);
  const hear = h("div.actions", {}, button("secondary", "play", "Hear it again", guarded(() => speakWord(w, 1))),
    button("secondary", "play", "Slowly", guarded(() => speakWord(w, 0.65))));
  const body = [native("p.headline" + (res.perfect ? ".success" : ""), headline), letterRow(w, res.letters)];
  const next = ["primary", "next", "Next word", advance];
  if (res.perfect) {
    game.tried += 1; game.clear += 1;
    outcome("Your try", [...body, hear], [next]);
    return guide(headline);
  }
  game.misses += 1;
  // Hint ladder: 1) what to change  2) a slow model of the same sound  3) move on gently
  let hint = "Listen once more, then try again.";
  if (problem) {
    const heard = problem.heard_letter ? ` We heard ${fmt(problem.heard_letter)}.` : " It was left out.";
    body.push(h("p.this-sound", {}, icon("info"), h("span", {}, "This sound: ", native("strong", fmt(problem.letter)), "." + heard)));
    hint = game.misses === 1 ? problem.tip : "Listen to it slowly, then copy it.";
  } else if (res.sounds.some((s) => s.status === "extra")) hint = "We heard an extra sound. Try the word once more, a little shorter.";
  const last = game.misses >= 3;
  if (last) { hint = "That one is tricky. We will come back to it another day."; game.tried += 1; }
  body.push(h("p.lead", {}, hint));
  outcome("Your try", [...body, hear], last ? [next] : [["primary", "again", "Try again"], ["secondary", "next", "Next word", () => { game.tried += 1; return advance(); }]]);
  if (game.misses === 2) speakWord(w, 0.65).catch(() => {});
  else guide(headline).then(() => guide(hint, "en-IN"));
}

const FEELS = ["Very hard", "Hard", "Okay", "Good", "Very good"];
/** How it felt, in the person's own words. Shown next to the results on Progress. */
function feelings(session) {
  const box = h("section.block.card", {}, h("h2", {}, "How did that feel?"), h("p.note", {}, "Optional. You will see it next to this session."));
  const note = h("input", { type: "text", id: "feel-note", maxlength: 200, autocomplete: "off" });
  const pick = (score) => guarded(async () => {
    await sendJSON("/api/feel", { user: state.user, lang: state.lang, session, score, note: note.value.trim() });
    box.replaceChildren(h("p.lead", { role: "status" }, icon("check"), ` Saved: ${FEELS[score - 1].toLowerCase()}.`));
  });
  box.append(h("label.field", { for: "feel-note" }, "A note, if you like"), note, h("div.chips", { role: "group", "aria-label": "How did that feel?" }, FEELS.map((label, i) => h("button.chip", { type: "button", onclick: pick(i + 1) }, label))));
  return box;
}

screen("done", async ({ summary, session, lesson } = {}) => {
  let bonus = 0;
  if (lesson && session) bonus = (await (await sendJSON("/api/lesson", { user: state.user, lang: state.lang, session, ...lesson })).json()).xp;
  show([h("div.done", {}, mascot("happy"), h("h1", {}, "Well done"),
    h("p.lead", {}, summary || "You showed up today. That counts."),
    bonus ? h("p.xp", {}, icon("star"), `Lesson finished. +${bonus} points for your effort.`) : null,
    h("p.lead", {}, "Every session counts. Rest days are fine.")),
  session ? feelings(session) : null,
  h("div.actions.stack", {}, button("primary", null, "Back to Today", () => go("home")),
    button("secondary", "chart", "See my progress", () => go("progress")))], "Your session is finished. Go back to Today, or look at your progress.");
  guideKey("rest");
});
