// Who can see my results: read-only links, and therapists the person has said yes to.
import { api, button, closeSheets, getJSON, go, guarded, h, helpButton, icon, query, screen, sendJSON, sheet, show, state } from "./core.js";
import { guide } from "./audio.js";

const day = (ts) => new Date(ts * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "long" });
const mine = () => ({ user: state.user, lang: state.lang });
const again = () => go("people", undefined, true);
export const answer = (id, yes) => sendJSON(`/api/care/${id}/answer`, { user: state.user, yes });

screen("people", async () => {
  const p = await getJSON("/api/people?" + query());
  const row = (title, sub, label, act) => h("li", {}, h("span", {}, h("strong", {}, title), h("small", {}, sub)), button("ghost", "close", label, guarded(act)));
  show([h("header.bar", {}, button("link", "back", "Back", () => go("progress")), h("span"), helpButton(guide)), h("h1", {}, "Who can see my results"),
    h("p.lead", {}, "Only you, unless you share. You can stop sharing at any time."),
    h("section.block", {}, h("h2", {}, "Family and friends"), h("p.note", {}, "Make a link to your results. People who open it can look, but not change anything."),
      button("primary", "text", "Make a link", guarded(makeLink)),
      p.shares.length ? h("ul.access", {}, p.shares.map((s) => row(`Link made on ${day(s.created)}`, `Works until ${day(s.expires)}`, "Turn off", async () => {
        await api(`/api/shares/${s.id}?` + new URLSearchParams({ user: state.user }), { method: "DELETE" }); await again(); }))) : null),
    h("section.block", {}, h("h2", {}, "My therapist"), h("p.note", {}, "Make a code and give it to your therapist. They see nothing until you say yes."),
      button("primary", "heart", "Make a code", guarded(makeCode)),
      p.therapists.length ? h("ul.access", {}, p.therapists.map((t) => (t.status === "asked" ? h("li", {}, request(t, again))
        : row(t.name, "Can see your results", "Stop sharing", async () => { await answer(t.id, false); await again(); })))) : null),
  ], "Here you decide who can see your results, and you can stop sharing at any time.");
});

export function request(r, after) {
  return h("div.card", { role: "group", "aria-label": "Request to see your results" }, h("p.lead", {}, h("strong", {}, r.name), " wants to see your progress. Do you know this person?"),
    h("div.actions", {}, button("primary", "check", "Yes, share", guarded(async () => { await answer(r.id, true); await after(); })),
      button("secondary", "close", "No", guarded(async () => { await answer(r.id, false); await after(); }))));
}

async function makeLink() {
  const { token, days } = await (await sendJSON("/api/shares", mine())).json();
  const url = `${location.origin}/report?share=${token}`;
  const status = h("p.lead", { role: "status" });
  sheet("Your link", [h("p.lead", {}, `It works for ${days} days. Copy it now: it is shown only once.`), h("p.reading.url", {}, url), status,
    h("div.actions", {}, navigator.share && button("primary", "heart", "Send it", () => navigator.share({ title: "My speech practice", url }).catch(() => {})),
      button(navigator.share ? "secondary" : "primary", "text", "Copy the link", async () => {
        try { await navigator.clipboard.writeText(url); status.textContent = "Copied."; } catch (_) { status.textContent = "Please select the link above and copy it."; } }))], { onClose: again });
}

async function makeCode() {
  const { code, hours } = await (await sendJSON("/api/invites", mine())).json();
  sheet("Code for your therapist", [h("p.code", {}, code), h("p.lead", {}, `Your therapist enters it at ${location.host}/therapist. It works once, for ${hours} hours.`),
    h("p.lead", {}, "Then you will see their name on Today, and you decide."), h("div.actions", {}, button("primary", "check", "Done", () => { closeSheets(); again(); }))], { onClose: again });
}
