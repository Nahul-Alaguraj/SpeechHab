// The Games tab and the speaking games: Pick and Say, On Air, Say to Build. Every game has a way to play without speaking.
import { cancelRecording, guide, postAudio, preload, recordButton, speak, speakWord, stopSpeaking } from "./audio.js";
import { button, getJSON, go, guarded, h, helpButton, icon, langCfg, mascot, native, onLeave, query, screen, sendJSON, sheet, show, state } from "./core.js";
import { letterRow, notSureText, quietError } from "./game.js";

export const top = (title, step) => [h("header.bar", {}, button("link", "close", "Rest", () => go("home")), h("span.step", {}, step), helpButton(guide)),
  h("h1.small-title", {}, title)];
export const stopAll = () => { cancelRecording(); stopSpeaking(); };

// ------------------------------------------------------------ the tab
screen("games", async () => {
  const tile = (ic, label, sub, target, params) => h("button.tile", { type: "button", onclick: () => go(target, params) },
    icon(ic), h("span.tile-title", {}, label), h("span.small", {}, sub));
  show([h("header.bar", {}, h("span"), helpButton(guide)), h("h1", {}, "Games"), h("p.lead", {}, "Short speaking games with your sounds. Play any of them, in any order."),
    h("section.block", {}, h("h2", {}, "Speak"), h("div.tiles", {},
      tile("mic", "Say It", "Hear a word and say it", "practice"),
      langCfg().pairs && tile("ear", "Pick and Say", "Say the word you heard", "pick"),
      tile("eye", "Name It", "Say what is in the picture", "practice", { pictures: true }),
      tile("radio", "On Air", "You are the radio host", "onair"),
      tile("blocks", "Say to Build", "Build a line word by word", "build"),
      tile("text", "Sentences", "Written for your sounds", "sentences"),
      tile("map", "My tricky sounds", "Only the ones to work on", "practice", { tricky: true }))),
    h("section.block", {}, h("h2", {}, "Listen, or make it yours"), h("div.tiles", {},
      langCfg().pairs && tile("ear", "Which Word?", "Tap the word you heard", "pairs"),
      tile("heart", "Family voice", "Hear someone you love", "voice"))),
  ], "Choose a game. Each one is a few minutes long, and you can rest at any time.");
});

/** Shown once before a game starts: what happens, in a few short steps. */
function intro(title, steps, start) {
  show([...top(title, ""), h("div.center", {}, mascot("hello")), h("ol.howto", {}, steps.map((s) => h("li", {}, s))),
    h("div.actions", {}, button("primary.big", "next", "Start", guarded(start)))], steps.join(" "));
}

// ------------------------------------------------------------ Pick and Say
let round = null;

screen("pick", async ({ unit } = {}) => {
  const rounds = await getJSON("/api/pick?" + query({ n: 5, ...(unit ? { unit } : {}) }));
  preload(rounds.flatMap((r) => r.words));
  round = { rounds, at: 0, right: 0, clear: 0, spoken: 0, unit, session: `pick-${Date.now()}` };
  intro("Pick and Say", ["You see three words and hear one of them.", "Say the word you heard.", "Cannot speak right now? Tap the word."], pickRound);
});

function pickRound() {
  const r = round.rounds[round.at];
  const target = r.words.find((w) => w.id === r.target);
  const play = guarded(() => speakWord(target, 1));
  const send = async (meant, heard = []) =>
    (await sendJSON("/api/pick/meant", { user: state.user, lang: state.lang, session: round.session, target: target.id, meant: meant.id, heard })).json();
  const submit = async (blob, mock = "right") => {
    const res = await postAudio("/api/pick/hear", { user: state.user, lang: state.lang, session: round.session, target: target.id, choices: r.words.map((w) => w.id).join(","), mock }, blob);
    if (!res.usable) return sheet("We could not hear that clearly", h("p.lead", {}, "This does not count. Listen again, then say one of the three words."));
    if (!res.ask) return settled(target, target, res);
    const heard = r.words.find((w) => w.id === res.word);
    const s = sheet("Which word did you say?", [h("p.lead", {}, "We heard ", native("strong", heard.text, heard.lang), ". Tap the word you meant."),
      h("div.actions", {}, [heard, target].map((w) => wordButton(w, guarded(async () => { s.close(); settled(target, w, await send(w, res.heard)); }))))]);
  };
  show([...top("Pick and Say", `${round.at + 1} of ${round.rounds.length}`), h("p.note", {}, "Listen, then say the word you heard."),
    h("div.center", {}, button("primary.big", "play", "Listen", play)),
    h("div.picks.three", {}, r.words.map((w) => h("button.pick", { type: "button", onclick: guarded(async () => { stopSpeaking(); settled(target, w, await send(w)); }) },
      h("span.emoji", { "aria-hidden": "true" }, w.emoji), native("span.word", w.text, w.lang), h("span.gloss", {}, w.gloss)))),
    recordButton({ onBlob: submit, onSimulate: state.demo ? (how) => submit(null, how) : null, onError: quietError(pickRound) }),
  ], "Listen to the word, then say it. If you cannot speak right now, tap the word instead.");
  onLeave(stopAll);
  play();
}

