// Listen and Repeat, and the check-in: same screen, different feedback.
import { cancelRecording, guide, guideKey, postAudio, preload, recordButton, speakWord, stopSpeaking } from "./audio.js";
import { api, button, fmt, getJSON, go, guarded, h, helpButton, icon, langCfg, native, notice, onLeave, query, screen, sheet, show, state } from "./core.js";

const WORDS_PER_SESSION = { 3: 4, 5: 6, 10: 10 };
const HELP = {
  practice: "Tap Listen to hear the word. Tap the round button and say it. You will see which sounds were clear. You can skip a word or rest at any time.",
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
    const state3 = letters ? (g.ok ? "ok" : "off") : "plain";
    return h(`div.letter.${state3}`, {}, native("span.sym", g.text, word.lang),
      h("span.snd", {}, fmt(g.phonemes.join(" "))),
      letters && h("span.mark", {}, icon(g.ok ? "check" : "info"), g.ok ? "clear" : g.problem.status === "missing" ? "missing" : "different"));
  }));
}

export function wordCard(word, letters) {
  return h("section.word-card", {}, h("div.emoji", { "aria-hidden": "true" }, word.emoji), native("p.word", word.text, word.lang),
    h("p.gloss", {}, word.gloss), letterRow(word, letters));
}

screen("practice", async ({ sound } = {}) => {
  const plan = await getJSON("/api/session?" + query({ n: WORDS_PER_SESSION[state.minutes] || 4, ...(sound ? { sound } : {}) }));
  game = { mode: "practice", session: `practice-${Date.now()}`, queue: plan.items, at: 0, clear: 0, tried: 0, skipped: [], misses: 0,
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
  const heading = game.mode === "checkin" ? "Check-in" : "Listen and Repeat";
  show([
    h("header.bar", {}, button("link", "close", "Rest", () => go("home")),
      h("span.step", {}, game.step || `${game.at + 1} of ${game.queue.length}`), helpButton(guide)),
    h("h1.small-title", {}, heading), h("p.note", {}, game.note),
    wordCard(w),
    h("div.actions", {}, button("secondary", "play", "Listen", guarded(() => speakWord(w, w.pace || 1))),
      button("secondary", "play", "Slowly", guarded(() => speakWord(w, 0.65)))),
    recorder(),
    h("div.center", {}, button("link", "next", "Skip this word", guarded(skip))),
  ], HELP[game.mode]);
  onLeave(() => { cancelRecording(); stopSpeaking(); });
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
  if (game.mode === "checkin") return thanks();
  result(w, res);
}

async function advance() {
  if (game.mode === "checkin") return nextCheckinWord();
  if (game.at + 1 >= game.queue.length) return go("done", { clear: game.clear, tried: game.tried }, true);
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
  outcome("We could not hear that clearly", h("p.lead", {}, "This does not count. Move a little closer and try again, or skip the word."),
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

function result(w, res) {
  const headline = res.perfect ? langCfg().ui.great : langCfg().ui.try_again;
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

screen("done", ({ clear, tried }) => {
  show([h("div.done", {}, h("div.tick", {}, icon("check")), h("h1", {}, "Well done"),
    h("p.lead", {}, tried ? `${clear} of ${tried} words were clear today.` : "You showed up today. That counts."),
    h("p.lead", {}, "Every session counts. Rest days are fine.")),
  h("div.actions.stack", {}, button("primary", null, "Back to Today", () => go("home")),
    button("secondary", "chart", "See my progress", () => go("progress")))], "Your session is finished. Go back to Today, or look at your progress.");
  guideKey("rest");
});
