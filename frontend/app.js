"use strict";

const $ = (id) => document.getElementById(id);
const fmt = (sym) => (sym || "").replace(/ː/g, ":"); // length mark renders poorly in some fonts

/** Each device gets its own random id, so people do not share one profile. */
function deviceUser() {
  let id = localStorage.getItem("sh_user");
  if (!id) {
    id = [...crypto.getRandomValues(new Uint8Array(12))].map((b) => b.toString(16).padStart(2, "0")).join("");
    localStorage.setItem("sh_user", id);
  }
  return id;
}

const state = {
  cfg: null,
  lang: localStorage.getItem("sh_lang") || "hi-IN",
  minutes: Number(localStorage.getItem("sh_minutes")) || 3,
  voiceFirst: localStorage.getItem("sh_voice") === "1",
  user: deviceUser(),
  reportLang: "Hindi",
  mode: "practice", // or "checkin"
  session: "",
  skipped: [],
  profile: null,
  queue: [],
  idx: 0,
  misses: 0,
  results: [],
  recorder: null,
  stream: null,
  audioCache: new Map(),
};
const WORDS_PER_SESSION = { 3: 4, 5: 6, 10: 10 };
const REPORT_LANGS = ["English", "Hindi", "Tamil"];

function show(name) {
  for (const el of document.querySelectorAll(".screen")) el.hidden = el.id !== "screen-" + name;
  window.scrollTo(0, 0);
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (_) {}
    throw new Error(msg);
  }
  return r;
}

function chips(container, items, selected, onPick) {
  container.textContent = "";
  for (const it of items) {
    const b = document.createElement("button");
    b.className = "chip";
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(it.value === selected));
    b.textContent = it.label;
    b.onclick = () => onPick(it.value);
    container.appendChild(b);
  }
}

// ------------------------------------------------------------ audio
async function speak(text, lang, pace = 1.0) {
  const key = `${lang}|${pace}|${text}`;
  let url = state.audioCache.get(key);
  if (!url) {
    const r = await api("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang, pace }),
    });
    url = URL.createObjectURL(await r.blob());
    state.audioCache.set(key, url);
  }
  const a = new Audio(url);
  await a.play().catch(() => {});
  return new Promise((res) => { a.onended = res; a.onerror = res; setTimeout(res, 8000); });
}

function langCfg() { return state.cfg.languages.find((l) => l.code === state.lang); }
function langUI() { return langCfg().ui; }
function query(extra) { return new URLSearchParams({ user: state.user, lang: state.lang, ...extra }); }

async function guide(textKey) {
  if (!state.voiceFirst) return;
  try { await speak(langUI()[textKey], state.lang); } catch (_) {}
}

async function startRecording() {
  state.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
  const chunks = [];
  const rec = new MediaRecorder(state.stream, type ? { mimeType: type } : undefined);
  rec.ondataavailable = (e) => chunks.push(e.data);
  const done = new Promise((res) => (rec.onstop = () => res(new Blob(chunks, { type: rec.mimeType }))));
  rec.start();
  state.recorder = { rec, done };
  state.recTimeout = setTimeout(() => $("btn-record").click(), 8000); // keep clips short (Sarvam REST limit is 30 s)
}

async function stopRecording() {
  clearTimeout(state.recTimeout);
  const { rec, done } = state.recorder;
  if (rec.state !== "inactive") rec.stop();
  const blob = await done;
  state.stream.getTracks().forEach((t) => t.stop());
  state.recorder = null;
  return blob;
}

// ------------------------------------------------------------ home
function renderHome() {
  chips($("lang-chips"), state.cfg.languages.map((l) => ({ value: l.code, label: l.native })), state.lang, (v) => {
    state.lang = v; localStorage.setItem("sh_lang", v); renderHome();
  });
  chips($("len-chips"), [3, 5, 10].map((m) => ({ value: m, label: `${m} min` })), state.minutes, (v) => {
    state.minutes = v; localStorage.setItem("sh_minutes", v); renderHome();
  });
  $("voice-first").checked = state.voiceFirst;
  $("demo-banner").hidden = !state.cfg.mock;
  $("demo-actions").hidden = !state.cfg.mock;
  renderPath();
  loadProfile().then(renderPath).catch(() => {}); // the path still works without a profile
}

