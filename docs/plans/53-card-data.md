# Plan 53: card data from one project

Prompt: [53-prompt.md](53-prompt.md). Status: **done** (2026-12-31), not merged yet, branch `plan/53-card-data`. The whole plan, with all phases, is `docs/plans/03-card-sources.md` in the card data project (`data/collection`); this one holds only what changes here.

**Resume here:** only the merge is open, in both projects; the user decides how.

## Context

Download code and the joining of card sources are spread over `lab/collection`, `lab/training`, the grouping project `cards-database-grouper` and scripts of a third project. The grouping project becomes the one place for them: an adapter per website, one catalogue, the groups, reference links and statistics. This project reads the catalogue and can start an update.

The rule for what belongs where: `src/` is what users of the package run, `lab/` is experiments and training, the card data project is everything about where cards come from and how they relate. So no lab code moves to `src/`.

## Progress here

- [x] 0. Plan stored, reference saved in `out/card-data-reference/` (not in git)
- [x] 1. Link `data/collection` → `../../card-data`, names in the docs. `gallery.py` gives the same cards, art groups and pictures as before. **Then a pause:** the user adds the folder to the VSCode workspace.
- [x] 2. The local card data moved there, to `extra-data/`: `data/webpages`, `data/cardlists` and the link `data/tcgmikmoe`. Only the link `data/collection` stays in `data/`, beside the annotations, benchmarks and pen palettes of this project.
- [x] 5. `out/collection/malie` moved to the card data project, a link stays
- [x] 8. Switch to the catalogue:
  - `lab/collection/common.py` and `lab/training/gallery.py` keep their functions and read the catalogue. Compared with the reference: same cards, groups and drawings; the differences in the pictures are explained in the plan there
  - removed: `lab/collection/fetch.py` and `malie.py`, joining and loading in `lab/training/missing.py`, and the card conversion in `chinese.py`; reading the printed totals stays, and so does `energies.py`, as it compares pictures
  - `lab/training/link.py` stays; giving its links to the card data project belongs to the grouping there (plan 04)
  - no `update.py refresh`: the README calls `pkmn-cards` directly
  - READMEs of `lab/collection` and `lab/training` say so
  - not done yet: new vectors and a new list of known cards, which come with the next update of the recognition

Phases 4, 6, 7, 9 and 10 change only the card data project.

## Verification

- `gallery.py` gives the same cards, art groups and pictures as the reference, `export_known.py` the same list. Every difference is listed with its reason.
- `uv run scripts/run_tests.py` and `uv run pytest lab/collection/tests`. The package does not change, so its version stays.

## Outcome

- `lab/` reads cards, groups and pictures from the catalogue of `card-data`; the two downloaders here and their tests are gone. Cards, groups and drawings are as before, and the 154 English pictures that had gone to Japanese cards are back.
- Not done: new vectors and a new list of known cards, due with the next update of the recognition. The number endings of gem packs can be used then, see [todo.md](todo.md).
