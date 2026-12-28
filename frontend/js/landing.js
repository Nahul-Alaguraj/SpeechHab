// The front page works without this. It only spares a signed-in person the log in and sign up buttons.
fetch("/api/config").then((r) => r.json()).then(({ account }) => {
  if (!account) return;
  document.querySelectorAll("[data-new]").forEach((a) => a.remove());
  document.querySelector("[data-open]").hidden = false;
}).catch(() => {});
