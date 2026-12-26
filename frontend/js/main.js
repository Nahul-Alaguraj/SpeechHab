// Start-up, onboarding, Today, settings and family voice.
import { cancelRecording, guide, postAudio, recordButton, speak, stopSpeaking, toWav } from "./audio.js";
import { api, button, choices, closeSheets, forgetDevice, getJSON, go, guarded, h, helpButton, icon, langCfg, native, notice, onLeave, onboarded, query, save, screen, setOnboarded, sheet, show, showBanner, state } from "./core.js";
import "./game.js";
import "./extras.js";
import "./results.js";

function applyLook() {
  document.documentElement.dataset.size = state.size;
  document.documentElement.dataset.contrast = state.contrast ? "high" : "normal";
}

// ------------------------------------------------------------ first run
const pickLanguage = (then) => choices("Language", state.cfg.languages.map((l) => ({ value: l.code, label: l.native, lang: l.code })), state.lang,
  (v) => { save("lang", v); save("familyVoice", ""); then(); });

screen("welcome", () => step(1));
function step(n) {
  const dots = h("p.step", {}, `Step ${n} of 3`);
  const finish = (next) => { setOnboarded(); go(next, undefined, true); };
  const pages = {
    1: [h("h1", {}, "Which language do you want to practise?"), pickLanguage(() => step(1)), button("primary", "next", "Continue", () => step(2))],
    2: [h("h1", {}, "Your voice stays private"), h("div.tick", {}, icon("mic")),
      h("p.lead", {}, "We need the microphone to hear you say a word. Your recording goes to Sarvam, a speech service, to be turned into text."),
      h("p.lead", {}, "We do not keep the recording. We only keep which sounds were clear."),
      button("primary", "next", "Continue", () => step(3)), button("link", "back", "Back", () => step(1))],
    3: [h("h1", {}, "Start with a short check-in"), h("p.lead", {}, "You say about 10 to 20 words. It takes about 5 minutes. Then we choose words for you."),
      h("p.lead", {}, "You can rest or skip at any time. This is practice, not a medical test."),
      button("primary", null, "Start check-in", () => finish("checkin")), button("link", null, "Not now", () => finish("home"))],
  };
  show([h("header.bar", {}, dots, h("span"), helpButton(speak)), h("div.onboard", {}, pages[n])],
    "Three short steps before you begin. Nothing here is a test.");
}

// ------------------------------------------------------------ Today
screen("home", async () => {
  state.sample = false;
  const [p, week] = await Promise.all([getJSON("/api/profile?" + query()), getJSON("/api/progress?" + query())]);
  const hour = new Date().getHours();
  const hello = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const checkin = !p.checked_in;
  const open = p.checkin_open; // stopped part-way: carry on instead of starting over
  const tile = (ic, label, sub, target) => h("button.tile", { type: "button", onclick: () => go(target) },
    icon(ic), h("span.tile-title", {}, label), h("span.small", {}, sub));
  show([
    h("header.bar", {}, h("span.brand", {}, h("img", { src: "icon.svg", alt: "", width: 36, height: 36 }), "SpeechHab"),
      h("span.right", {}, helpButton(guide), h("button.link", { type: "button", onclick: settings }, icon("settings"), "Settings"))),
    h("h1", {}, hello),
    h("p.lead", {}, checkin ? (open ? "Your check-in is waiting where you stopped." : "Let us find out which sounds to practise.") : p.focus.length ? `Today: ${p.focus.join(", ")}. About ${state.minutes} minutes.` : `Today: a relaxed mix. About ${state.minutes} minutes.`),
    h("button.hero", { type: "button", onclick: () => (checkin ? go("checkin", open) : go("practice")) }, h("span.hero-icon", {}, icon(checkin ? "ear" : "mic")),
      h("span", {}, h("span.hero-title", {}, checkin ? (open ? "Continue check-in" : "Start check-in") : "Start today's session"),
        h("span.hero-sub", {}, checkin ? (open ? "Your answers so far are saved." : "About 5 minutes. No right or wrong.") : "Listen, say it, see each sound")), icon("next")),
    h("section.block", {}, h("h2", {}, "This week"), h("ol.week", {}, week.week.map((d) => h(`li${d.practised ? ".on" : ""}`, {},
      h("span", {}, new Date(d.day + "T00:00").toLocaleDateString("en-IN", { weekday: "short" })),
      h("span.dot", {}, d.practised ? icon("check") : ""), h("span.sr", {}, d.practised ? "practised" : "rest day")))),
    h("p.small", {}, "Rest days are part of practice.")),
    h("section.block", {}, h("h2", {}, "More"), h("div.tiles", {},
      langCfg().pairs && tile("ear", "Which Word?", "A listening game", "pairs"), tile("text", "Sentences", "With your sounds", "sentences"),
      tile("map", "My sounds", "Your sound map", "sounds"), tile("chart", "Progress", "And family summary", "progress"),
      tile("heart", "Family voice", "Hear someone you love", "voice"))),
    h("div.center", {}, checkin ? button("link", null, "Practise without a check-in", () => go("practice")) : button("link", "again", open ? "Finish the check-in" : "Do the check-in again", () => go("checkin", open))),
    h("p.center.small", {}, h("a", { href: "privacy.html" }, "Privacy")),
  ], "This is your page for today. The big button starts the next step. Settings has language, session length and text size.");
});