async function loadProfile() {
  const lang = state.lang;
  const p = await (await api("/api/profile?" + query())).json();
  if (lang === state.lang) state.profile = { ...p, lang };
}

/** The check-in leads until it is done; after that, practice does. */
function renderPath() {
  const known = state.profile && state.profile.lang === state.lang;
  const done = Boolean(known && state.profile.checked_in);
  const lead = langCfg().checkin && !done;
  $("start-checkin").hidden = !langCfg().checkin;
  $("start-checkin").classList.toggle("primary", lead);
  $("start-repeat").classList.toggle("primary", !lead);
  $("checkin-sub").textContent = done ? "Do it again to refresh your plan" : "About 5 minutes. Finds which sounds to practise";
  $("repeat-sub").textContent = done ? "Words picked for your sounds" : "Hear a word, say it, see each sound";
}

// ------------------------------------------------------------ session
function newSession(mode) {
  state.mode = mode;
  state.session = `${mode}-${Date.now()}`;
  state.skipped = [];
  state.results = [];
  state.queue = [];
  state.idx = 0;
}

async function startSession() {
  newSession("practice");
  const n = WORDS_PER_SESSION[state.minutes] || 4;
  const plan = await (await api("/api/session?" + query({ n }))).json();
  state.queue = plan.items;
  $("game-note").textContent = plan.focus.length ? "Today: " + plan.focus.join(", ") : "";
  show("game");
  await loadWord();
}

async function startCheckin() {
  newSession("checkin");
  $("game-note").textContent = "Say each word once, the way you normally do.";
  await nextCheckinWord();
}

/** The server picks each word from the answers so far. */
async function nextCheckinWord() {
  const r = await (await api("/api/checkin/next?" + query({ session: state.session, skip: state.skipped.join(",") }))).json();
  if (!r.word) return openProfile();
  state.queue = [r.word];
  state.idx = 0;
  show("game");
  await loadWord();
  $("step").textContent = `Word ${r.step}, up to ${r.most}`;
}

async function loadWord() {
  const w = currentWord();
  state.misses = 0;
  if (state.mode === "practice") $("step").textContent = `${state.idx + 1} of ${state.queue.length}`;
  $("w-emoji").textContent = w.emoji;
  $("w-text").textContent = w.text;
  $("w-gloss").textContent = w.gloss;
  $("feedback").hidden = true;
  $("btn-record").disabled = false;
  await guide("listen");
  // Not awaited in the check-in, so the word counter is right while the word plays.
  const spoken = speak(w.text, state.lang, w.pace || 1.0).catch(() => {});
  if (state.mode === "checkin") return;
  await spoken;
  await guide("your_turn");
}

function currentWord() { return state.queue[state.idx]; }

async function submitAttempt(blob, mock) {
  const w = currentWord();
  const fd = new FormData();
  fd.append("word_id", w.id);
  fd.append("lang", state.lang);
  fd.append("user", state.user);
  fd.append("cue_level", String(state.misses));
  fd.append("mock", mock || "right");
  fd.append("session", state.session);
  fd.append("kind", state.mode);
  if (blob) fd.append("audio", blob, "attempt." + (blob.type.includes("mp4") ? "mp4" : "webm"));
  const res = await (await api("/api/attempt", { method: "POST", body: fd })).json();
  if (!res.usable) return showNotHeard();
  if (state.mode === "checkin") return showCheckinThanks();
  showFeedback(res);
}

function feedbackPanel(headline, hint, canRetry) {
  $("fb-headline").textContent = headline;
  $("fb-hint").textContent = hint;
  $("fb-sounds").textContent = "";
  $("btn-again").hidden = !canRetry;
  $("feedback").hidden = false;
}

