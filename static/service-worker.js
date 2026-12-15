const CACHE_NAME = "zerodha-trading-agent-v2";
const APP_SHELL = [
  "/manifest.webmanifest",
  "/static/css/style.css",
  "/static/js/pwa.js",
  "/static/img/app-icon.svg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") {
    return;
  }

  const requestUrl = new URL(event.request.url);
  const isSameOrigin = requestUrl.origin === self.location.origin;
  const isStaticAsset =
    requestUrl.pathname.startsWith("/static/") ||
    requestUrl.pathname === "/manifest.webmanifest";

  // Never cache auth flows, API responses, or HTML page navigations.
  if (
    !isSameOrigin ||
    event.request.mode === "navigate" ||
    requestUrl.pathname.startsWith("/api/") ||
    !isStaticAsset
  ) {
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cachedResponse) => {
      if (cachedResponse) {
        return cachedResponse;
      }

      return fetch(event.request)
        .then((networkResponse) => {
          if (!networkResponse || networkResponse.status !== 200) {
            return networkResponse;
          }

          const responseClone = networkResponse.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, responseClone));
          return networkResponse;
        });
    })
  );
});
