// Start-up, onboarding, Today, settings and family voice.
import { cancelRecording, guide, postAudio, recordButton, speak, stopSpeaking, toWav } from "./audio.js";
import { api, button, choices, closeSheets, forgetDevice, getJSON, go, guarded, h, helpButton, icon, langCfg, mascot, native, notice, onLeave, onboarded, pct, query, save, screen, setOnboarded, sendJSON, sheet, show, showBanner, state, useAccount } from "./core.js";
import "./game.js";
import "./extras.js";
import "./games.js";
import { request } from "./people.js";
import "./results.js";

function applyLook() {
  document.documentElement.dataset.size = state.size;
  document.documentElement.dataset.contrast = state.contrast ? "high" : "normal";
}

// ------------------------------------------------------------ first run
const pickLanguage = (then) => choices("Language", state.cfg.languages.map((l) => ({ value: l.code, label: l.native, lang: l.code, tag: l.early && "beta" })), state.lang,
  (v) => { save("lang", v); save("familyVoice", ""); then(); });

screen("welcome", () => step(1));
function step(n) {
  const dots = h("p.step", {}, `Step ${n} of 3`);
  const finish = (next) => { setOnboarded(); go(next, undefined, true); };
  const pages = {
    1: [h("h1", {}, "Which language do you want to practise?"), pickLanguage(() => step(1)), button("primary", "next", "Continue", () => step(2)),
      !state.account && h("p", {}, "Been here before? ", h("a", { href: "/login" }, "Log in"))],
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
const STEP = {
  listen: { icon: "ear", title: "Listen", sub: "Hear a word and pick it", open: (unit) => go("pick", { unit }) },
  words: { icon: "mic", title: "Words", sub: "Say words with this sound", open: (unit) => go("practice", { unit, step: "words" }) },
  sentences: { icon: "text", title: "Sentences", sub: "Use it in a sentence", open: (unit) => go("sentences", { unit }) },
  check: { icon: "check", title: "Short re-check", sub: "See how it sounds now", open: (unit) => go("practice", { unit, step: "check" }) },
};
const STATE = { done: "Done", next: "Up next", later: "Skip ahead" };

/** One sound pattern with its ladder of short lessons. Everything can be opened: "later" is only a suggestion. */
function unitCard(u, open) {
  return h("details.unit", { open }, h("summary", {}, h("span.unit-title", {}, h("strong", {}, u.label), " ", native("small", u.example)), h("span.level", {}, `Level ${u.level} of 5`)),
    u.uncertain && h("p.small", {}, "Good to practise, but we cannot hear this difference reliably, so we do not judge it."),
    h("ol.steps", {}, u.steps.map((s) => h(`li.${s.state}`, {}, h("button.stepbtn", { type: "button", onclick: () => STEP[s.id].open(u.id) },
      h("span.node", {}, icon(s.state === "done" ? "check" : STEP[s.id].icon)), h("span", {}, h("span.tile-title", {}, STEP[s.id].title), h("small", {}, STEP[s.id].sub)), h("span.state", {}, STATE[s.state]))))));
}

/** Today's minutes against the goal the person chose. Falling short is never mentioned. */
function goalRing(seconds) {
  const minutes = Math.floor(seconds / 60), part = Math.min(1, seconds / 60 / state.minutes);
  return h("div.goal", {}, h("span.ring", { style: `--part:${part}`, "aria-hidden": "true" }, part >= 1 ? icon("check") : String(minutes)),
    h("span", {}, h("strong", {}, part >= 1 ? "Today's goal is done" : `${minutes} of ${state.minutes} minutes today`), h("small", {}, "You choose the goal in Settings")));
}

function howPointsWork() {
  sheet("Points and levels", [h("p.lead", {}, "You get 5 points for every try and 20 for a finished lesson. It does not matter if a try was clear or not."),
    h("p.lead", {}, "A level goes up when you finish 2 lessons, then 5 lessons. It also goes up when the sound is clear 7 times out of 10, then 8 out of 10, with enough tries to be sure."),
    h("p.lead", {}, "Nothing is ever taken away for resting.")]);
}

screen("home", async () => {
  state.sample = false;
  const p = await getJSON("/api/path?" + query());
  const hour = new Date().getHours();
  const hello = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const checkin = !p.checked_in;
  const open = p.checkin_open; // stopped part-way: carry on instead of starting over
  const recap = new Date().getDay() === 0 && p.recap; // Sundays only
  show([
    h("header.bar", {}, h("span.brand", {}, h("img", { src: "/icon.svg", alt: "", width: 36, height: 36 }), "SpeechHab"),
      h("span.right", {}, helpButton(guide), h("button.link", { type: "button", onclick: settings }, icon("settings"), "Settings"))),
    h("div.greet", {}, mascot("hello"), h("div", {}, h("h1", {}, hello),
      h("p.lead", {}, checkin ? (open ? "Your check-in is waiting where you stopped." : "Let us find out which sounds to practise.") : p.focus.length ? `Today: ${p.focus.join(", ")}.` : "Today: a relaxed mix."))),
    p.requests.map((r) => request(r, () => go("home", undefined, true))),
    p.plan && h("section.block.card", {}, h("h2", {}, `From ${p.plan.name}`), p.plan.note && h("p.lead", {}, p.plan.note),
      h("p.note", {}, `Aim for ${p.plan.sessions} short sessions this week, if you can.`),
      p.plan.units.length ? h("div.actions", {}, p.units.filter((u) => p.plan.units.includes(u.id)).map((u) => button("secondary", "mic", u.label, () => go("practice", { unit: u.id, step: "words" })))) : null),
    h("div.columns", {}, h("div", {},
      h("button.hero", { type: "button", onclick: () => (checkin ? go("checkin", open) : go("practice")) }, h("span.hero-icon", {}, icon(checkin ? "ear" : "mic")),
        h("span", {}, h("span.hero-title", {}, checkin ? (open ? "Continue check-in" : "Start check-in") : "Start today's session"),
          h("span.hero-sub", {}, checkin ? (open ? "Your answers so far are saved." : "About 5 minutes. No right or wrong.") : `Listen, say it, see each sound. About ${state.minutes} minutes.`)), icon("next")),
      h("div.center", {}, checkin ? button("link", null, "Practise without a check-in", () => go("practice")) : button("link", "again", open ? "Finish the check-in" : "Do the check-in again", () => go("checkin", open))),
      h("section.block.card", {}, goalRing(p.seconds_today), h("p.points", {}, icon("star"), h("strong", {}, `${p.xp} points`), h("button.link", { type: "button", onclick: howPointsWork }, "How points work"))),
      recap && h("section.block.card", {}, h("h2", {}, "Your week"), h("p.lead", {}, `${recap.sessions === 1 ? "1 session" : `${recap.sessions} sessions`}, about ${recap.minutes} min, ${recap.tries} tries.`),
        recap.better && h("p.lead", {}, `${recap.better.label}: ${pct(recap.better.before)} clear at your first check-in, ${pct(recap.better.now)} now.`))),
    h("section.block.path", {}, h("h2", {}, "Your path"), h("p.note", {}, checkin ? "After the check-in, the sounds to work on come first." : "The sounds to work on come first. Open any of them."),
      p.units.map((u, i) => unitCard(u, i === 0)))),
    !state.account && h("p.center", {}, h("a", { href: "/signup" }, "Sign up"), " to keep your results and open them on any device."),
    h("p.center.small", {}, h("a", { href: "/privacy.html" }, "Privacy")),
  ], "This is your page for today. The big button starts the next step. Your path below has short lessons for each sound. Settings has language, daily goal and text size.");
});

// ------------------------------------------------------------ settings
function settings() {
  const body = h("div");
  const remindAt = h("input", { type: "time", id: "remind-at", value: "18:00" });
  const set = (key) => (v) => { save(key, v); applyLook(); draw(); };
  const toggle = (label, sub, key) => h("label.switch", {}, h("input", { type: "checkbox", checked: state[key], onchange: (e) => { save(key, e.target.checked); applyLook(); } }),
    h("span", {}, label, h("small", {}, sub)));
  const draw = () => body.replaceChildren(...[
    h("h3", {}, "Language"), pickLanguage(draw),
    h("h3", {}, "Daily goal"), choices("Daily goal", [3, 5, 10].map((m) => ({ value: m, label: `${m} min` })), state.minutes, set("minutes")),
    h("h3", {}, "Text size"), choices("Text size", [["S", "Small"], ["M", "Medium"], ["L", "Large"]].map(([value, label]) => ({ value, label })), state.size, set("size")),
    toggle("Voice guide", "Prompts are also spoken aloud", "guide"), toggle("High contrast", "Darker text and stronger lines", "contrast"),
    h("h3", {}, "Daily reminder"), h("p.small", {}, "Adds a gentle daily reminder to your phone's own calendar. We send no notifications."),
    h("label.field", { for: "remind-at" }, "Time"), remindAt, button("ghost", null, "Add to my calendar", () => reminder(remindAt.value)),
    installPrompt ? button("ghost", "down", "Install the app", async () => { installPrompt.prompt(); installPrompt = null; draw(); })
      : h("p.small", {}, "To keep SpeechHab on your home screen, open your browser's menu and choose Add to Home Screen."),
    accountPart(),
    h("h3", {}, "Your data"), h("p.small", {}, h("a", { href: "/privacy.html" }, "What we keep, and what we do not")),
    button("ghost", "trash", state.account ? "Delete my account and data" : "Delete all my data", confirmDelete)].flat());
  draw();
  sheet("Settings", body, { onClose: () => go("home", undefined, true) });
}

function accountPart() {
  if (!state.account) return [h("h3", {}, "Account"), h("p.small", {}, "You are practising without an account, so your results stay with this browser."),
    h("div.actions", {}, h("a.btn.secondary", { href: "/signup" }, "Sign up"), h("a.btn.ghost", { href: "/login" }, "Log in"))];
  const { name, email } = state.account;
  return [h("h3", {}, "Account"), h("p", {}, "Logged in as ", h("strong", {}, name || email), name && h("small", {}, ` (${email})`)),
    button("ghost", null, "Log out", guarded(async () => {
      await api("/api/auth/logout", { method: "POST" });
      save("familyVoice", "");
      location.replace("/");
    }))];
}

let installPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installPrompt = e; });

