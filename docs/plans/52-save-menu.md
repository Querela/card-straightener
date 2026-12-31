# Headings in the *Save* list of line art

## Context

Plan 49 is done and merged (version 0.26.0 on `main`). It made the *Save* list in line art grow to 18 entries of two lines each, so it no longer fits on a laptop screen and is hard to scan. The guides list had the same problem and got headings, with one line per entry and the explanation as a tooltip. The style guide already asks for this in lists of more than about ten entries. The *Save* button is another component (`createComboButton`) that cannot do it yet.

## What the user gets

Same entries, names, icons and files; only the order changes a little. `PNG` stays first and the default, and *Analysis* still starts with *Picture as shown*.

| Heading | Entries |
| --- | --- |
| Drawing | PNG, SVG, Colours PNG, Colours SVG, Numbers PNG, Numbers SVG |
| Shading and composition | Tones PNG, Light and shadow PNG, Card layout PNG, Card layout SVG, Planes PNG, Basic shapes PNG, Main lines PNG |
| Colour analysis | Picked colours PNG, Picked colours JSON, Statistics JSON |
| This page | Picture as shown, Settings |

Every entry has its full explanation as a tooltip. Only the five names that do not explain themselves also keep a short subtitle, so that it can be read on a touch screen (chosen by the user from three sketches):

| Entry | Subtitle |
| --- | --- |
| Light and shadow PNG | Where something is lighter or darker than its own colour |
| Planes PNG | From far (light) to near (dark) |
| Picked colours JSON | Open it to have them back |
| Picture as shown | With your own layers, as PNG |
| Settings | JSON, open it to use them again |

The list gets about 780 px high (calculated) instead of about 890, so at 1280 × 760 it still scrolls a little.

## Changes

- `src/web/ui/components.js`: move the heading logic out of `createCheckButton` into one small helper (options with `group` → heading before the first of each group, `title` as `tip`, an optional new `note` as the subtitle) and use it in `createComboButton`, too. Add `group?` and `note?` to the option types and comments. `createPopupMenu` can already show both `tip` and `text`. Lists without `group` stay exactly as they are, so the other apps do not change.
- `src/web/lineart/app.js`: `group` for each entry of `SAVES`, in the order above, and `note` for the five.
- `src/web/gallery/sections.js`: headings in the *Save* example of the combo button, and a sentence on when to use them.
- `docs/ui-style-guide.md`: the rule on headings also for split buttons (*Save* in line art as an example), with a subtitle only where the name does not explain itself, and the date.
- Tests: `tests/e2e/e2e_lineart.py` (`analysis`): the four headings in order, all 18 entries, a tooltip on each, a subtitle on exactly the five, and the last entry can be reached at 1280 × 760 (as `menu_fits` in `e2e_info.py` checks it). `tests/e2e/e2e_gallery.py`: choosing below a heading works, and a click on a heading chooses nothing.
- Version 0.26.1 in `pyproject.toml`, `src/card_straightener/__init__.py`, `uv.lock`.

## Way of work

In the main directory on `main`, without a branch. I leave the finished change uncommitted, with a suggested commit message; **the user commits**. No numbered plan document, as the change is small. The user's own files (`docs/plans/todo-new-and-unsorted.md`, which has a note about this, and the session file in `.ai/sessions/`) are not touched.

## Verification

- While working: `uv run scripts/run_tests.py --since HEAD`, and the browser checks `e2e_lineart` and `e2e_gallery` that the change affects.
- By eye: screenshots of the open list in both modes at 1280 × 760 and on a phone.
- Before handing over: the complete `uv run scripts/run_tests.py`.
- I report the measured height of the list.
