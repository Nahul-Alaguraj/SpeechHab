// Playing model voices and recording attempts.
import { ApiError, api, button, h, icon, langCfg, sendJSON, state } from "./core.js";

const cache = new Map();
// One player for everything: iPhones only allow sound without a tap on a player that a tap has already started.
const player = new Audio();
const SILENCE = "data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA==";
document.addEventListener("click", () => { player.src = SILENCE; player.play().catch(() => {}); }, { capture: true, once: true });
let turn = 0; // goes up on every play or stop, so a slow download cannot start talking over something newer
let endTurn = () => {};

export function stopSpeaking() {
  turn += 1;
  player.pause();
  endTurn();
}

async function sourceFor(text, lang, word, ownVoice) {
  if (word && word.audio && !ownVoice) return `/audio/${word.id}.wav`;
  const key = `${lang}|${ownVoice}|${state.demo}|${text}`;
  if (!cache.has(key)) {
    const r = await sendJSON("/api/tts", { text, lang, user: state.user, ...(ownVoice ? { voice_id: ownVoice } : {}) });
    cache.set(key, URL.createObjectURL(await r.blob()));
  }
  return cache.get(key);
}

/** Say something. `word` uses its checked recording, or the family voice when one is chosen. */
export async function speak(text, lang = state.lang, { word = null, pace = 1 } = {}) {
  stopSpeaking();
  const mine = turn;
  const url = await sourceFor(text, lang, word, word ? state.familyVoice : "");
  if (mine !== turn) return;
  player.src = url;
  player.playbackRate = pace; // slower without a second paid recording; browsers keep the pitch
  await new Promise((done) => {
    const limit = setTimeout(done, 15000);
    endTurn = () => { clearTimeout(limit); done(); };
    player.onended = player.onerror = endTurn;
    player.play().catch(endTurn); // sound may still be blocked: the Listen button always works
  });
}
export const speakWord = (word, pace) => speak(word.text, word.lang, { word, pace });
/** Spoken prompts, only when the voice guide is on. Never blocks practice if they fail. */
export async function guide(text, lang = state.lang) {
  if (state.guide) await speak(text, lang).catch(() => {});
}
export const guideKey = (key) => guide(langCfg().ui[key]);
export function preload(words) {
  for (const w of words) if (w.audio) fetch(`/audio/${w.id}.wav`).catch(() => {});
}

// ------------------------------------------------------------ recording
let live = null; // the recording in progress, so leaving a screen can stop it

export function cancelRecording() {
  if (live) { live.cancelled = true; live.stop(); }
}

async function record(seconds, onReady, onLevel) {
  if (!navigator.mediaDevices) throw new ApiError("The microphone needs a secure (https) link. Please open the https address.");
  const me = { cancelled: false, stop: () => {} };
  live = me; // set before asking for the microphone, so leaving the screen cancels that too
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    live = null;
    throw new ApiError(e.name === "NotFoundError" ? "We could not find a microphone on this device."
      : "We need the microphone to hear you. Please allow it in your browser settings, then try again.");
  }
  if (me.cancelled) {
    stream.getTracks().forEach((t) => t.stop());
    live = null;
    return null;
  }
  const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
  const rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
  const chunks = [];
  rec.ondataavailable = (e) => chunks.push(e.data);
  const ctx = new AudioContext();
  const meter = ctx.createAnalyser();
  meter.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(meter);
  const data = new Uint8Array(meter.fftSize);
  const levels = []; // how loud the voice was while speaking, kept only to compare the start and end of this clip
  const start = performance.now();
  me.stop = () => rec.state !== "inactive" && rec.stop();
  const tick = () => {
    if (rec.state === "inactive") return;
    meter.getByteTimeDomainData(data);
    const loud = Math.sqrt(data.reduce((s, v) => s + ((v - 128) / 128) ** 2, 0) / data.length);
    const spent = (performance.now() - start) / 1000;
    if (loud > 0.015) levels.push(loud);
    onLevel(Math.min(1, loud * 5), Math.min(1, spent / seconds), Math.max(0, Math.ceil(seconds - spent)));
    if (spent >= seconds) me.stop(); else requestAnimationFrame(tick);
  };
  const finished = new Promise((res) => { rec.onstop = res; });
  rec.start();
  onReady();
  tick();
  // Animation frames pause in a background tab, so keep a plain timer as well.
  const limit = setTimeout(me.stop, seconds * 1000 + 300);
  await finished;
  clearTimeout(limit);
  stream.getTracks().forEach((t) => t.stop());
  ctx.close();
  live = null;
  if (me.cancelled) return null;
  const clip = new Blob(chunks, { type: rec.mimeType });
  const mean = (part) => part.reduce((s, v) => s + v, 0) / part.length;
  const third = Math.floor(levels.length / 3);
  clip.fades = third > 10 && mean(levels.slice(-third)) < 0.5 * mean(levels.slice(0, third));
  return clip;
}

