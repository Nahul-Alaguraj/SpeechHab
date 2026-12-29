// The log in and sign up pages.
import { ApiError, getJSON, save, sendJSON, setOnboarded } from "./core.js";

const form = document.getElementById("form");
const status = document.getElementById("status");
const field = (id) => document.getElementById(id);
const signingUp = form.dataset.do === "signup";
// Only our own pages, so a link to this page can never send someone to another site.
const next = new URLSearchParams(location.search).get("next") === "/therapist" ? "/therapist" : "/app";

if (next === "/therapist") {
  for (const a of document.querySelectorAll("[data-keep]")) a.search = "?next=/therapist";
  for (const a of document.querySelectorAll("[data-guest]")) a.href = next;
}
field("show").onchange = (e) => { field("password").type = e.target.checked ? "text" : "password"; };

const device = localStorage.getItem("sh_onboarded") === "1" && localStorage.getItem("sh_user");
const therapist = localStorage.getItem("sh_therapist");
if (signingUp) field("bring-row").hidden = !(device || therapist);

function problem() {
  if (!field("email").value.trim() || !field("email").checkValidity()) return ["email", "Please check the email address."];
  if (!field("password").value) return ["password", "Please write your password."];
  if (signingUp && field("password").value.length < 8) return ["password", "Please use at least 8 characters for the password."];
  return null;
}

/** Someone who has practised before goes straight to Today, in their own language. */
async function settle() {
  const { account } = await getJSON("/api/config");
  if (account && account.lang) { save("lang", account.lang); setOnboarded(); }
  if (account && account.setup) setOnboarded();
}

form.onsubmit = async (e) => {
  e.preventDefault();
  const wrong = problem();
  for (const id of ["email", "password"]) field(id).toggleAttribute("aria-invalid", Boolean(wrong && wrong[0] === id));
  if (wrong) { status.textContent = wrong[1]; field(wrong[0]).focus(); return; }
  const send = form.querySelector("[type=submit]");
  const bring = signingUp && field("bring").checked;
  send.disabled = true;
  status.textContent = "";
  try {
    await sendJSON("/api/auth/" + form.dataset.do, {
      email: field("email").value, password: field("password").value,
      ...(signingUp && { name: field("name").value }),
      ...(bring && { device: device || null, device_therapist: therapist || null }),
    });
    if (!bring) save("familyVoice", ""); // a voice saved on this device belongs to whoever used it before
    await settle();
    location.replace(next);
  } catch (err) {
    status.textContent = err instanceof ApiError ? err.message : "Something went wrong. Please try again.";
    send.disabled = false;
  }
};