/** Noise, silence or another word: ask again, and never count it as a mistake. */
function showNotHeard() {
  feedbackPanel("We could not hear that clearly.", "This does not count. Move a little closer and try again, or go to the next word.", true);
}

/** The check-in never says right or wrong: it is not a test to pass. */
function showCheckinThanks() {
  $("btn-record").disabled = true;
  feedbackPanel("Thank you.", "", false);
}

function soundChip(s) {
  const d = document.createElement("div");
  const ok = s.status === "ok";
  d.className = "sound " + (ok ? "ok" : "bad");
  const sym = document.createElement("span");
  sym.className = "sym";
  sym.textContent = fmt(s.expected || s.heard);
  const tag = document.createElement("span");
  tag.className = "tag2";
  if (ok) tag.textContent = "✓ clear";
  else if (s.status === "swapped") tag.textContent = `≠ heard ${fmt(s.heard)}`;
  else if (s.status === "missing") tag.textContent = "✗ missing";
  else tag.textContent = `+ extra ${fmt(s.heard)}`;
  d.append(sym, tag);
  return d;
}

async function showFeedback(res) {
  const fb = $("feedback");
  fb.hidden = false;
  const box = $("fb-sounds");
  box.textContent = "";
  res.sounds.forEach((s) => box.appendChild(soundChip(s)));
  const hint = $("fb-hint");
  if (res.perfect) {
    $("fb-headline").textContent = langUI().great;
    hint.textContent = "";
    $("btn-again").hidden = true;
    state.results.push({ word: currentWord(), accuracy: res.accuracy, perfect: true });
    await guide("great");
  } else {
    state.misses += 1;
    $("fb-headline").textContent = langUI().try_again;
    $("btn-again").hidden = false;
    const p = res.first_problem;
    // hint ladder: 1) what to change  2) slow model + first sound  3) move on gently
    if (state.misses === 1 && p) {
      hint.textContent = p.hint || "Listen once more, then try again.";
    } else if (state.misses === 2) {
      hint.textContent = p ? `Focus on the sound ${fmt(p.expected)}. Listen to it slowly.` : "Listen slowly, then try again.";
      speak(currentWord().text, state.lang, 0.7).catch(() => {});
    } else {
      hint.textContent = "That one is tricky. We will come back to it another day.";
      $("btn-again").hidden = true;
      state.results.push({ word: currentWord(), accuracy: res.accuracy, perfect: false });
    }
    await guide("try_again");
  }
}

async function nextWord() {
  if (state.mode === "checkin") {
    if (!$("btn-again").hidden) state.skipped.push(currentWord().id); // moved on without a usable try
    return nextCheckinWord();
  }
  if (state.idx + 1 >= state.queue.length) return finishSession();
  state.idx += 1;
  await loadWord();
}

/** Run an action from a button, and say so if it fails. */
function guarded(action) {
  return () => action().catch((e) => {
    show("game");
    feedbackPanel("Something went wrong.", String(e.message || e), false);
  });
}

function finishSession() {
  const done = state.results.length;
  const good = state.results.filter((r) => r.perfect).length;
  $("done-text").textContent = `${good} of ${done} words clear today. Every session counts. Rest days never break your progress.`;
  show("done");
  guide("rest");
}

// ------------------------------------------------------------ profile
const STATUS = {
  step_back: { text: "▼ Needs work, starting easier", weak: true },
  needs_work: { text: "▼ Needs work", weak: true },
  improving: { text: "▲ Going well, keep practising" },
  clear: { text: "✓ Clear in your last two sessions" },
  unknown: { text: "… Not enough tries yet" },
};
const ADVICE = {
  very_low: "Many sounds were hard to recognise. This may be the recording, but it is worth talking to a speech therapist.",
  sudden_drop: "Your last session was much lower than usual. If your speech has changed suddenly, please contact a doctor or speech therapist soon.",
};