const fileName = (blob) => (blob.type.includes("mp4") ? "clip.mp4" : blob.type.includes("wav") ? "clip.wav" : "clip.webm");
export const appendAudio = (form, blob) => form.append("audio", blob, fileName(blob));

/** The big round button. States: ready, listening, thinking. `onBlob` gets the recording. */
export function recordButton({ seconds = 8, label = "Tap to speak", onBlob, onSimulate, onError }) {
  const text = h("p.rec-label", { "aria-live": "polite" }, label);
  const face = h("span.rec-face", {}, icon("mic"));
  const btn = h("button.rec", { type: "button", "aria-label": label }, face);
  const wrap = h("div.rec-wrap", {}, btn, text);
  const set = (mode, words, iconName) => {
    btn.dataset.mode = mode;
    btn.disabled = mode === "thinking" || mode === "starting";
    btn.setAttribute("aria-label", words);
    text.textContent = words;
    face.replaceChildren(iconName ? icon(iconName) : h("span.dots", {}, h("i"), h("i"), h("i")));
  };
  const ready = () => { btn.style.setProperty("--level", 0); btn.style.setProperty("--time", 0); set("ready", label, "mic"); };
  const run = async (work) => {
    try { set("thinking", "Thinking…"); await work(); } catch (e) { onError(e); } finally { ready(); }
  };
  btn.onclick = async () => {
    if (live) return live.stop();
    stopSpeaking();
    try {
      set("starting", "Getting the microphone ready…"); // locked, so a second tap cannot start a second recording
      let last = -1;
      const blob = await record(seconds, () => set("listening", "Listening… tap when you are done", "stop"), (level, time, left) => {
        btn.style.setProperty("--level", level.toFixed(3));
        btn.style.setProperty("--time", time.toFixed(3));
        if (left !== last && left <= 3) text.textContent = `Listening… ${left} s left`;
        last = left;
      });
      if (!blob) return ready();
      await run(() => onBlob(blob));
    } catch (e) { ready(); onError(e); }
  };
  if (onSimulate) {
    wrap.append(h("div.sim", {},
      h("p.small", {}, "Demo mode: choose what the app should hear."),
      h("div.actions", {}, button("ghost", null, "Simulate: said it right", () => run(() => onSimulate("right"))),
        button("ghost", null, "Simulate: wrong sound", () => run(() => onSimulate("wrong"))))));
    btn.hidden = text.hidden = true;
  }
  ready();
  return wrap;
}

/** Voice cloning does not take webm, so turn the recording into a WAV first. */
export async function toWav(blob) {
  const rate = 24000;
  const ctx = new AudioContext();
  const sound = await ctx.decodeAudioData(await blob.arrayBuffer());
  ctx.close();
  const off = new OfflineAudioContext(1, Math.ceil(sound.duration * rate), rate);
  const src = off.createBufferSource();
  src.buffer = sound;
  src.connect(off.destination);
  src.start();
  const samples = (await off.startRendering()).getChannelData(0);
  const out = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const word = (at, s) => [...s].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
  word(0, "RIFF"); out.setUint32(4, 36 + samples.length * 2, true); word(8, "WAVEfmt ");
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true);
  word(36, "data"); out.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
  return { blob: new Blob([out], { type: "audio/wav" }), seconds: sound.duration };
}

export async function postAudio(path, fields, blob) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  if (blob) appendAudio(form, blob);
  return (await api(path, { method: "POST", body: form })).json();
}
