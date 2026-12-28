# Plan 38: a QR code with the address of the app

Prompt: [38-prompt.md](38-prompt.md). Status: done (2026-12-28, version 0.14.0; planned as 0.13.0, which the library got). Branch `plan/38-qr-code` from `main` (730a19d, version 0.12.0), in the git worktree `../card-straightener-qr`. Phase commits; at the end I ask how to merge.

## Progress

- [x] 0. Worktree, plan and prompt stored
- [x] 1. Encoder, unit tests
- [x] 2. Public address in `about.json`
- [x] 3. Footer button and dialog, browser check
- [x] 4. Docs, version, outcome; ask how to merge

**Resume here:** all phases are done; only the merge is open.

## Context

To open the web apps on a phone, the address has to be typed. The final domain is often unknown before deployment (LAN address, one or more reverse proxies), so it cannot be built in. The landing page gets a small QR sign at the right end of its footer. A click opens a dialog with a large, scannable QR code of the address the app is **currently opened at**, and that address as text below.

Decided with the user:

- On `localhost` / `127.0.0.1` the code contains the configurable public address, with a note saying why.
- Look: round dots, rounded corner squares, the small example card in the middle, dark on white.
- Work happens in an own git worktree from `main`, as another session is working on plan 37 in the main directory.

## How it looks

```
footer   v0.13.0 · 1a2b3c4  About     Made with ❤️ and 🤖               [▣ QR]

dialog   ┌──────────────────────────────────────┐
         │ Open on another device             ✕ │
         │ ┌──────────────────────────────────┐ │
         │ │  white, QR code as large as fits │ │
         │ │  (card in the middle)            │ │
         │ │  https://cards.example.org/      │ │  ← dark on white, a link, can be selected
         │ └──────────────────────────────────┘ │
         │ only on localhost:                   │
         │ This copy can only be opened on this │
         │ computer, so the code leads to the   │
         │ public site.                         │
         └──────────────────────────────────────┘
```

- **Footer sign:** a fixed small drawing of a QR code (about 28 px), not a real code, as one would be unreadable at that size. It is a button with tooltip and `aria-label` "Show a QR code with this address". It takes the empty third column of the footer grid, so the middle line stays centred. On a phone it is centred below the other lines.
- **Brightness:** web pages cannot set the screen brightness, also not as an installed app. Instead, on phones (up to 800 px) the dialog fills the screen in white, and a screen wake lock keeps the display from dimming while it is open. The wake lock needs https or localhost; without it, or if it is refused, everything else works the same. It is requested again when the page becomes visible again, and released on closing.

## Which address

`shareAddress(href, fallback)` returns `{url, note}` (pure function):

1. The folder of the current page: `new URL('./', href)`, without query, fragment and user name / password. So `https://example.org/cards/index.html?x#y` gives `https://example.org/cards/`, and a path set by a proxy is kept.
2. If the host is local (`localhost`, `*.localhost`, `127.*`, `[::1]`, `0.0.0.0`) or the protocol is not http(s): the public address, with the note.
3. If no public address is configured or `about.json` is missing: the current address, with a note that it only works on this computer.

It is worked out in the browser when the dialog opens, so the server needs no knowledge of proxies and no `X-Forwarded-*` handling.

**Configuring the public address**, the same way as the repository link: `[project.urls] Homepage = "https://querela.github.io/card-straightener/"` in `pyproject.toml`; the environment variable `CS_PUBLIC_URL` overrides it, empty means none. It is delivered as the new field `homepage` of `about.json`: at build time by `aboutInfo()` in `vite.config.mjs`, live by `about()` in `src/card_straightener/about.py`. Only http(s) addresses are accepted by the page.

## The QR encoder

`src/web/lib/qr.js`, own code without a dependency: page code has no runtime dependencies and also runs unbuilt. `encodeQR(text)` returns the module matrix, version and level.

- Byte mode (UTF-8), versions 1 to 10, all eight masks with the standard's penalty rules.
- The highest error correction that fits: H (up to 119 bytes) or Q (151) with the card in the middle, M (213) or L (271) without it. The public address has 44 bytes, which gives version 5 (37 × 37) at level H. Longer than 271 bytes: `null`, and the dialog shows only the address.
- `qrSVG()` in `home/share-address.js` draws it as one SVG: data modules as dots of nearly full width, the three finder patterns as rounded shapes, a quiet zone of 4 modules, and the card on a white plate. The plate stays inside about 8 % of the area and never touches finder, timing or format modules. The drawing is the existing `#home-card` symbol of `index.html`.

