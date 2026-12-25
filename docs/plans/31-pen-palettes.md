# Plan 31: pen palettes for colour by numbers

Prompt: [31-prompt.md](31-prompt.md). Status: **done** (2026-12-25), not merged yet. Branch `plan/31-pen-palettes` from `main` (3944562, version 0.7.0), in the main working directory.

## Progress

- [x] 0. Branch, plan stored
- [x] 1. Palettes and matching in Python, CLI. **Stop: the user looks at the sheets and picks the defaults**
- [x] 2. Backend and browser engine
- [x] 3. The section *Colour by numbers* and the palette window
- [x] 4. End-to-end checks, docs, version, outcome; ask how to merge

**Resume here:** nothing left but the merge.

## Context

Colour by numbers has a legend with numbers, on request with common colour names. To paint a page you need to know which of your own pens to take. The user wants to choose a palette (first one: Ohuhu Kahuku 120), have the card's colours mapped to its pens, and be warned where no pen fits well. Colour by numbers should also become its own section in the settings, with a switch, the choice of palette, and a window that shows the palette with its details.

## Decisions

Agreed with the user: palettes are stored at the backend as data plus a list of colours and codes; poor matches are marked by a threshold; own section; palette window.

Chosen by me, to be changed on approval if unwanted:

| Question | Choice |
| --- | --- |
| Place | Step 7 *Colour by numbers*, after *Result*, with the key `7` and a small picture in the step strip. It leaves the view menu, so there is only one way to it |
| Switch | Off by default. Off: the step is pale, its settings and *Save: Numbers* are disabled, and nothing is computed for it |
| Two ways to use a palette | *Name the pens*: the card's colours stay, the legend names the nearest pen. *Draw with these pens*: only pen colours; neighbouring areas with the same pen become one. Default: *Name the pens*, reviewed in phase 1 |
| Where palettes live | One JSON file each in `data/pens/`, added to `.gitignore`: the brand's table must not be published. The static page gets none and loads a file instead, kept in the browser |
| "I own this" | A tick per pen in the palette window. Pens without a tick are not used. Kept in the browser, per palette; all ticked at first |

## The section

```
▾ 7. Colour by numbers
  [x] Colour by numbers
  Legend          [ Ohuhu Kahuku 120        ▾ ]   Numbers only / Colour names / palettes… / Load a palette…
  [ Show palette… ]
  Use the pens    [ Name the pens           ▾ ]   / Draw with these pens
  [x] Card's colour beside the pen's
  Poor match from ───●───── 9
  [x] Mark poor matches in the picture
  3 of 22 colours have no good match: 7, 15, 19
```

*Show palette…* opens the existing wide dialog (`createDialog().info` in [ui.js](../../src/web/picker/ui.js)): brand, series, kind, number of pens, source and link; then all swatches with code and name, the ones used in this drawing with their number, and the ticks. A note says that colours on paper differ from those on a screen.

## Python

- **New `lineart/pens.py`:** `Pen(code, name, color)` and `Palette(id, name, brand, series, kind, source, url, pens)`; loading with checks (hex colours, unique codes, size limit; `name` is optional, as Kahuku has only codes); `difference(a, b)` = CIEDE2000 in numpy; `match(colors, pens)` gives the nearest pen and its difference. CIEDE2000 because plain Lab distance gave odd matches (hot pink → dark red R018).
- **[options.py](../../src/card_straightener/lineart/options.py):** `pens` (tuple of `Pen`, empty = none), `pens_only` (draw with them), `compare_pens`, `poor_match`. `from_json` reads and checks them. `color_names` stays. Only `numbers()` depends on them, so nothing before it is computed again.
- **[numbers.py](../../src/card_straightener/lineart/numbers.py):** with `pens_only` the centres from `_palette` are replaced by their pens before the areas are joined, so step 1 of `make` merges equal pens by itself. `Numbers` also keeps the card's colour, the pen and the difference per number.
- **Legend:** the code beside the number, with the name if there is one. *Name the pens* shows the card's colour beside the pen's. A poor match gets a `?` after the code. Two numbers may share a pen when naming; the panel says so.
- **Marking poor matches:** a new picture `poor` in [pictures.py](../../src/card_straightener/lineart/pictures.py), hatched over the affected areas, the same size as `numbers`. It is laid over the page on screen and never saved into the file.
- **`pictures.legend`:** JSON with number, card colour, pen, difference and share of the area, for the note and the window. Fetched after the picture, so it delays nothing.
- **CLI:** `card-straightener lineart … --numbers --pens FILE [--pens-only] [--poor-match X]`; prints the poor matches.

## Backend and page

- **[picker.py](../../src/card_straightener/cli/picker.py):** `GET /api/palettes` returns the palettes in `data/pens/` (another folder with `--pens DIR`); a broken file is reported and skipped. No route writes. `POST /api/lineart` can also return `legend`.
- **[browser.py](../../src/card_straightener/lineart/browser.py), [detect/engine.js](../../src/web/detect/engine.js), worker, client, [lib/storage.js](../../src/web/lib/storage.js), [lineart/engine.js](../../src/web/lineart/engine.js):** the same legend call and the list of palettes.
- **New `src/web/lineart/palettes.js`:** palettes from the backend and from loaded files, ticks, and the HTML of the window. Texts from files are escaped, and links are only shown if they are `http(s)`.
- **[settings.js](../../src/web/lineart/settings.js), [app.js](../../src/web/lineart/app.js), [panel.js](../../src/web/lineart/panel.js):** the settings and the undo list hold only the palette's id; the pens are added when sending. A palette that no longer exists falls back to *Numbers only*, with a message. A stored `color_names` becomes *Colour names*. To adapt: `STEPS`, `VIEWS`, `stepAfterChange`, `needsColors`, `colorsShow`, `currentLayers`, `compose`, the *Save* entries, and the places that compare with step 6.

