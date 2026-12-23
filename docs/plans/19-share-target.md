# Plan 19: receive shared images in the installed app (Android share sheet)

Prompt: [19-prompt.md](19-prompt.md). Status: **done** (except the check on a real phone). Worked on `main` in the main working directory, staged only (no branch, no phase commits; the user commits).

## Progress

- [x] 0. Plan stored (this file, the prompt, README row, todo)
- [x] 1. Share intake: manifest `share_target`, the service worker script, the picker opening the shared image, unit tests
- [x] 2. e2e checks in `e2e_pwa.py`, docs, outcome (the check on a real Android phone is left to the user, see *Outcome*)

**Resume here:** implemented and staged; open: the check on a real Android phone (phase 2), then the user commits.

## Context

The installed app (PWA, plan 16) opens photos only through the file input, drag and drop and paste. On a phone the natural way is the share sheet: in the gallery or camera app, *Share* → *Card straightener*. The Web Share Target API does this for installed web apps: the manifest declares a `share_target`, and the system sends the shared files as a `multipart/form-data` POST to a URL of the app. Only the service worker can read that POST body, so it stores the files and redirects to the picker, which opens them.

Where it works: Android with Chrome, Edge or Samsung Internet, when the app is installed (a WebAPK, not a plain home-screen bookmark). Not on iOS/iPadOS (Safari has no share target for web apps), not in Firefox. Desktop is out of scope (`file_handlers`, see [todo.md](todo.md)).

Only images, no corner JSON: a corner file assumes an image that is already open or can be found from its metadata, which is unclear for a share from another app.

## Design

**Manifest** (`VitePWA({ manifest })` in `vite.config.mjs`):

```js
share_target: {
  action: './share-target',
  method: 'POST',
  enctype: 'multipart/form-data',
  params: { files: [{ name: 'image', accept: ['image/*'] }] },
},
```

The manifest is shared by the picker and the bleed page, and a manifest has one `share_target`: shared images go to the picker (bleed as a target: [todo.md](todo.md)). `image/*` is what the Android share sheet matches on; the picker checks the files again with `isImageFile`.

**Service worker** (`src/web/public/share-target-sw.js`, copied to `dist/web/` as it is; `workbox.importScripts: ['share-target-sw.js']` loads it into the generated `sw.js`): a `fetch` listener for POST requests to `<scope>share-target`. It reads `request.formData()`, takes the `image` entries that are files, replaces the contents of its own cache `cs-share-target` with them (one entry per file, `inbox/<i>`, the file as the body, its type as `content-type`, its name URL-encoded in a header), and answers `Response.redirect('<scope>?share-target', 303)`. Everything else passes through untouched; Workbox's routes only handle GET, so they never see the POST. A failure (no form data, the cache refused) still redirects, with `?share-target=error`, so the user lands in the picker with a message instead of a browser error page. The script runs before Workbox's code (`importScripts` comes first in `sw.js`), so its listener is registered first.

Why Cache Storage, not IndexedDB: it stores a `File` as a `Response` without serialising, survives the redirect, and the page reads it with the same API. Check in phase 1 that `detect/offline.js`, which removes old versions of `cs-offline`, and Workbox's `cleanupOutdatedCaches` leave `cs-share-target` alone.

**Picker** (new module `src/web/picker/share.js`, wired in `app.js` next to the other inputs in *Section: input*):

- `takeSharedFiles(cachesApi = caches)`: opens `cs-share-target`, turns its entries into `File` objects (name from the header, `shared image` if empty), deletes them, returns them in order. Pure enough to unit-test with a fake `caches`.
- At start-up, when the URL has `share-target`: remove it at once with `history.replaceState` (a reload must not open the image again), take the files, and open the first image with the existing `openFile`, so it goes through the same path as a dropped file (hash, `offerRestore` of autosaved picks for the same photo, auto-detect). Several images: open the first, and a toast says "3 images were shared; opened the first (IMG_1234.jpg)". No image, or `share-target=error`: an error toast ("The shared file could not be received" / "Nothing to open: the share had no image"). An empty inbox (the URL opened again by hand) does nothing.
- When the app is already open with another photo, Android navigates the open window to the redirect. The current picks are autosaved, as for the update reload, so nothing is lost.

What does not change: the unbuilt pages and the backend register no service worker, so the share target exists only in the built, installed app (GitHub Pages or `npm run preview`). The bleed page ignores `?share-target`.

Formats: `image/*` covers every image type (the Android share sheet matches by MIME type; AVIF and WebP have their own). What opens is what the browser decodes: JPEG, PNG, WebP, AVIF, GIF. HEIC/HEIF (saved by some phones) is offered but does not open; see [todo.md](todo.md).

