// The share target of the installed app (docs/plans/19-share-target.md), loaded into the generated sw.js
// by workbox.importScripts (vite.config.mjs), before Workbox's own code.
//
// The Android share sheet sends the shared pictures and JSON files as a multipart POST to <scope>share-target
// (the manifest's share_target). Only the service worker can read that body: this listener stores the files in
// the cache cs-share-target (replacing what was there) and redirects to the library with ?share-target, which
// asks what to do with them (library/arrival.js, lib/share.js). It takes every file, whatever its field: what it
// is follows from its name and content. Workbox's routes only handle GET, so every other request passes through
// untouched.
//
// A classic script (sw.js is not a module): no imports, nothing global but the listener.
(() => {
  const CACHE = 'cs-share-target'; // also in lib/share.js
  /** @type {any} */
  const sw = self;

  sw.addEventListener('fetch', (/** @type {any} */ event) => {
    const req = /** @type {Request} */ (event.request);
    const scope = /** @type {string} */ (sw.registration.scope);
    if (req.method !== 'POST' || new URL(req.url).pathname !== new URL('share-target', scope).pathname) return;
    event.respondWith((async () => {
      let ok = true;
      try {
        const form = await req.formData();
        const files = [...form.values()].filter((f) => typeof f !== 'string');
        const cache = await caches.open(CACHE);
        await Promise.all((await cache.keys()).map((k) => cache.delete(k)));
        await Promise.all(files.map((f, i) => {
          const file = /** @type {File} */ (f);
          return cache.put(new URL(`share-target/inbox/${i}`, scope).href, new Response(file, {
            headers: { 'content-type': file.type || 'application/octet-stream', 'x-file-name': encodeURIComponent(file.name || '') },
          }));
        }));
      } catch {
        ok = false;
      }
      return Response.redirect(new URL(ok ? './library.html?share-target' : './library.html?share-target=error', scope).href, 303);
    })());
  });
})();