async function openProfile() {
  await loadProfile();
  const p = state.profile;
  $("profile-advice").hidden = !p.advice;
  $("profile-advice").textContent = ADVICE[p.advice] || "";
  const box = $("profile-patterns");
  box.textContent = "";
  for (const x of p.patterns) {
    if (!x.n) continue;
    box.appendChild(barItem(x.label, x.example, x, x.uncertain ? "We cannot hear this difference reliably yet, so treat it as a rough guess." : ""));
  }
  const sounds = $("profile-sounds");
  sounds.textContent = "";
  for (const x of p.sounds.filter((q) => q.n >= 3).slice(0, 6)) {
    const heard = x.heard_letter && STATUS[x.status].weak ? `Often heard as ${fmt(x.heard_letter)}.` : "";
    sounds.appendChild(barItem(fmt(x.letter), `${x.n} tries`, x, heard));
  }
  if (!box.children.length) box.innerHTML = '<p class="empty">Nothing here yet. Do the check-in or a practice session first.</p>';
  if (!sounds.children.length) sounds.innerHTML = '<p class="empty">Each sound appears after 3 tries.</p>';
  show("profile");
}

function barItem(label, detail, x, note) {
  const item = document.createElement("div");
  item.className = "bar-item";
  const name = document.createElement("p");
  name.className = "bar-label";
  const small = document.createElement("small");
  small.textContent = "  " + detail;
  name.append(label, small);
  const row = barRow(x.accuracy);
  row.classList.add("wide");
  const st = document.createElement("p");
  st.className = "status" + (STATUS[x.status].weak && !x.uncertain ? " weak" : "");
  st.textContent = STATUS[x.status].text + (note ? ". " + note : "");
  item.append(name, row, st);
  return item;
}

function barRow(accuracy) {
  const row = document.createElement("div");
  row.className = "bar-row";
  const track = document.createElement("div"); track.className = "bar-track";
  const fill = document.createElement("div"); fill.className = "bar-fill"; fill.style.width = Math.round(accuracy * 100) + "%";
  track.appendChild(fill);
  const pct = document.createElement("span"); pct.textContent = Math.round(accuracy * 100) + "%";
  row.append(track, pct);
  return row;
}

// ------------------------------------------------------------ progress
async function openProgress() {
  show("progress");
  const p = await (await api(`/api/progress?user=${encodeURIComponent(state.user)}&lang=${encodeURIComponent(state.lang)}`)).json();
  renderDaily(p.daily);
  renderSounds(p.sounds);
  chips($("report-lang-chips"), REPORT_LANGS.map((l) => ({ value: l, label: l })), state.reportLang, (v) => {
    state.reportLang = v; openProgress();
  });
}

function renderDaily(days) {
  const el = $("chart-daily");
  el.textContent = "";
  if (!days.length) { el.innerHTML = '<p class="empty">No practice yet. Your first session will show up here.</p>'; return; }
  const W = 360, H = 160, pad = 24;
  const x = (i) => (days.length === 1 ? W / 2 : pad + (i * (W - 2 * pad)) / (days.length - 1));
  const y = (v) => H - pad - v * (H - 2 * pad);
  const pts = days.map((d, i) => `${x(i)},${y(d.accuracy)}`).join(" ");
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Line chart of daily speech accuracy: " + days.map((d) => `${d.day} ${Math.round(d.accuracy * 100)} percent`).join(", "));
  for (const g of [0, 0.5, 1]) {
    const l = document.createElementNS(ns, "line");
    l.setAttribute("x1", pad); l.setAttribute("x2", W - pad);
    l.setAttribute("y1", y(g)); l.setAttribute("y2", y(g));
    l.setAttribute("stroke", "#D8E3E2");
    svg.appendChild(l);
    const t = document.createElementNS(ns, "text");
    t.setAttribute("x", 2); t.setAttribute("y", y(g) + 4);
    t.setAttribute("font-size", "11"); t.setAttribute("fill", "#4A5B5E");
    t.textContent = Math.round(g * 100) + "%";
    svg.appendChild(t);
  }
  const line = document.createElementNS(ns, "polyline");
  line.setAttribute("points", pts); line.setAttribute("fill", "none");
  line.setAttribute("stroke", "#0B7A72"); line.setAttribute("stroke-width", "4");
  line.setAttribute("stroke-linecap", "round"); line.setAttribute("stroke-linejoin", "round");
  svg.appendChild(line);
  days.forEach((d, i) => {
    const c = document.createElementNS(ns, "circle");
    c.setAttribute("cx", x(i)); c.setAttribute("cy", y(d.accuracy)); c.setAttribute("r", "5"); c.setAttribute("fill", "#0B7A72");
    svg.appendChild(c);
  });
  el.appendChild(svg);
}

