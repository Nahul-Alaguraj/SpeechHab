// Keeps the app and its checked word recordings for weak connections. Personal results are never cached.
const CACHE = "speechhab-3";
// Saved on the first visit, so losing the connection shows our own message and not a browser error.
const SHELL = ["/app", "/styles.css", "/icon.svg", "/js/main.js", "/js/core.js", "/js/audio.js", "/js/game.js", "/js/extras.js", "/js/games.js", "/js/people.js", "/js/results.js"];

self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
});
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((names) => Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n)))).then(() => self.clients.claim())));

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  const mine = url.origin === location.origin;
  if (e.request.method !== "GET" || !mine || url.pathname.startsWith("/api/") || url.pathname === "/report" || url.pathname === "/therapist" || url.pathname === "/health") return;
  const keep = async (r) => {
    if (r.status === 200) (await caches.open(CACHE)).put(e.request, r.clone());
    return r;
  };
  if (url.pathname.startsWith("/audio/")) {
    // Players ask for byte ranges, which cannot be cached: fetch the whole small file instead.
    e.respondWith(caches.match(url.pathname).then((hit) => hit || fetch(url.pathname).then(async (r) => {
      if (r.status === 200) (await caches.open(CACHE)).put(url.pathname, r.clone());
      return r;
    })));
  } else {
    // Network first, so a new version of the app always wins when there is a connection.
    e.respondWith(fetch(e.request).then(keep).catch(async () => (await caches.match(e.request)) || Response.error()));
  }
});