/** A calendar file works on every phone, without asking for notification permission. */
function reminder(time) {
  const at = (time || "18:00").replace(":", "") + "00";
  const day = new Date().toLocaleDateString("en-CA").replaceAll("-", "");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SpeechHab//EN", "BEGIN:VEVENT", `UID:${Date.now()}@speechhab`, `DTSTAMP:${day}T000000Z`, `DTSTART:${day}T${at}`,
    "DURATION:PT10M", "RRULE:FREQ=DAILY", "SUMMARY:A few minutes of SpeechHab, if you feel like it", "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:SpeechHab", "TRIGGER:PT0M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"].join("\r\n");
  const link = h("a", { href: URL.createObjectURL(new Blob([ics], { type: "text/calendar" })), download: "speechhab.ics" });
  link.click();
}

function confirmDelete() {
  closeSheets();
  sheet("Delete all your data?", [h("p.lead", {}, `This removes ${state.account ? "your account, " : ""}your results, notes, summaries and saved family voices. It cannot be undone.`),
    h("div.actions", {}, button("primary", null, "Keep my data", closeSheets),
      button("danger", "trash", "Delete everything", guarded(async () => {
        await api("/api/my-data?" + new URLSearchParams({ user: state.user }), { method: "DELETE" });
        if (state.account) save("familyVoice", ""); // practice done here before logging in is separate, and its key stays
        else forgetDevice();
        location.replace(state.account ? "/" : "/app");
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
  show([h("header.bar", {}, button("link", "back", "Back", () => go("games")), h("span"), helpButton(guide)), h("h1", {}, "Family voice"),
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
  useAccount(state.cfg.account);
  if (!state.cfg.languages.some((l) => l.code === state.lang)) save("lang", state.cfg.languages[0].code);
  state.demo = state.cfg.mock || state.cfg.limited;
  if (state.cfg.mock) showBanner("Demo mode: no Sarvam key is set, so attempts are simulated.");
  else if (state.cfg.limited) showBanner("Today's free practice limit is reached. This is demo mode: attempts are simulated. Your saved results are safe and come back tomorrow.");
  if (new URLSearchParams(location.search).has("sample")) { // "See sample progress" on the front page
    state.sample = true;
    history.replaceState(null, "", "/app");
    await go("progress", undefined, true);
  } else await go(onboarded() ? "home" : "welcome", undefined, true);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
}
start().catch((e) => show([h("h1", {}, "We could not start"), h("p.lead", {}, e.message), button("primary", "again", "Try again", () => location.reload())], ""));
