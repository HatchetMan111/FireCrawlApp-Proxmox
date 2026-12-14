const CACHE = "firecrawlapp-v2";
const SHELL = [
  "/",
  "/style.css",
  "/app.js",
  "/vendor/chart.umd.min.js",
  "/manifest.json",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) =>
      Promise.all(
        SHELL.map((url) =>
          fetch(url)
            .then((res) => (res.ok ? cache.put(url, res.clone()) : null))
            .catch(() => null)
        )
      ).then(() => self.skipWaiting())
    )
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function cacheOk(req, res) {
  if (res && res.ok) {
    const clone = res.clone();
    caches.open(CACHE).then((cache) => cache.put(req, clone)).catch(() => {});
  }
  return res;
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (req.url.includes("/api/status") || req.url.includes("/api/products")) {
            cacheOk(req, res);
          }
          // Frische Daten zurückgeben, nicht die Cache-Kopie (Clone-Hinweis unten)
          return res;
        })
        .catch(async () => {
          const hit = await caches.match(req);
          if (hit) return hit;
          return new Response(JSON.stringify({ detail: "offline – keine gecachten Daten" }), {
            status: 503,
            headers: { "Content-Type": "application/json" },
          });
        })
    );
    return;
  }

  // Navigationen + eigene JS/CSS immer network-first, damit App-Updates sofort
  // ankommen (früher: cache-first -> Nutzer klebten auf alter UI-Version).
  const networkFirst = req.mode === "navigate" || ["/app.js", "/style.css", "/sw.js"].includes(url.pathname);
  if (networkFirst) {
    event.respondWith(
      fetch(req)
        .then((res) => cacheOk(req, res))
        .catch(async () => {
          const hit = await caches.match(req, { ignoreSearch: true });
          if (hit) return hit;
          if (req.mode === "navigate") return caches.match("/");
          return new Response("offline", { status: 503 });
        })
    );
    return;
  }

  event.respondWith(
    caches.match(req).then(
      (hit) =>
        hit ||
        fetch(req)
          .then((res) => cacheOk(req, res))
          .catch(() => (req.mode === "navigate" ? caches.match("/") : undefined))
    )
  );
});