// ------------------------------------------------------------ settings
function settings() {
  const body = h("div");
  const set = (key) => (v) => { save(key, v); applyLook(); draw(); };
  const toggle = (label, sub, key) => h("label.switch", {}, h("input", { type: "checkbox", checked: state[key], onchange: (e) => { save(key, e.target.checked); applyLook(); } }),
    h("span", {}, label, h("small", {}, sub)));
  const draw = () => body.replaceChildren(
    h("h3", {}, "Language"), pickLanguage(draw),
    h("h3", {}, "Session length"), choices("Session length", [3, 5, 10].map((m) => ({ value: m, label: `${m} min` })), state.minutes, set("minutes")),
    h("h3", {}, "Text size"), choices("Text size", [["S", "Small"], ["M", "Medium"], ["L", "Large"]].map(([value, label]) => ({ value, label })), state.size, set("size")),
    toggle("Voice guide", "Prompts are also spoken aloud", "guide"), toggle("High contrast", "Darker text and stronger lines", "contrast"),
    h("h3", {}, "Your data"), h("p.small", {}, h("a", { href: "privacy.html" }, "What we keep, and what we do not")),
    button("ghost", "trash", "Delete all my data", confirmDelete));
  draw();
  sheet("Settings", body, { onClose: () => go("home", undefined, true) });
}

function confirmDelete() {
  closeSheets();
  sheet("Delete all your data?", [h("p.lead", {}, "This removes your results, summaries and saved family voices. It cannot be undone."),
    h("div.actions", {}, button("primary", null, "Keep my data", closeSheets),
      button("danger", "trash", "Delete everything", guarded(async () => {
        await api("/api/my-data?" + new URLSearchParams({ user: state.user }), { method: "DELETE" });
        forgetDevice();
        location.replace("/");
      })))]);
}

