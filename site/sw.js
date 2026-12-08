/*
  sw.js: lets Stepwise open with no internet connection (an installed app on
  a phone, or a laptop on a plane).

  Network first: every file comes from the site as usual, and a copy is kept.
  Only when the site can't be reached does the page get the kept copy. So the
  site is never older than the last visit, and a catalog update shows at once.
  What works offline is what was opened before: the page itself, and the
  campuses and programs already looked at.

  Only this site's own files are kept; the typefaces are the site's own
  (fonts/), so they work offline too. The one-file copy isn't kept: it's a
  download, and large.
*/

const CACHE = "stepwise-v2";

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE).then(cache => cache.add("./")).catch(() => null));
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  // Remove the caches of earlier versions of this file.
  event.waitUntil(caches.keys().then(names =>
    Promise.all(names.filter(name => name.startsWith("stepwise-") && name !== CACHE).map(name => caches.delete(name))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", function (event) {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.endsWith("ucsb-prereq-map.html")) return;
  event.respondWith(fetch(request).then(function (response) {
    if (response.ok && response.type === "basic") {
      const copy = response.clone();
      caches.open(CACHE).then(cache => cache.put(request, copy));
    }
    return response;
  }).catch(function () {
    // Offline. A page address (any #campus/program) is the same page.
    return caches.match(request, { ignoreSearch: request.mode === "navigate" }).then(function (kept) {
      if (kept) return kept;
      if (request.mode === "navigate") return caches.match("./");
      return Response.error();
    });
  }));
});
