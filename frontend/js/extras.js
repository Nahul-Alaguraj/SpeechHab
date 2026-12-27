// Which Word? and practice sentences.
import { guide, postAudio, preload, recordButton, speak, speakWord, stopSpeaking } from "./audio.js";
import { button, getJSON, go, guarded, h, icon, native, onLeave, query, screen, sheet, show, state } from "./core.js";
import { letterRow, quietError } from "./game.js";
import { stopAll, top } from "./games.js";


// ------------------------------------------------------------ Which Word?
let round = null;

screen("pairs", async () => {
  const pairs = await getJSON("/api/pairs?" + query({ n: 5 }));
  preload(pairs.flatMap((p) => p.words));
  round = { pairs, at: 0, right: 0, session: `pairs-${Date.now()}` };
  listen();
});

function listen() {
  const pair = round.pairs[round.at];
  const said = pair.words[Math.random() < 0.5 ? 0 : 1];
  const play = guarded(() => speak(said.text, said.lang, { word: said }));
  const option = (w) => h("button.pick", { type: "button", onclick: () => answer(pair, said, w) },
    h("span.emoji", { "aria-hidden": "true" }, w.emoji), native("span.word", w.text, w.lang), h("span.gloss", {}, w.gloss));
  show([...top("Which Word?", `${round.at + 1} of ${round.pairs.length}`), h("p.note", {}, "Listen, then tap the word you heard."),
    h("div.center", {}, button("primary.big", "play", "Listen", play)), h("div.picks", {}, pair.words.map(option))],
  "You hear one of two words that sound alike. Tap the one you heard. You can listen as often as you like.");
  onLeave(stopAll);
  play();
}

function answer(pair, said, picked) {
  stopSpeaking();
  const right = said === picked;
  if (right) round.right += 1;
  const s = sheet(right ? "Yes, that was it" : "It was the other one", [
    h("p.lead", {}, icon(right ? "check" : "info"), " The word was ", native("strong", said.text, said.lang), "."),
    h("div.actions", {}, pair.words.map((w) => { const b = button("secondary", "play", w.text, guarded(() => speakWord(w, 1))); b.lang = w.lang.split("-")[0]; return b; })),
    h("div.actions", {}, button("primary", "mic", "Now say it", () => s.close()))], { closeLabel: "Continue", onClose: () => sayIt(said) });
  guide(right ? "Yes, that was it." : "It was the other one.", "en-IN");
}

function sayIt(w) {
  const out = h("div", { "aria-live": "polite" });
  const submit = async (blob, mock = "right") => {
    const res = await postAudio("/api/attempt", { word_id: w.id, lang: w.lang, user: state.user, mock, session: round.session, kind: "pairs" }, blob);
    out.replaceChildren(...(res.usable ? [h("p.lead", {}, res.perfect ? "That was clear." : "Close. Listen and try again, or go on."), letterRow(w, res.letters)]
      : [h("p.lead", {}, "We could not hear that clearly. It does not count.")]));
  };
  const last = round.at + 1 >= round.pairs.length;
  show([...top("Which Word?", `${round.at + 1} of ${round.pairs.length}`), h("p.note", {}, "Now you say it."),
    h("section.word-card", {}, h("div.emoji", { "aria-hidden": "true" }, w.emoji), native("p.word", w.text, w.lang), h("p.gloss", {}, w.gloss)),
    recordButton({ onBlob: submit, onSimulate: state.demo ? (how) => submit(null, how) : null, onError: quietError(() => sayIt(w)) }), out,
    h("div.actions", {}, button("secondary", "play", "Listen", guarded(() => speakWord(w, 1))),
      button("primary", "next", last ? "Finish" : "Next", () => {
        stopAll();
        if (last) return finished();
        round.at += 1;
        listen();
      }))], "Say the word you just heard. Then go to the next pair.");
}

function finished() {
  show([h("div.done", {}, h("div.tick", {}, icon("check")), h("h1", {}, "Well done"),
    h("p.lead", {}, `You heard ${round.right} of ${round.pairs.length} words correctly.`)),
  h("div.actions.stack", {}, button("primary", null, "Back to Today", () => go("home")), button("secondary", "again", "Play again", () => go("pairs")))],
  "The game is finished. Go back to Today, or play again.");
}

// ------------------------------------------------------------ sentences
const lessonOf = (run) => run.unit && { unit: run.unit, step: "sentences" };
screen("sentences", async ({ unit: chosen } = {}) => {
  show([...top("Sentences", ""), h("p.lead", { role: "status" }, "Sarvam is writing sentences with your sounds. We check each one…")], "");
  onLeave(stopAll);
  let list;
  try { list = await getJSON("/api/sentences?" + query(chosen ? { unit: chosen } : {})); } catch (e) { await go("home", undefined, true); throw e; }
  const run = { session: `sentence-${Date.now()}`, tried: 0, unit: chosen };
  sentence(list, 0, run);
});

function sentence(list, at, run) {
  const s = list[at];
  const words = s.text.split(/\s+/);
  const bare = (w) => w.replace(/[\p{P}\p{S}]/gu, "");
  const line = (heard) => native("p.sentence", "", state.lang).appendChild(h("span", {}, words.map((w, i) => {
    const hit = heard && heard[i];
    const cls = s.practise.includes(bare(w)) ? "w.key" : "w";
    return h("span." + cls, {}, h("span", {}, w), hit && h("span.mark", {}, icon(hit.ok ? "check" : "info"), hit.ok ? "heard" : "not clear"));
  }))).parentElement;
  const card = h("section.word-card", {});
  const fill = (heard) => card.replaceChildren(line(heard), ...[s.roman && h("p.roman", { lang: "en" }, s.roman), s.meaning && h("p.gloss", {}, s.meaning)].filter(Boolean));
  fill();
  const out = h("p.lead", { "aria-live": "polite" });
  const last = at + 1 >= list.length;
  show([...top("Sentences", `${at + 1} of ${list.length}`), h("p.note", {}, "Underlined words have the sounds you are practising."), card,
    h("div.actions", {}, button("secondary", "play", "Listen", guarded(() => speak(s.text))), button("secondary", "play", "Slowly", guarded(() => speak(s.text, state.lang, { pace: 0.7 })))),
    recordButton({
      seconds: 12, onError: quietError(() => go("home")),
      onBlob: async (blob) => {
        const res = await postAudio("/api/line", { user: state.user, lang: state.lang, session: run.session, line: s.id, kind: "sentence" }, blob);
        if (!res.usable) { out.textContent = "We could not hear that clearly. Please try again."; return; }
        fill(res.words);
        run.tried += 1;
        out.textContent = res.words.every((w) => w.ok) ? "Every word came through." : "Some words were not clear. Listen and try again, or go on.";
      },
    }), out,
    h("div.center", {}, button("primary", "next", last ? "Finish" : "Next sentence", () => { stopAll(); if (!last) return sentence(list, at + 1, run); return go("done", { summary: run.tried ? "You practised whole sentences today." : "", session: run.tried && run.session, lesson: lessonOf(run) }, true); }))],
  "Listen to the sentence, then say it. You will see which words came through. Sentences do not change your sound results.");
}