## Phases

**0. Setup.** Branch; plan, prompt, README row; in `todo.md` move the entry about pens out of section 30; correct "not merged yet" in `30-lineart.md`; `.gitignore`. Copy `out/pens/ohuhu-kahuku-120.json` to `data/pens/`. Commit.

**1. Python and CLI.** As above, with tests. Then contact sheets for about 6 cards: original, both ways side by side, plain Lab against CIEDE2000, poor matches marked. The earlier threshold of 15 was for Lab distance; the new scale differs, so its default comes from these sheets. The sheets stay in `out/`. **Stop:** the user picks the default way, the threshold and the number of pens.

**2. Backend and browser engine.** With tests for the route, broken files and the worker's calls.

**3. The page.** The section, the window, loading a file, ticks. Then the user tries it.

**4. Finish.** [docs/lineart.md](../lineart.md) (section, file format, where the colours come from and how exact they are), README, help text, UI style guide if a convention changes, version 0.8.0 (`pyproject.toml`, `__init__.py`, `uv.lock`), outcome. Then ask how to merge (first choice: the user merges).

## Out of scope, for `todo.md`

Palettes as CSV; editing colours in the page; ticks shared between devices; mixing or layering pens; measuring real pens from a photographed swatch sheet; more brands (needs a table or picture from the user).

## Verification

- `tests/python/test_lineart.py`: CIEDE2000 against published reference pairs; the nearest pen; `pens_only` uses only given pens; neighbours with one pen are one area; every area still has a number; poor matches appear in the legend, in `poor` and in the JSON; no palette = same output as today; broken palettes give a clear error. All with an invented palette, so no brand data gets into git.
- `tests/python/test_lineart_page.py` (same defaults in JS and Python), `tests/web/lineart.test.js` (seven steps, old settings, missing palette, file checks, escaping).
- `tests/e2e/e2e_lineart.py`, backend and static: switch on, choose a palette, both ways, poor matches, open and close the window, untick a pen, load a file, save, undo, phone width. `e2e_pwa.py` expects seven steps.
- Before the end: `run_tests.py`, `npm run check`, `e2e_picker.py`, `e2e_detect.py`, `e2e_bleed.py`, `scripts/pyodide/smoke_lineart.py`. `regression.py check` (about 2 min) only if shared detection code changes, which is not planned. Independent checks run in parallel, but never two with large models at once (memory).
- By eye: the Kahuku legend on the user's cards; one page printed and painted by the user, if they like.

## Notes from the work

- **Phase 1.** CIEDE2000 against plain Lab on 6 cards: clearly better for yellows (Y75 instead of Y22), purples, dark blue (120 instead of a lighter blue). The hot pink of SM8_EN_206 still goes to the dusky red R018 (9.6): this palette has no closer pen, the next is RV013 at 14.
- With 14 flat colours a card needs 9 to 14 pens, so *Most pens* at 24 has no effect; the number of colours already limits them.
- When drawing with pens, the difference is taken from the card colour with the largest share of an area, not from its mean: scraps of other colours that joined the area made a black border look like a poor match.
- User feedback on the legend: numbers aligned to the right; the boxes are open to the white paper, as a dark line all around misleads (one box: line left and below; two: around the lower half and between them there); showing the card's colour beside the pen's is an option (`compare_pens`, on), for both ways.
- **Chosen by the user:** *Name the pens* as the default, poor matches from 9. *Most pens* is removed: the number of colours does nearly the same.
- **Phase 3.** The section is step 7 with the key `7`; the note in it says how many colours the page has and leads to *Colours* in step 4, as the user did not know what limits them. The end-to-end checks have their own section `numbers`.
- A palette that is not here (backend not connected) keeps the choice; the drawing has numbers only and a note says why.

## Outcome

Version 0.8.0. How it works and the file format: [docs/lineart.md](../lineart.md#pens).

- Colour by numbers is step 7 with its own switch. The legend shows numbers only, colour names or the pens of a palette; the pens name the card's colours or are the only colours used; poor matches get a `?`, stripes on the screen and a line in the notes.
- The palette window shows brand, series, kind, source, link and all pens, marks those in use with their number, and has the ticks for the pens somebody has.
- Palettes come from `data/pens/` of the backend or from a file. At first no brand data was shipped.
- Changed from the plan: no *Most pens*; one more option (`compare_pens`); the open boxes in the legend.
- Checks: `run_tests.py`, `npm run check`, `e2e_lineart` 72 (backend, numbers) and 12 (static), `e2e_picker` 328, `e2e_detect` 79, `e2e_bleed` 17, `e2e_pwa` 21, `smoke_lineart.py` 100 %. `regression.py` was not run: the detection did not change.
- `e2e_lineart` beside `e2e_picker` ran out of memory once on this computer (6 GB) and the browser tab was killed; alone it needs about 2.5 GB.
- **Later, by the user's decision:** the project ships the palette Ohuhu Kahuku 120, in git and in the static page (`palettes.json` of the build). To ship another one: an exception in `.gitignore` and its name in `PALETTES` of `vite.config.mjs`.
