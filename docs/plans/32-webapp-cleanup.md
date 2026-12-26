# Plan 32: web app cleanup and shared components

Prompt: [32-prompt.md](32-prompt.md). Status: **done** (version 0.9.0). Branch `plan/32-webapp-cleanup` from `main` (ba54cc2, version 0.8.1), in the main working directory.

## Progress

- [x] 0. Branch, plan stored, CI fix
- [x] 1. Mockups and list of differences (private page: https://claude.ai/artifact/Gtb4nfrZ1GFR45HcsTVwLT). **Stop: the user chooses**
- [x] 2. Shared components, no visible change
- [x] 3. Component gallery and conventions
- [x] 4. Command `webapp`, `picker.html`
- [x] 5. App switcher, bleed page, menu icons, help on touch. **Stop: the user tries it**
- [x] 6. Remaining differences, checks, docs, version, outcome

## Outcome

- **Three apps, one look:** picker, print bleed and line art share their controls (`src/web/ui/`: two scripts for controls and icons, one for the movable picture, two stylesheets). A test keeps an app from importing another one. All rows of [the differences](#differences-found) are done.
- **New for the user:** a menu to switch apps, icons in the menus of print bleed and line art, a `?` with the explanation beside settings, and for print bleed undo, minimap, pinch, `Alt` hints, help and *About*.
- **Home screen** in `index.html`, built in the end after all (user's wish), as in the mockup without *Help*, as every app has its own. The installed app starts there, shared pictures still go to the picker, and the switcher has an entry *Home*.
- **Gallery** for developers: `components.html` on the backend or with `npm run dev`, not in the build.
- **Removed:** the command `card-straightener picker` is now `card-straightener webapp`, without an alias. Old links of the picker (`?image=`, `#transfer=`) are forwarded to `picker.html`; installed apps update without a new installation (tested from 0.8.1).
- **Asked for while trying it:** *Click: Off* in line art, step pictures with a minimum height, *Colour by numbers* off at every visit, details of the gallery.
- **Accessibility:** tabs with roles and arrow keys, a visible keyboard focus. Not only the two known buttons had no proper name, but every `▾`; a check now covers all buttons of the three pages.
- **Bugs found on the way:** *Reload* in the update message did nothing if another release had arrived meanwhile; print bleed could save an outdated result from the comparison; colour by numbers failed (`IndexError`) with *Subject may leave the frame* when a flat area lay completely outside of the window; *About* waited for the network and could open on top of the help, and the answer to a question that replaced another dialog also counted for that one.
- **CI:** the failure on `ba54cc2` is fixed and checked in a clone without models. It counts as confirmed after the next run on GitHub.
- **Left out:** see [todo.md](todo.md), section 32.

## Context

There are three web apps now, but the code and names still come from the time of one. The command is called `picker`, the picker owns `index.html`, and the line art page imports its menus, dialogs and toasts from `picker/ui.js`, which pulls in the picker's model code too. The bleed page has its own toast, zoom and keys, and lacks the minimap, the `Alt` key hints, undo, help and *About*. There is no way to get from one app to another. All styles are in one file of 2843 lines.

Outcome: three apps that look and behave alike, with the picker as the baseline, built from shared components that are documented in a gallery and serve as the convention for later apps.

## Decisions

| Question | Choice |
| --- | --- |
| Split styles and code into components? | **Yes** (my recommendation, agreed). There are three users of the same controls, and the differences of the bleed page show what happens with copies |
| Storybook? | A small gallery page of our own. The project has no framework and serves its source unbuilt, so Storybook would mostly add packages and a second build |
| How finely to split? | One shared script and one shared stylesheet with section headings, not a file per component. The basic definitions (colours, spacing, …) get their own `base.css` |
| Gallery available | Locally only: backend and `npm run dev`. Not in the GitHub Pages build, the PWA or the app menu |
| Old command `picker` | Removed. The data kind `picker` in `picks.py` is something else and stays |
| Scope | One plan in phases |
| Home screen | Mockup only. Until it is built, `index.html` leads to the picker |

Chosen by me, to be changed on approval if unwanted:

- `index.html` becomes a tiny page that forwards to `picker.html` and keeps query and hash, so old bookmarks work. The PWA starts at `picker.html` directly; its `id` stays `./`, so an installed app stays the same app.
- The bleed page also gets undo / redo with history, as the style guide asks for ("Everything can be undone or reset").
- The picker's `viewer.js` keeps its own pan and zoom. It is tied to snapping, loupe and point dragging, so sharing it would be a risk without a visible gain.

## Phase 0: setup and CI

Branch; plan, prompt and README row; in `todo.md` only the entries of this plan, without touching the user's other edits.

**CI fix, as a commit of its own** (can be cherry-picked): the run on `ba54cc2` failed only at *backend: every step has its picture* in [e2e_lineart.py](../../tests/e2e/e2e_lineart.py). Not a race, as first assumed: the check failed every time without the models. CI has none, so the step *Subject* has no picture there; plan 31 had made the check stricter and it only ran with the models present. It now expects the pictures that exist. Checked in a clean clone without models: line art 70/70, picker 334/334 (skipped in CI by the failure), bleed 17/17.

## Phase 1: mockups, then stop

First a list of the differences between the three pages, measured against [ui-style-guide.md](../ui-style-guide.md) and the picker: toolbar, menus, keys, wheel and touch, empty state, messages, help, phone width. It goes into the plan with a decision per row.

Then one private artifact page with the real styles and texts, as in plan 28:

1. **App switcher** before *Open…*: (A) a menu with app icon, name and one line of description; (B) large tiles as in Nextcloud. Both with the current app marked, at 1280 px and phone width.
2. **Menu icons** for bleed (view, guides, the fill methods) and line art (view, what a click marks, save), 21 × 14 px in the drawing language of the picker's.
3. **Help for settings on touch:** (A) text below the control, as in the picker's *Layers* tab; (B) a small `?` that opens the text. My expectation is B, because line art has many sliders and the text would make the panel about twice as long.
4. **The bleed page** with the new toolbar.
5. **Home screen** with cards for the apps. Only the design is decided here.

### Chosen (user)

Switcher **A** (list with icon, name and description; the button shows the current app). Help **B** (a small `?` beside the label opens the text below). All icons as drawn, including the undo list of line art. Bleed page and home screen as shown, with two changes: the button reads *Save: PNG* with a muted label like the other apps (no `▾` until there is a second format), and the example card shows an invented creature instead of a person.

### Differences found

Measured against the picker, on 1280 and 390 px, with the same invented card.

| Topic | Bleed | Line art | Do |
| --- | --- | --- | --- |
| Way to the other apps | none | none (nor in the picker) | Switcher, phase 5 |
| Undo and redo | none | with history, entries without icons | Bleed: add. Line art: icons |
| Zoom and moving | list *Fit* to *400 %*, scroll bars, no pinch | as the picker, but a left drag moves (there is nothing to place) | Bleed as line art |
| Minimap, *Fit* (`F`) | none | same | Bleed: add |
| Views and guides | two buttons and a checkbox | combo buttons, no icons | Bleed: combo buttons. Both: icons |
| Main colour | on *Open…* **and** *Download PNG* | only on *Open…* | Only *Open…* |
| Wording | *Download PNG* | *Save: PNG* | *Save* everywhere |
| Keys | `G`, `C`; no `Ctrl+O`, `Ctrl+S`, `P`, `?` | full, listed in the help | Bleed: add, with `Alt` hints |
| Status bar | one fixed sentence, also with an open card | what a click and the keys do | Bleed as line art |
| Help and *About* | only the version in the status bar | both buttons | Bleed: add |
| Side panel | boxes with frames, cannot be folded | tabs, folds (`P`), headings | Bleed: shared side panel with headings |
| Reset of one setting (`↺`) | none | yes | Bleed: add |
| Explanations | tooltips on some fields | tooltips on all, not reachable by touch | Chosen variant for both |
| Messages | own copy, 2.5 s, not announced to screen readers | shared, 3.5 s | Shared |
| File name | with size, 36 characters | without size (tooltip), 22 characters | As line art; the size is in the panel |
| Layout classes | – | uses `bleed-panel__*`, `bleed-app__file`, `bleed-stage__busy` | Neutral names in the shared styles, phase 2 |
| Phone | the panel takes half of the height and cannot be folded | half, folds | Shared side panel |

Not aligned on purpose: the backend chip is missing on the bleed page (it is always computed in the browser), and the picker moves the picture with the right button because the left one places points.

## Phase 2: shared components, no visible change

Few files, with section headings inside as today (user's wish: no fragmentation, no page with many imports). New folder `src/web/ui/` with five files:

| File | Holds | From |
| --- | --- | --- |
| `components.js` | Sections: text (`esc`), menus (popup, combo, check and history button), dialog, toast, side panel, status bar, backend chip, opening files (button, drop, paste); later app switcher and setting help | [picker/ui.js](../../src/web/picker/ui.js), which keeps only the picker's own parts; opening files from the three `app.js` |
| `base.css` | The look: colours, spacing, corners, font, stacking order as custom properties; plus reset, key caps and app shell. No components. Font sizes become tokens here too (a known gap of the UI guide), with unchanged values | the *Base* section of [style.css](../../src/web/style.css), about 95 lines |
| `components.css` | One section per component. Uses the tokens of `base.css`, defines no colours of its own | the shared blocks of `style.css` |
| `icons.js` | Drawing helpers and lookup. Each app keeps its own table of icons and passes it in | [picker/icons.js](../../src/web/picker/icons.js) |
| `stage.js` | Pan, zoom, pinch and wheel for a picture, with the minimap | [lineart/stage.js](../../src/web/lineart/stage.js), which keeps panes, frame and marks |

- **Stay where they are:** `minimap`, `keyhints`, `about`, `update` and `wheel` in [lib/](../../src/web/lib/). They are shared already and moving them gains nothing.
- **Styles:** each page links exactly three files, in this order: `ui/base.css`, `ui/components.css` and its own (`picker/picker.css`, `bleed/bleed.css`, `lineart/lineart.css`). `style.css` goes away.
- **Scripts:** each page still loads one script, its `app.js`.
- **Later:** split `components.js` or `components.css` only if the apps grow much more. The section headings mark where.
- **Rule:** an app imports from `ui/`, `lib/`, `detect/` and itself, never from another app; `ui/` and `lib/` never import from an app. A new test in `tests/web/` checks this for every import.
- **Order:** one section per commit, with the quick tests each time. Screenshots of the three pages before and after must be equal, at 1280 px and phone width.
- `manualChunks` in [vite.config.mjs](../../vite.config.mjs) and the paths in tests follow.

## Phase 3: gallery and conventions

`src/web/components.html` with `src/web/gallery/`: one section per component with its states (normal, active, disabled, outdated, busy), a few switches to try it, the markup and call to copy, and when to use which. Plus the tokens and all icons. It imports the real modules, so it cannot become outdated.

- A test checks that every component exported by `ui/components.js` has a section in the gallery, and `e2e_pwa.py` that the build does not contain the page.
- [code-style-guide.md](../code-style-guide.md): folders, the import rule, how to add a component or an app. [ui-style-guide.md](../ui-style-guide.md): refers to the gallery; baseline of what each app has (switcher, *Open…*, undo, view, save, `?`, `i`, minimap, `Alt`, status bar).

## Phase 4: names and addresses

- `cli/picker.py` → `cli/webapp.py`, `COMMANDS` in [cli/\_\_init\_\_.py](../../src/card_straightener/cli/__init__.py), and all texts that name the command: README, docs, messages in the web apps, `vite.config.mjs`, tests. Old plans stay as they are.
- `index.html` → `picker.html` with `git mv`; the new forwarding `index.html` (script, plus a plain link without JavaScript).
- `vite.config.mjs`: inputs, `start_url`, shortcuts. [share-target-sw.js](../../src/web/public/share-target-sw.js) redirects to `picker.html?share-target`. The picker stays the share target.
- The backend needs no route: `/` serves the forwarding page.

## Phase 5: visible changes

- **App switcher** in all three pages as a section of `ui/components.js`, from one list of apps (name, text, icon, page). It uses normal links, so a middle click opens a new tab. Whether work is kept when switching is checked per app; where it would be lost, the app asks first.
- **Bleed page** ([bleed.html](../../src/web/bleed.html), [bleed/app.js](../../src/web/bleed/app.js)): `ui/stage.js` with minimap instead of the zoom field, view and guides as combo buttons, undo / redo, shared toasts and status bar, `Alt` key hints, help and *About*. Its existing keys `G` and `C` stay. The calculation in `lib/bleed.js` is not touched.
- **Menu icons** as chosen, also in the help.
- **Help on touch** as chosen, as a shared component for line art and bleed; the texts already exist in `FIELDS` of [settings.js](../../src/web/lineart/settings.js).

**Stop:** the user tries it, also on a phone.

## Phase 6: finish

Remaining rows of the list from phase 1; *Known gaps* of the UI guide that lie in shared components now (roles and arrow keys of the tabs, accessible names, focus outline); README, `docs/bleed.md`, `docs/lineart.md`; feedback table; version 0.9.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), with the removed command named in the outcome. Then ask how to merge (first choice: the user merges).

## Out of scope, for `todo.md`

Building the home screen; handing a picture from one app to another, several shared pictures and "Open with" (leftovers of plan 19); a light theme; sharing the picker's viewer.

## Verification

- After each step: `run_tests.py` and `npm run check`; the import rule and gallery tests are part of it.
- Phase 2: before / after screenshots plus all e2e scripts, as nothing may change.
- New e2e checks: bleed (minimap, wheel, pinch, undo, `Alt`, help, phone width), the switcher on every page, the help on a touch device, `index.html?x#y` → `picker.html?x#y` on the backend and in the build.
- `e2e_pwa.py`: start page, share target with and without network, forwarding offline, gallery missing. Also an update from the 0.8.1 build to the new one, as installed apps start at `./`.
- Before the end: `e2e_picker.py`, `e2e_detect.py`, `e2e_lineart.py`, `e2e_bleed.py`, `e2e_pwa.py` on a fresh `npm run build`. Independent ones in parallel, but never two with large models at once (memory).
- e2e also in a clean clone without `.models/`, as CI has it.
- `regression.py check` (about 2 min) only if detection code changes, which is not planned.
- The CI fix counts as confirmed only after a green run, which needs the user's push.
