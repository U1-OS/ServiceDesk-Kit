/* Offline shell. Pages and data always come from the network first; when the network is gone the last
   copy of the app shell opens with a clear offline message instead of a browser error. API calls are
   never cached, so nobody sees someone else's data or stale balances. */
const CACHE = "portal-shell-__VERSION__";
const SHELL = ["/", "/static/theme.css", "/static/kit.css", "/static/demand.css", "/static/auth.css", "/static/boot.js",
  "/static/app.js", "/static/ui.js", "/static/i18n.js", "/static/auth.js", "/static/demand.js", "/static/guest.js",
  "/static/onboard.js", "/static/brand.js", "/static/brand.css", "/static/v8-rebuild.css", "/static/logo.svg", "/static/i18n/en.json", "/static/fonts/inter-var.woff2", "/static/fonts/space-grotesk-var.woff2"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/auth/") || url.pathname.includes("/print")) return;
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/")));
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE).then((cache) => cache.put(request, copy));
      }
      return response;
    }).catch(() => caches.match(request, { ignoreSearch: true })));
  }
});