## Files

| File | Change |
| --- | --- |
| `src/web/lib/qr.js` | new: encoder, pure |
| `src/web/home/share-address.js` | new: `shareAddress`, `qrSVG`, `openShareAddress` (dialog, wake lock) |
| `src/web/home/app.js`, `home/home.css`, `index.html` | the button, a `<dialog>`, styles. The dialog reuses `createDialog(el).info()` from `ui/components.js`, with a modifier class for its width |
| `src/web/lib/about.js` | `homepage` in the `About` type |
| `vite.config.mjs`, `src/card_straightener/about.py`, `pyproject.toml` | the public address |
| `tests/web/qr.test.js`, `tests/web/share-address.test.js`, existing Python test of `about` (or a new one) | unit tests |
| `tests/e2e/e2e_home.py`, `.github/workflows/ci.yml` | new browser check, added to the e2e job |
| README, `docs/ui-style-guide.md`, `docs/plans/` | see phase 4 |

The name avoids `lib/share.js`, which plan 37 introduces for the share sheet.

## Phases

0. **Worktree and plan:** `git worktree add ../card-straightener-qr -b plan/38-qr-code main`, `npm ci` and `uv sync` there. Store this plan as `docs/plans/38-qr-code.md` with *Progress* and *Resume here*, the prompt as `38-prompt.md`, and a README row. Commit.
1. **Encoder** with unit tests. Commit.
2. **Public address** in `about.json`, both languages, with tests. Commit.
3. **Footer button and dialog**, browser check. Commit.
4. **Finish:** README (what the code shows, `CS_PUBLIC_URL`, and the proxy note below), a row for the home screen in the UI style guide, `todo.md`, version, outcome in the plan. Commit, then ask how to merge.

**Version:** a feature, so 0.13.0 in `pyproject.toml`, `__init__.py` and `uv.lock`. Plan 37 also intends 0.13.0; whichever is merged second takes the next number. Likely small merge conflicts with plan 37: `index.html`, `home.css`, README, `docs/plans/README.md`, `todo.md`.

**Proxy note for the README:** the bridge refuses API requests with an unknown `Host` while it listens on `127.0.0.1`. Behind a reverse proxy it therefore needs `--host 0.0.0.0` (or the proxy has to send `Host: 127.0.0.1`), otherwise the apps think there is no backend. The API has no login, so the proxy should add one. The API is called at `/api/…` from the root of the domain, so the bridge does not work under a sub-path yet; the static build does. Making that work goes to `todo.md`.

**Effort:** about 500 lines with tests; roughly 15 to 20 minutes of my time, mostly installing and test runs (rough estimate).

## Verification

- `uv run scripts/run_tests.py` and `npm run check` after every phase.
- `qr.test.js`: error correction bytes against a published example, format bits, sizes, level and version at the limits (119/120, 151/152, 213/214, 271/272 bytes), non-ASCII text.
- `share-address.test.js`: LAN IP with port, domain, sub-path, `index.html?x#y`, user name in the address, all local hosts, missing or invalid public address.
- `e2e_home.py` (bridge and a static server, Chromium):
  - The code is **really decoded**: screenshot of the dialog, read with OpenCV's `QRCodeDetector` (already a dependency), compared with the text below it. Wide, at phone width, and for addresses of several lengths, so that every level and the picture in the middle are covered.
  - Another domain is simulated with `--host-resolver-rules`, to show that the address of the browser is used; on `127.0.0.1` the public address and the note appear.
  - Opens by mouse and keyboard, closes with Esc, ✕ and a click outside; the focus returns to the button. No errors without the wake lock (plain http domain).
  - Also run once with `slow_frames.py`.
- `npm run build` and a look at the built page; `e2e_pwa.py` if the browser bundle is available in the worktree, otherwise in CI (I will say which).
- Heavy jobs one at a time (6 GB of memory).
- By you: scan the code with a phone, once from the monitor and once from another phone.

## Outcome

Built as planned. What turned out differently:

- The browser check reads the codes with `zxing-cpp` (only in the `e2e` group) instead of OpenCV: OpenCV's reader failed on 2 of 35 correct codes at some sizes, zxing read all of them.
- The strongest level that fits is chosen first and then the smallest version, so 120 bytes give 9-Q, not 10-Q.
- The dialog opens at once; if `about.json` is not there yet, it is filled in again when it arrives.

Later items: [todo.md](todo.md), section 38.