function renderSounds(sounds) {
  const el = $("chart-sounds");
  el.textContent = "";
  if (!sounds.length) { el.innerHTML = '<p class="empty">Sound-by-sound accuracy appears after a few attempts.</p>'; return; }
  for (const s of sounds.slice(0, 6)) {
    const row = barRow(s.accuracy);
    const sym = document.createElement("span"); sym.textContent = fmt(s.sound); sym.style.fontWeight = "700";
    row.prepend(sym);
    el.appendChild(row);
  }
}

// ------------------------------------------------------------ wiring
async function init() {
  state.cfg = await (await api("/api/config")).json();
  renderHome();
  show("home");

  $("voice-first").onchange = (e) => { state.voiceFirst = e.target.checked; localStorage.setItem("sh_voice", e.target.checked ? "1" : "0"); };
  $("start-repeat").onclick = guarded(startSession);
  $("start-checkin").onclick = guarded(startCheckin);
  $("open-profile").onclick = guarded(openProfile);
  $("profile-start").onclick = guarded(startSession);
  $("profile-back").onclick = () => { renderHome(); show("home"); };
  $("rest").onclick = () => { renderHome(); show("home"); };
  $("done-home").onclick = () => { renderHome(); show("home"); };
  $("done-progress").onclick = openProgress;
  $("open-progress").onclick = openProgress;
  $("progress-back").onclick = () => { renderHome(); show("home"); };
  $("btn-listen").onclick = () => speak(currentWord().text, state.lang).catch(() => {});
  $("btn-next").onclick = guarded(nextWord);
  $("btn-again").onclick = () => { $("feedback").hidden = true; };
  $("sim-right").onclick = guarded(() => submitAttempt(null, "right"));
  $("sim-wrong").onclick = guarded(() => submitAttempt(null, "wrong"));

  $("btn-record").onclick = async () => {
    const btn = $("btn-record");
    try {
      if (!state.recorder) {
        await startRecording();
        btn.textContent = "Stop";
        btn.classList.add("recording");
      } else {
        btn.disabled = true;
        const blob = await stopRecording();
        btn.textContent = "Say it";
        btn.classList.remove("recording");
        btn.disabled = false; // the check-in turns it off again after a usable try
        await submitAttempt(blob);
      }
    } catch (e) {
      btn.disabled = false;
      btn.textContent = "Say it";
      btn.classList.remove("recording");
      const mic = !navigator.mediaDevices || e instanceof DOMException;
      feedbackPanel(mic ? "We could not use the microphone." : "Something went wrong.",
        navigator.mediaDevices ? String(e.message || e) : "The microphone needs a secure (https) link, or localhost.", true);
    }
  };

  $("make-report").onclick = async () => {
    $("report-text").textContent = "Writing…";
    try {
      const r = await (await api("/api/report", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user: state.user, lang: state.lang, report_language: state.reportLang }),
      })).json();
      $("report-text").textContent = r.text;
    } catch (e) { $("report-text").textContent = "Could not write the summary: " + e.message; }
  };
}

init().catch((e) => { document.body.textContent = "Could not start: " + e.message; });
