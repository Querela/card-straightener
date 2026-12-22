# Plan 16: build system for the web apps (ES modules, Vite, type check, PWA shell)

Prompt: [16-prompt.md](16-prompt.md). Status: **done** (2026-12-22). Branch: `plan/16-build`.

## Progress

- [x] 0. Branch `plan/16-build`, plan stored (this file, the prompt, README row, todo section)
- [x] 1. Type check on the current code
- [x] 2. ES modules (flat)
- [x] 3. Static mode instead of file://
- [x] 4. Folder split
- [x] 5. Named imports (added during the work)
- [x] 6. Vite build and Pages
- [x] 7. PWA shell
- [x] 8. Docs, outcome, then ask how to merge

**Resume here:** only the merge is open. Work runs in the main working directory on `plan/16-build`. Baseline: `uv run pytest` 112 passed, `npm test` 73 passed. Phase 1 done: TypeScript 7.1 (the native port; it handles the JSDoc fine, so 5.9 from the lab was not needed) and `@types/node` 22 (the CI's Node); `jsconfig.json` with `module: preserve`; `npm run check` green after 12 fixes (TS 7 reports a slightly different set than the 5.9 trial). Phase 2 done: the 11 files are ES modules (named exports, a one-off converter dropped the IIFE and dedented), tests import them (`npm test` 73 pass), `npm run check` green (one more fix: `ImageInfo.uploaded` is `'kept' | 'temporary'`). `window.CS` keeps the console/e2e hook: `app.js` puts `geometry, bend, picker, storage, warp, app` there, `bleed-app.js` `bleed, warp, bleedApp`. Phase 3 done: bridge status `'static'` (CSS `backend-group--static`), help dialog *No backend*, automatic probe only from localhost; `tests/e2e/static_server.py` (public/ fallback, `E2E_WEB_ROOT`); `watch()` accepts every *Failed to load resource* when network errors are expected (the 404 of `/api/ping`). `e2e_picker.py` 219/219, `e2e_bleed.py` 15/15. Phase 4 done: `lib/`, `picker/`, `bleed/app.js`, `public/` (favicons; the bridge and `static_server.py` fall back to `public/`); the fixtures name no web paths, so no regeneration; pytest 112, node 73, `e2e_picker.py --skip-reconnect` 213/213, `e2e_bleed.py` 15/15. Note for the outcome: `lib/warp.js` imports `picker/picker.js` (bendRecord, cornerRecord). Later item from a side question: shared types as hand-written `.d.ts` (types only, no transpiling) if JSDoc gets heavy; `.ts` sources would need a build for the unbuilt bridge, so not now. Phase 5 done: named imports everywhere (a one-off codemod on the TypeScript parser listed the collisions first): `picks` of picker.js is imported as `picksOf` (local `picks` variables in app.js and the tests); the locals `esc` (layers.js) and `CORNER_RADIUS_RATIO` (bleed/app.js) became imports; the two app files keep `import * as geometry …` only for the `window.CS` hook. check, node 73, `e2e_picker.py` 219/219, `e2e_bleed.py` 15/15. Phase 6 done: Vite 8.4 (`vite.config.mjs`: root `src/web`, `base './'`, `publicDir`, two inputs, `worker.format 'es'`, `/api` proxy to 8765; the code both pages use goes into a `shared` chunk instead of one named after warp.js; no modulepreload polyfill); scripts `dev`, `build`, `preview`; the Pages workflow runs `npm ci`, check, test, build and uploads `dist/web`. The e2e suites pass against the build (`E2E_WEB_ROOT=dist/web`: picker 213/213 with `--skip-reconnect`, bleed 15/15). `npm run dev` with a running bridge: `/api/ping` through the proxy, modules and favicon served. Phase 7 done: vite-plugin-pwa 2.0 (supports Vite 8, so no hand-written worker), generateSW, `registerType: 'prompt'`, `injectRegister: 'script'` (only the built pages get the manifest link and `registerSW.js`), 22 files precached (224 KiB); icons from `favicon.svg` with `@vite-pwa/assets-generator` (`npm run icons`, `pwa-assets.config.mjs`, PNGs committed in `public/`); `lib/update.js` offers a waiting version in a toast (*Reload* / *Later*) on both pages; `theme-color` and `apple-touch-icon` in both pages. Found while testing: offline, the installed picker said *reconnecting*, so a page controlled by a service worker is in static mode from the start. New `tests/e2e/e2e_pwa.py` (needs the build): manifest, control, both pages offline, the update toast and *Reload*: 10/10. e2e on source and build: picker 219/219 and 213/213, bleed 15/15 twice. `npm audit`: two moderate advisories (glob, minimatch) via workbox-build, build time only. Phase 8 done: README (static mode, the installable app, web development commands, layout), `docs/bleed.md`, `docs/porting.md`, `todo.md`, outcome below.

## Context

`src/web/` holds 11 classic scripts that share a `globalThis.CS` namespace, plus a `require()` fallback so the node tests can load them. Both pages load them in order, because "ES modules do not load from file://". Nothing runs a type checker, although every file is `// @ts-check` with JSDoc. A trial run of `tsc --checkJs` (strict off) finds 16 errors, and the check is weak, because `CS` is `any`, so types never cross files. Plan 15 prepared the root `package.json` and the target layout (`lib/`, `picker/`, `bleed/`, `public/`, a root `vite.config.mjs` with `root: 'src/web'`). The end goal is offline detection with Pyodide (todo 13) in an installable offline PWA. Pyodide and service workers need http(s), so `file://` has no future anyway.

Outcome: ES modules in the new layout, `npm run check` (tsc) and `npm test` green, `npm run build` → `dist/web/` (deployed to Pages) with a PWA shell (manifest, service worker, offline). The source tree stays runnable as it is over http, so the Python bridge needs no Node.

Decisions (planning questions):
- **file:// is dropped**. The pages always run over http(s). The current `file://` mode becomes a **static mode** (no backend): Pages, `vite preview`, any static server.
- **The bridge serves `src/web/` as it is** (native ES modules, no build). Rule for app code: relative imports only, no bare npm imports, no `import.meta.env`, no CSS imports. Vite is the packager for Pages, not a requirement for running.
- **Scope: the full step plus the PWA shell.** Pyodide itself is not built, but the layout and config leave room for it.
- Main working directory; at the end, ask how to merge (squash / `--no-ff` / user merges).

## Layout after the plan

```
package.json            "type": "module"; scripts dev, build, preview, check, test, icons; devDependencies
package-lock.json       new, committed
jsconfig.json           checkJs over src/web/**/*.js (strict: false for now)
vite.config.mjs         root src/web, base './', inputs index.html + bleed.html, outDir dist/web,
                        worker.format 'es', server.proxy /api → 127.0.0.1:8765, VitePWA
src/web/
  index.html  bleed.html  style.css
  lib/      geometry.js bend.js warp.js bleed.js storage.js
  picker/   app.js ui.js viewer.js layers.js picker.js
  bleed/    app.js                (was bleed-app.js: the folder scopes it, like picker/app.js)
  public/   favicon.svg favicon-bleed.svg, pwa-192.png pwa-512.png maskable-512.png (generated, committed)
tests/web/*.test.js     ESM imports from src/web/lib, src/web/picker
```

Reserved for the Pyodide plan, not created now: a module worker `src/web/detect/worker.js` (`new Worker(new URL(…, import.meta.url), {type: 'module'})`, which works unbundled and with Vite); the bundle from `build.py` copied into `dist/web/pyodide/` after the Vite build (generated, large, so not in `public/`), plus a Workbox `runtimeCaching` CacheFirst rule for `pyodide/` (shown as a comment in `vite.config.mjs`).

## Phases

### 0. Branch and plan
`git switch -c plan/16-build`. Store the plan, prompt, README row, todo section, then commit.

### 1. Type check on the current code
- Root devDependencies: `typescript`, `@types/node` (same major versions as `lab/port-eval`, check for newer ones at install time). `package-lock.json` committed.
- `jsconfig.json` (modelled on `lab/port-eval/opencvjs/jsconfig.json`: `checkJs`, `noEmit`, `strict: false`, `target es2022`, `lib` es2022 + dom + dom.iterable), `"check": "tsc -p jsconfig.json"`.
- Fix the 16 errors (`picker.js` `Record<…>` initialisers and `ImageInfo` fields `serial`/`uploaded`, `bleed-app.js` `BleedOptions` typedef and `Element.hidden`, `ui.js`, `viewer.js`, `bend.js`). Types and JSDoc only, no behaviour change.

### 2. ES modules (files stay flat in this phase)
- Each file: drop the IIFE and `CS` wiring, `import` its dependencies, `export` its API (named exports, same names as the current `api` objects, so call sites become `import * as G from './geometry.js'`). Remove the `require()` fallbacks and `module.exports`.
- The console/e2e hooks stay: `app.js` sets `globalThis.CS = { app: … }`, `bleed-app.js` sets `globalThis.CS.bleedApp` (the e2e tests use `CS.app.store`, `CS.bleedApp`).
- Pages: one `<script type="module" src="app.js">` (or `bleed-app.js`, renamed in phase 4), and the "classic scripts" comments go.
- Root `package.json` `"type": "module"`. Tests use `import`; fixtures via `import fx from '../fixtures/….json' with { type: 'json' }` (Node 22 in CI, 26 locally).
- `npm run check` stays green; now the types flow across files, so fix what the real check finds.

### 3. Static mode instead of file://
- `storage.js` `createBridge`: `'unavailable'` (protocol check) becomes `'static'`. The first `/api/ping` that gets an HTTP answer that is not ok (404 on Pages or from a static server) or not JSON sets static mode for the page's lifetime: no further retries. A network error keeps the current offline/reconnecting behaviour (the bridge was stopped). Today Pages keeps showing "reconnecting".
- `app.js` `fileModeHelp` → `staticModeHelp`, the chip text in `ui.js` ("static (no backend)"), and `layers.js`'s hint get new wording (no "file://"). The probe of `LOCAL_BRIDGE` and the hand-over via `#transfer=` stay. The automatic probe at start (`app.js:788`) runs only when the page itself is on `localhost`/`127.0.0.1`. On Pages, Chrome's local network access check would ask for permission on every load, so there the probe runs only when the chip is clicked.
- e2e: the `file://` scenarios in `tests/e2e/e2e_picker.py` (5 places) and `e2e_bleed.py` load the pages from a small static server, a `ThreadingHTTPServer` in the test that serves `src/web/` with the `public/` fallback and no `/api/`. The checks on "file://" texts become checks on static mode. A `E2E_WEB_ROOT` env variable lets the same tests run against `dist/web/`.

### 4. Folder split
- `git mv` into `lib/`, `picker/`, `bleed/`, `public/` (layout above), with `bleed-app.js` → `bleed/app.js`; fix the relative imports, the page script paths and the test imports.
- `cli/picker.py`: `WEB_DIR` stays `src/web`. A static path that is missing there is looked up in `src/web/public/` (as Vite does), so favicons and PWA icons work unbuilt. Docstrings: no "open index.html directly", but "any static server, or the Pages build".
- Comments that cite `src/web/bend.js` etc. in `warp.py`, `bleed.py`, `outline.py`, the fixtures' `generated_by`/`note` strings (regenerate with `UPDATE_BEND_FIXTURES=1` / `UPDATE_BLEED_FIXTURES=1`, then check that only the strings changed), and the test headers.

### 5. Named imports (asked for during phase 3)
- `import * as G from './geometry.js'` + `G.pathLength(…)` becomes `import { pathLength } from './geometry.js'` + `pathLength(…)` in `src/web/` and `tests/web/`.
- Names that collide with a binding in the importing file (a local, a parameter, the same export from two modules such as `CORNERS` or `CARD_RATIO`) are checked one by one: an alias in the import (`import { picks as pickRecord }`) or a renamed local, never a silent capture.
- `window.CS` keeps the namespaces (`import * as` only in the two app files for that hook, or a namespace object built there).

### 6. Vite build and Pages
- devDependency `vite` (major as in the lab). `vite.config.mjs` as in the layout; scripts `dev` (`vite`, proxy to a running `card-straightener picker`), `build`, `preview`.
- `.github/workflows/pages.yml`: `npm ci` → `npm run check` → `npm test` → `npm run build` → upload `dist/web`; add `package-lock.json`, `vite.config.mjs`, `jsconfig.json` to the trigger paths.
- Check the build: relative asset URLs (Pages serves under `/<repo>/`), both pages, hashed assets.

### 7. PWA shell
- devDependency `vite-plugin-pwa` (check that it supports the installed Vite major. If not, use a small hand-written service worker with a precache list from a Vite plugin, and note the difference in the outcome).
- One manifest: name "Card straightener", `start_url: './'`, `scope: './'`, `display: standalone`, icons, `shortcuts` for the picker and print bleed. Both pages link it.
- `injectRegister: 'script'`: the plugin adds the registration only to the built HTML, so the source tree and the bridge never get a service worker (no stale caches on `127.0.0.1:8765`). `registerType: 'prompt'` with a small toast "New version, reload" through the existing toasts. Without the plugin's virtual module, the page listens for the service worker's `controllerchange`/`waiting` itself, so the source still runs unbuilt.
- Precache: all built HTML/JS/CSS/SVG/PNG. `navigateFallback` off (two real pages). Nothing under `api/` is cached.
- Icons: `@vite-pwa/assets-generator` from `public/favicon.svg` with `npm run icons`; the PNGs are committed.

### 8. Docs and outcome
- README: how to run (bridge, `npm run dev`, `npm run build && npm run preview`), static mode in place of the file:// paragraphs (README lines 103, 112, 140), install as an app, the layout section. Also `docs/bleed.md` (works offline as an installed app instead of from `file://`), `docs/porting.md` (where the Pyodide bundle goes), `docs/approach.md` if it mentions the web loading.
- `todo.md`: mark the type check items (02, 13, 15) and the 15 Vite/layout item as done in 16. Keep the 13 Pyodide item, now with concrete places (`detect/worker.js`, `dist/web/pyodide/`, runtime caching). New `## 16` section with the later items: `strict: true` in `jsconfig.json`; type check of `tests/web/`; a Python CI workflow (already a 13 follow-up); a footer GitHub link (13 follow-up).
- Outcome section, README row "Done", then ask how to merge.

Each phase is one commit with `npm run check` (from phase 1 on), `npm test`, `uv run pytest` and the e2e suites that its changes touch green; *Resume here* is updated in each.

## Verification

- `npm ci && npm run check && npm test`: green. The current baseline is 73 node tests, and the count stays the same.
- `uv run pytest` green (112), and the fixture checks pass without the UPDATE flags.
- `uv run --group e2e tests/e2e/e2e_picker.py` and `e2e_bleed.py` green against `src/web/` (bridge and static server), and once with `E2E_WEB_ROOT=dist/web` after `npm run build`.
- `card-straightener picker`: the picker loads unbuilt (ES modules, favicon from `public/`), the bridge works, and no service worker is registered.
- `npm run dev` with the bridge running: the proxy serves `/api/`, and live reload works.
- `npm run build && npm run preview`: both pages work in static mode. In Chromium: the manifest is valid, the app installs, and offline reload works (DevTools offline, or with Playwright `context.set_offline(True)` after the first load).
- `git grep -n 'file://'` outside plans 01–15 and `.ai/` finds only deliberate mentions.

## Outcome

Built as planned, plus one phase asked for during the work (5, named imports), in eight commits after the plan. Differences and notes:
- **TypeScript 7.1** (the native port) instead of the lab's 5.9: it reads the JSDoc the same way. It reported 12 errors on the classic scripts (not the 16 of the 5.9 trial), and once the modules imported each other, one more: `ImageInfo.uploaded` is `'kept' | 'temporary'`, not a boolean as first guessed. With `--strict` there are 35 errors; `strict` stays off for now ([todo.md](todo.md), section 16).
- **ES modules**: a one-off converter removed the IIFEs and the `CS` wiring. `window.CS` stays as a console and e2e hook: the picker puts `geometry, bend, picker, storage, warp, app` there, the bleed page `bleed, warp, bleedApp` (the e2e checks use `CS.picker`, `CS.geometry`, `CS.warp` besides the apps). `lib/warp.js` now imports `bend.js` and `picker/picker.js` directly, which the classic scripts reached lazily through `CS`, so the bleed page also loads the picker model (in the `shared` chunk).
- **Named imports** (phase 5): a codemod on the TypeScript parser listed the names that collide with something in the importing file first. Only `picks` collided (local `picks` variables), so it is imported as `picksOf` in every file. The locals `esc` (layers.js) and `CORNER_RADIUS_RATIO` (bleed/app.js) became imports. The two app files keep `import * as geometry …` only for the `window.CS` hook.
- **Static mode**: as planned, plus one rule found with the PWA check. Offline, the installed picker first said *reconnecting* (a network error looks like a stopped bridge), so a page that a service worker controls is static from the start: that is always the build, which never runs beside the bridge. The bridge (`cli/picker.py`) and the e2e static server look up a path missing in `src/web/` in `src/web/public/`, as Vite does.
- **Vite 8.4**: the code both pages use goes into a chunk named `shared` (Vite named it after `warp.js` otherwise), and there is no modulepreload polyfill. `npm run dev` proxies `/api` to the bridge; when the bridge is not running yet, the proxy answers 502 and the page stays in static mode until a reload.
- **PWA**: `vite-plugin-pwa` 2.0 supports Vite 8, so there is no hand-written service worker. `lib/update.js` handles the update prompt (a toast with *Reload* / *Later*, the toasts had no buttons before), and both pages call it. The icons come from the picker's favicon (`npm run icons`, `pwa-assets.config.mjs`). One manifest, with the picker and print bleed as shortcuts. New check `tests/e2e/e2e_pwa.py` (manifest, control, both pages offline, update toast and *Reload*).
- **Not done**: the Pages workflow runs the web check, tests and build, but no Python or e2e suites (the CI follow-up under *13*). `npm audit` lists two moderate advisories (`glob`, `minimatch`) through `workbox-build`, which runs at build time only.
- Side question during the work, `.ts` instead of JSDoc: not now. The browser does not run `.ts`, and the backend serves `src/web/` unbuilt. Shared `.d.ts` files (types only) are the way to go if the JSDoc gets heavy ([todo.md](todo.md), section 16).
- Checks at the end: `npm run check` green, `npm test` 73, pytest 112, `e2e_picker.py` 219/219 (source) and 213/213 against `dist/web` (`--skip-reconnect`), `e2e_bleed.py` 15/15 on both, `e2e_pwa.py` 10/10. `scripts/regression.py check` was not run: no pipeline code changed.
