# Plan 56: What the apps can do, on the home screen

**Status:** done on 2027-01-01, on the branch `plan/56-app-details`, version 0.31.0. See [Outcome](#outcome).

## Context

Each tile on the home screen ([index.html](../../src/web/index.html)) has one sentence, mostly from the time when the app was new. *Line art* now also gives colour by numbers, tones, light and shadow, composition and colour analysis; *Card info* also says which card it is and compares it with the official scan. Nobody learns this before opening the app. The tiles should stay as they are (size, structure, a click opens the app), with a concise way to see more: possible results, use cases, features. This is also an entry in `docs/plans/todo-new-and-unsorted.md`.

**Decisions by the user:** mockups of all three forms first (the dialog is the favourite so far, the panel or a tooltip might integrate better); pictures are drawn from the invented example card of the tiles; branch in the main folder.

## Progress

- [x] 0. Plan stored
- [x] 1. Mockups of the three forms, opinion of the user
- [x] 2. Contents and drawings
- [x] 3. The chosen form
- [x] 4. Tests, docs, version

## Decisions after the mockups

- **Form B, the panel below the row:** "more integrated and less overall interactions with popups/floating-boxes". Against A: the tabs become a problem with more apps. Against C: too small, and not well placed on a desktop.
- On phones the arrow is in the middle of the panel, on wide windows below the button.
- The label *What it can do* stays. The sentences of *Line art* and *Card info* on the tiles are new, in two lines.
- What is true for all apps (offline, presets, saving to continue later, measuring) is said once, below the tiles, not per app. Downloads are not mentioned, as the apps ask by themselves.
- Texts: no insider words ("boxes"), and nothing misleading ("add a second Pokémon").
- It has to be easy to extend, with results as well as with apps.

## The same in all forms

- **Tile:** one small button, *What it can do*, at the right end of the line "Starts with a flat card". Picture, name, sentence and size do not change. A button may not be inside a link, so each tile gets a wrapper (`.app-tile`) with the link and the button as siblings, the button placed over the free right end of the last line. The rules that make the library fill its row (`:nth-child`) move to the wrapper. In the library that line can hold "2 new, 1 in progress"; on narrow tiles and phones the button must not cover it.
- **Contents**, short enough to read in about 20 seconds per app:
  1. *What you can get*: 3 to 6 small pictures, each with a name and at most one line
  2. *Good for*: 2 to 4 use cases, from the view of the person ("a page to colour in for children")
  3. *Also*: 3 to 5 features that no picture shows
  4. *Open Line art*, a link to the app
- Works by click, touch and keyboard. Nothing is reachable by hover alone (style guide: "What a tooltip says must be reachable by touch").

### First draft of the contents

| App | What you can get (pictures) | Good for | Also |
| --- | --- | --- | --- |
| Corner picker | Straight card; several cards from one photo; bent card made flat; transparent corners | A scan without a scanner; photos where the detection fails; cards in sleeves, stands or under fingers | Detection in the browser, also offline; measuring; a close look at the edges; points saved as JSON |
| Print bleed | Mirrored, plain colour and smeared margin; cut line and safe area | Proxies or custom cards for a print shop; replacing white scan edges | All methods side by side; mm, inch or px, per side; 300 dpi and more |
| Line art | Drawing; colour by numbers; flat colours; tones; light and shadow; planes and basic shapes | A page to colour in; a template for painting a card; studying how a picture is built | Your own pens as palette; add a second Pokémon or remove a stamp by a click; guides such as thirds and spiral; colour pipette and statistics; SVG for any size |
| Card info | Marked areas; values beside their piece of the card; the card found in the list; comparison with the official scan | Finding out which card it is; spotting stamps and special prints; cutting out the art | Correct wrong boxes; art window as PNG; values as JSON |
| Library | Original with all its results; versions as a stack; tags; backup file | Working on many cards; going on with a result in the next app; moving to another device | Nothing is uploaded; search with `#tag`; notes and stars; several photos added by sharing from a phone |

Every entry is checked in the running app before it is written down. What needs a download or the backend says so, e.g. "after a download".

## Steps

**0. Store the plan.** Branch `plan/56-app-details`; `docs/plans/56-app-details.md` (with Progress and *Resume here*), `56-prompt.md`, row in `docs/plans/README.md`. First commit. The two files that are not committed now (`.ai/sessions/…`, `todo-new-and-unsorted.md`) are the user's: not added.

**1. Mockups.** One page per form in `out/home-mockups/` (not in git), with the real `base.css`, `components.css`, `home.css` and the real tiles; clickable, so the movement can be judged too. Line art is filled in completely with drawings and texts, since it has the most, and Library as the wide tile; the others have texts only.
  - **A. Dialog:** `createDialog().info` (up to 1000 px), a row of app names with icons at the top switches between the apps, pictures in a row, below it *Good for* and *Also* in two columns. On a phone one column.
  - **B. Panel below the row:** unfolds over the full width below the tiles of that row, with a pointer to its tile; one open at a time, scrolled into view. On a phone directly below its tile.
  - **C. Fancy tooltip:** a floating box at the tile, which opens by click or tap and on a mouse also after a short hover; about three pictures and five lines. On a phone it is a sheet at the lower edge.

  Screenshots at 1280 px and 390 px. Then **stop**: show them with a recommendation, and ask for the form, the pictures, the texts and the label of the button. Parts can be combined (e.g. C as a short preview, A for everything).

**2. Contents and drawings.** New `src/web/home/features.js`: one entry per app id (`results`, `goodFor`, `also`) and the drawings as SVG strings. They reuse the drawings `#home-card`, `#home-bleed`, `#home-lines` and `#home-info` of `index.html` with `<use>`, so a new one adds only what differs. Names and icons come from `APPS` and `LIBRARY` in [components.js](../../src/web/ui/components.js), not repeated.

**3. The chosen form.** New `src/web/home/details.js`, called from [home/app.js](../../src/web/home/app.js); styles in [home.css](../../src/web/home/home.css). For the dialog a second `<dialog>` next to the one of the QR code, via `createDialog`, which already handles `Esc`, a click outside and the focus. Without JavaScript the tiles still work as links. Outdated sentences on the tiles are revised too, at the same length, together with the user in step 1.

**4. Tests, docs, version.**
  - [structure.test.js](../../tests/web/structure.test.js): adapt the two patterns for the tiles to the wrapper; new: every app and the library has an entry in `features.js` with all parts, every drawing used exists, every tile has its button with an accessible name.
  - [e2e_home.py](../../tests/e2e/e2e_home.py): button opens the details of its app and does not leave the page; the tile still opens the app; `Esc`, click outside, focus back; switching apps; tile sizes as before; nothing sticks out at 390, 800, 930 and 1280 px; the button does not cover the library line when pictures are waiting.
  - [ui-style-guide.md](../ui-style-guide.md): row of the home screen, the feedback and the rule that **a new feature that gives a new kind of result also gets its entry in `features.js`**, date. README: *Layout* and one sentence. Outcome in the plan; remove the entry from `todo-new-and-unsorted.md` only in the working copy.
  - Version 0.31.0 in `pyproject.toml`, `__init__.py`, `uv.lock`.

## Verification

```bash
uv run scripts/run_tests.py --since HEAD
uv run --group e2e scripts/run_tests.py e2e_home e2e_library e2e_pwa
# before finishing
uv run scripts/run_tests.py
```

- `slow_frames.py` with the changed browser check before a push.
- By eye: screenshots at 1280 px, phone width and 125 % scale against the chosen mockup; the built page (`npm run build`, `npm run preview`), as the details must also work offline.
- No change to the Python pipeline, so no `regression.py`.

Not in this plan: the in-app help, the README clean-up from the same to-do list, real output as pictures.

## Outcome

Built as form B: [features.js](../../src/web/home/features.js) has the texts and drawings, [features-panel.js](../../src/web/home/features-panel.js) the panel (instead of `details.js`). Differences from the plan:

- The panel stands directly after its tile in the document, and the grid fills the row above it by itself (`grid-auto-flow: dense`). So nothing has to calculate rows, and `Tab` goes from the button into the panel.
- The page scrolls just far enough to show the panel, but never so far that its button leaves the window.
- Up to 1000 px the button has a line of its own, which makes the tiles about 27 px higher.

To change something later:

| Change | Where |
| --- | --- |
| A text | One line in `features.js` |
| A new result | One line in `results`: name, a few words, drawing. More than fit into a row wrap. Most drawings are the example card in other colours (`card({…})`) or with something on top, 1 to 3 lines of SVG |
| A new app | An entry in `APPS`, a tile in `index.html`, an entry in `features.js`. A test fails while one of them is missing |

Nothing notices by itself that a text is outdated; the [UI style guide](../ui-style-guide.md) asks for a line here with every new kind of result.