function wordButton(w, onclick) {
  const b = button("secondary", null, w.text, onclick);
  b.lang = w.lang.split("-")[0];
  return b;
}

/** Listening and speaking are told apart: hearing the wrong word is not a speech mistake. */
function settled(target, meant, res) {
  const right = target === meant;
  if (right) round.right += 1;
  if (res.letters) { round.spoken += 1; if (res.perfect) round.clear += 1; }
  const last = round.at + 1 >= round.rounds.length;
  const next = () => { round.at += 1; if (last) return go("done", { summary: `You picked ${round.right} of ${round.rounds.length} words. ${round.spoken ? `${round.clear} of ${round.spoken} spoken words were clear.` : ""}`,
    session: round.session, lesson: round.unit && { unit: round.unit, step: "listen" } }, true); return pickRound(); };
  const s = sheet(right ? "Yes, that was the word" : "It was the other one", [
    h("p.lead", {}, icon(right ? "check" : "info"), " The word was ", native("strong", target.text, target.lang), "."),
    res.letters && [h("h3", {}, "How you said it"), letterRow(meant, res.letters), res.unsure && h("p.lead", {}, notSureText)],
    h("div.actions", {}, [...new Set([target, meant])].map((w) => { const b = button("secondary", "play", w.text, guarded(() => speakWord(w, 1))); b.lang = w.lang.split("-")[0]; return b; })),
    h("div.actions", {}, button("primary", "next", last ? "Finish" : "Next", () => s.close()))], { closeLabel: "Continue", onClose: next });
}

// ------------------------------------------------------------ On Air
screen("onair", async () => {
  const shows = await getJSON("/api/shows?" + query());
  show([...top("On Air", ""), h("div.center", {}, mascot("hello")), h("p.lead", {}, "You are the radio host. Read one short line at a time, clear and steady."),
    h("div.actions.stack", {}, shows.map((s) => button("secondary", "radio", s.title, () => broadcast({ show: s, at: 0, session: `onair-${Date.now()}`, words: 0, heard: 0 })))),
    h("p.small", {}, "Cannot speak right now? Tap Listen and follow the words."),
  ], "Choose a show. You read four short lines. We tell you which words came through and how fast you spoke.");
  onLeave(stopAll);
});

function lineText(text, lang, heard) {
  return native("p.sentence", "", lang).appendChild(h("span", {}, text.split(/\s+/).map((w, i) => {
    const hit = heard && heard[i];
    return h("span.w", {}, h("span", {}, w), hit && h("span.mark", {}, icon(hit.ok ? "check" : "info"), hit.ok ? "heard" : "not clear"));
  }))).parentElement;
}

/** What the microphone level says about this one line. Softer or louder is never called better. */
const steadiness = (blob) => (blob && blob.fades ? "Your voice got softer towards the end of the line." : blob ? "Your voice stayed steady." : "");

