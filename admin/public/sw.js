/**
 * NyaySetu Pro Admin Portal — Service Worker (scoped to /admin/)
 * Guarantees fresh builds via Network-First HTML, strict Network-Only for all APIs,
 * and Cache-First only for hashed static assets under /admin/assets/ & /admin/icons/.
 */
const ADMIN_CACHE = "nyaysetu-admin-v1";
const STATIC_SHELL = [
  "/admin/manifest.json",
  "/admin/nyaysetu-logo.png",
  "/admin/icons/icon-192.png",
  "/admin/icons/icon-512.png",
  "/admin/icons/apple-touch-icon.png",
  "/admin/icons/favicon-32x32.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(ADMIN_CACHE)
      .then((cache) => cache.addAll(STATIC_SHELL).catch(() => {}))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== ADMIN_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Never intercept API, auth, or third-party hosts
  if (
    url.origin !== self.location.origin ||
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/auth/") ||
    !url.pathname.startsWith("/admin")
  ) {
    return;
  }

  // Network-first for HTML navigation so fresh deploys load immediately
  if (req.mode === "navigate" || req.headers.get("accept")?.includes("text/html")) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(ADMIN_CACHE).then((c) => c.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req).then((c) => c || caches.match("/admin/index.html")))
    );
    return;
  }

  // Cache-first for hashed bundle assets & icons
  if (url.pathname.startsWith("/admin/assets/") || url.pathname.startsWith("/admin/icons/")) {
    event.respondWith(
      caches.match(req).then((cached) => {
        if (cached) return cached;
        return fetch(req).then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(ADMIN_CACHE).then((c) => c.put(req, copy));
          }
          return res;
        });
      })
    );
  }
});