// ------------------------------------------------------------ family voice
screen("voice", async () => {
  const voices = await getJSON("/api/family-voice?" + new URLSearchParams({ user: state.user }));
  const mine = voices.filter((v) => v.lang === state.lang);
  let clip = null;
  const name = h("input", { type: "text", id: "voice-name", maxlength: 60, autocomplete: "off" });
  const agree = h("input", { type: "checkbox", id: "voice-ok" });
  const status = h("p.lead", { "aria-live": "polite" });
  const player = h("audio", { controls: true, hidden: true });
  const store = button("primary", "check", "Save this voice", guarded(async () => {
    const missing = !clip ? "Please record the voice first." : !name.value.trim() ? "Please write whose voice this is." : !agree.checked ? "The person speaking needs to agree first. Please tick the box." : "";
    if (missing) { status.textContent = missing; return; }
    store.disabled = true;
    status.textContent = "Saving the voice…";
    try {
      const v = await postAudio("/api/family-voice", { name: name.value.trim(), lang: state.lang, user: state.user, consent: "yes" }, clip);
      save("familyVoice", v.voice_id);
      await go("voice", undefined, true);
    } finally { store.disabled = false; status.textContent = ""; }
  }));
  const recorder = recordButton({
    seconds: 15, label: "Tap to record",
    onError: (e) => notice("That did not work", e.message),
    onBlob: async (blob) => {
      const wav = await toWav(blob);
      if (wav.seconds < 8) { status.textContent = "That was a bit short. Please record 10 to 15 seconds."; return; }
      clip = wav.blob;
      player.src = URL.createObjectURL(clip);
      player.hidden = false;
      status.textContent = "Recorded. You can listen, or record again.";
    },
  });
  const option = (id, label, sub) => h("div.voice", {}, h("button.chip", { type: "button", "aria-pressed": String(state.familyVoice === id), onclick: () => { save("familyVoice", id); go("voice", undefined, true); } },
    state.familyVoice === id && icon("check"), label), h("span.small", {}, sub),
  id && button("link", "trash", "Delete", () => removeVoice(id, label)));
  show([h("header.bar", {}, button("link", "back", "Back", () => go("home")), h("span"), helpButton(guide)), h("h1", {}, "Family voice"),
    h("p.lead", {}, "Hear practice words in the voice of someone you know."),
    h("section.block", {}, h("h2", {}, "Voice for practice words"), option("", "Standard voice", "Made by Sarvam"), mine.map((v) => option(v.voice_id, v.name, langCfg().label)),
      mine.length ? h("p.small", {}, "A copied voice can say a sound differently. For learning a new sound, the standard voice is checked.") : null),
    h("section.block", {}, h("h2", {}, "Add a voice"), h("p.note", {}, "1. Ask the person to read this aloud, slowly, for 10 to 15 seconds."),
      native("p.reading", langCfg().ui.read_aloud), recorder, player,
      h("label.field", { for: "voice-name" }, "2. Whose voice is this?"), name,
      h("label.switch", { for: "voice-ok" }, agree, h("span", {}, "3. " + state.cfg.consent_text + ".")), status, store),
  ], "Record a family member reading the text. Then practice words can play in their voice. They must agree first, and you can delete it at any time.");
  onLeave(() => { cancelRecording(); stopSpeaking(); });
});

function removeVoice(id, label) {
  sheet("Delete this voice?", [h("p.lead", {}, `${label} will be removed here and at Sarvam.`), h("div.actions", {}, button("primary", null, "Keep it", closeSheets),
    button("danger", "trash", "Delete", guarded(async () => {
      await api(`/api/family-voice/${encodeURIComponent(id)}?` + new URLSearchParams({ user: state.user }), { method: "DELETE" });
      if (state.familyVoice === id) save("familyVoice", "");
      await go("voice", undefined, true);
    })))]);
}

// ------------------------------------------------------------ start
async function start() {
  applyLook();
  state.cfg = await getJSON("/api/config");
  if (!state.cfg.languages.some((l) => l.code === state.lang)) save("lang", state.cfg.languages[0].code);
  state.demo = state.cfg.mock || state.cfg.limited;
  if (state.cfg.mock) showBanner("Demo mode: no Sarvam key is set, so attempts are simulated.");
  else if (state.cfg.limited) showBanner("Today's free practice limit is reached. This is demo mode: attempts are simulated. Your saved results are safe and come back tomorrow.");
  await go(onboarded() ? "home" : "welcome", undefined, true);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
}
start().catch((e) => show([h("h1", {}, "We could not start"), h("p.lead", {}, e.message), button("primary", "again", "Try again", () => location.reload())], ""));