Limits, written into the docs: the app must be installed through the browser's *Install app*, and Android may take a while to pick up the new manifest in an existing installation (Chrome updates the WebAPK in the background, up to a day; reinstalling is immediate). If the service worker is not active yet (the app installed before its first load finished, very unlikely), the POST reaches the static server and fails (405 on GitHub Pages).

## Code

- `vite.config.mjs`: `share_target` in the manifest, `workbox.importScripts`.
- `src/web/public/share-target-sw.js`: new, the `fetch` listener (plain script, no imports: it runs inside the classic `sw.js`). Typed with JSDoc against the `ServiceWorkerGlobalScope`; include it in `jsconfig.json` if the type check can take a worker file without pulling worker types into the pages, otherwise leave it out and say so here.
- `src/web/picker/share.js`: new, `takeSharedFiles` and the start-up function `openShared({ openFile, toasts, isImageFile })`.
- `src/web/picker/app.js`: call `openShared` at start-up, after the viewer and the store exist.
- `tests/web/share.test.js`: `takeSharedFiles` with a fake `caches` (order, names, empty name, inbox emptied), and `openShared` with stubs (first image opened, several images toast, no image, error, URL cleaned).
- `tests/e2e/e2e_pwa.py`, new section *share target*, against the build: the manifest's `share_target` (action inside the scope, POST, multipart, `image/*`); a real navigation POST like Android's (a form with `method=post`, `enctype=multipart/form-data`, `action=share-target`, a file input filled with a PNG from a canvas, submitted) → the picker opens the image (name and size in `CS.app`'s state), the URL has no `share-target`, the inbox cache is empty; two images → the first opened, the toast; the same POST offline (`ctx.set_offline(True)`) still works; a reload afterwards opens nothing.
- Docs: README, the paragraph on the installable app (share from the gallery on Android, where it works and where not, the WebAPK update delay); the picker's help (`helpHTML`), where it lists the ways to open a photo; the e2e line of the README's test paragraph.

## Phases

0. Store this plan, the prompt, the README row (in progress) and the todo section. (Planned as a branch with phase commits; the user chose to work on `main` with the changes only staged.)
1. Manifest, `share-target-sw.js`, `share.js`, the wiring in `app.js`, unit tests. Green: `npm run check`, `npm test`, `npm run build` (look at `dist/web/manifest.webmanifest` and that `sw.js` calls `importScripts("share-target-sw.js")` before Workbox's routes), `e2e_pwa.py` still passing.
2. The e2e section, README and help. Then a check on a real phone, by the user (no Android device here): either after the merge on GitHub Pages, or before it with `npm run build && npm run preview` on this computer and `adb reverse tcp:4173 tcp:4173`, so the phone opens `http://localhost:4173/` (localhost counts as secure, so the service worker and the install work without HTTPS). Install, share a photo from the gallery, also with the app already open. Write the outcome and set the status to done.

## Out of scope

See [todo.md](todo.md), section 19: the bleed page as a target, several shared images as a queue, desktop "Open with" (`file_handlers`), iOS.

## Outcome

Built as designed; the changes are staged on `main`. Checks: `npm run check` green, `npm test` 89/89 (7 new in `tests/web/share.test.js`), `e2e_pwa.py` 18/18 (8 new: the manifest entry, a shared picture opening with its size, the address cleaned, the inbox emptied, a reload opening nothing, two pictures with the note, a WebP picture, offline), `e2e_picker.py --skip-reconnect` 231/231 (unchanged, no browser errors).

Differences from the design:

- **Offline needed one more setting.** The redirect target `./?share-target` missed the precache: Workbox matches precached URLs with the query, ignoring only `utm_*` and `fbclid` by default. `workbox.ignoreURLParametersMatching` now also lists `share-target`. The e2e's offline share caught this.
- `sw.js` calls `importScripts("share-target-sw.js")` inside Workbox's `define` callback, after the Workbox runtime is loaded but before `precacheAndRoute` registers its listener, so the share listener still comes first. `share-target-sw.js` is in `public/`, so it is also precached (harmless; the browser keeps imported scripts with the service worker anyway).
- The type check covers `share-target-sw.js` as it is (`jsconfig.json` unchanged): the script treats `self` and the fetch event as `any`, so the page's DOM types are enough and no worker types were added.
- `openShared` takes its dependencies (`openFile`, `isImageFile`, `toast`, and optionally `location`, `history`, `caches`) as arguments, so the unit tests run it without a browser. It keeps other query parameters and the hash when it cleans the URL.
- Help (`helpHTML`, *Mouse and touch*): a *Share* item. README: the share target in the paragraph on the installable app, `share` and `share-target-sw.js` in the layout, the e2e line.

Not done here: **the check on a real Android phone** (no device in this environment). Either after the push on GitHub Pages, or before it: `npm run build && npm run preview`, `adb reverse tcp:4173 tcp:4173`, open `http://localhost:4173/` in Chrome on the phone, *Install app*, then share a photo from the gallery, also once with the app already open and once in flight mode.