function broadcast(run) {
  const line = run.show.lines[run.at];
  const last = run.at + 1 >= run.show.lines.length;
  const card = h("section.word-card.booth", {});
  const light = h("p.light", {}, icon("radio"), "On air");
  const fill = (heard) => card.replaceChildren(light, lineText(line.text, state.lang, heard), ...(line.meaning ? [h("p.gloss", {}, line.meaning)] : []));
  fill();
  const out = h("div", { "aria-live": "polite" });
  const submit = async (blob, mock = "right") => {
    const res = await postAudio("/api/line", { user: state.user, lang: state.lang, session: run.session, line: line.id, kind: "onair", mock }, blob);
    if (!res.usable) { out.replaceChildren(h("p.lead", {}, "We could not hear that clearly. It does not count. Please try again.")); return; }
    fill(res.words);
    run.words += res.words.length;
    run.heard += res.words.filter((w) => w.ok).length;
    out.replaceChildren(...[res.words.every((w) => w.ok) ? "Every word came through." : "Some words were not clear.", steadiness(blob),
      res.pace && `Your pace: ${res.pace} words a minute.` + (res.usual ? ` Your usual pace: ${res.usual}.` : "")].filter(Boolean).map((t) => h("p.lead", {}, t)));
  };
  show([...top(run.show.title, `Line ${run.at + 1} of ${run.show.lines.length}`), card,
    recordButton({ seconds: 15, label: "Tap to go on air", onBlob: submit, onSimulate: state.demo ? (how) => submit(null, how) : null, onError: quietError(() => broadcast(run)) }), out,
    h("div.actions", {}, button("secondary", "play", "Listen", guarded(() => speak(line.text))),
      button("primary", "next", last ? "Finish the show" : "Next line", () => {
        stopAll();
        if (last) return go("done", { summary: run.words ? `${run.heard} of ${run.words} words came through on your show.` : "Your show is finished.", session: run.words && run.session }, true);
        broadcast({ ...run, at: run.at + 1 });
      }))], "Read the line aloud, at your own speed. Then go to the next line. Your pace is only compared with your own usual pace.");
  onLeave(stopAll);
}

// ------------------------------------------------------------ Say to Build
screen("build", async () => {
  const shows = await getJSON("/api/shows?" + query());
  const lines = shows.flatMap((s) => s.lines).filter((l) => l.text.split(/\s+/).length <= 6).slice(0, 3);
  intro("Say to Build", ["A line is split into words.", "Say each word and it drops into place.", "At the end, say the whole line."],
    () => building({ lines, at: 0, word: 0, session: `build-${Date.now()}`, whole: 0 }));
});

function building(run) {
  const line = run.lines[run.at];
  const words = line.text.split(/\s+/);
  const whole = run.word >= words.length;
  const out = h("p.lead", { "aria-live": "polite" });
  const place = () => building({ ...run, word: run.word + 1 });
  const following = () => (run.at + 1 >= run.lines.length
    ? go("done", { summary: `You built ${run.lines.length} lines, word by word.`, session: run.whole && run.session }, true)
    : building({ ...run, at: run.at + 1, word: 0 }));
  const submit = async (blob, mock = "right") => {
    const res = await postAudio("/api/line", { user: state.user, lang: state.lang, session: run.session, line: line.id, kind: "build", mock, ...(whole ? {} : { word: run.word }) }, blob);
    if (!res.usable) { out.textContent = "We could not hear that clearly. Please try again."; return; }
    const ok = res.words.every((w) => w.ok);
    if (!whole) { if (ok) return place(); out.textContent = "Close. Listen, then try once more, or place the word yourself."; return; }
    run.whole += 1;
    out.textContent = ok ? "Every word came through. You built the whole line." : "You built the whole line. Some words were not clear this time.";
  };
  show([...top("Say to Build", `Line ${run.at + 1} of ${run.lines.length}`), h("p.note", {}, whole ? "Now say the whole line." : "Say the word with the line under it."),
    h("section.word-card", {}, native("p.sentence", "", state.lang).appendChild(h("span", {}, words.map((w, i) =>
      h(`span.w.tileword${i < run.word ? ".placed" : i === run.word ? ".key" : ".waiting"}`, {}, h("span", {}, w))))).parentElement, line.meaning && h("p.gloss", {}, line.meaning)),
    recordButton({ seconds: whole ? 12 : 6, onBlob: submit, onSimulate: state.demo ? (how) => submit(null, how) : null, onError: quietError(() => building(run)) }), out,
    h("div.actions", {}, button("secondary", "play", "Listen", guarded(() => speak(whole ? line.text : words[run.word]))),
      whole ? button("primary", "next", run.at + 1 >= run.lines.length ? "Finish" : "Next line", () => { stopAll(); following(); })
        : button("secondary", "next", "Place it for me", () => { stopAll(); place(); }))],
  "Say each word to put it in place. You can also tap Place it for me.");
  onLeave(stopAll);
}
