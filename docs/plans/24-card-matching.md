# Plan 24: detected cards and saved cards, matched in the Info tab

Prompt: [24-prompt.md](24-prompt.md) (the todo item of plan 22 on matching saved cards with the pipeline's ranks). Status: **done**. Branch: `plan/24-card-matching` from `main` (answer; plan 23 was merged meanwhile), main working directory.

## Progress

- [x] 0. Plan stored (`24-card-matching.md`, `24-prompt.md`, README row in progress, todo pointer), committed
- [x] 1. `matchCards` with unit tests; the match in the Cards row buttons and the Saved cards list; e2e checks
- [x] 2. Docs (README *Saved cards* bullet), outcome, todo; then ask how to merge (offer "I merge myself" first)

**Resume here:** done; the user merges.

## Context

A photo can have several detected cards (pipeline ranks, the Info tab's *Cards* row: "Card 1 (primary)", "Card 2", …) and several saved annotations (ids in saving order, the *Saved cards* list). The two numberings are unrelated, so while annotating a grid the user cannot see which detected card is already saved, which saved card the detection found, or which cards are still to do. Today the only link is implicit: *Adopt* switches the card being edited to the saved card the outline overlaps (`overlappingCard`, IoU > 0.5).

## Design

- **Matching** (`src/web/picker/picker.js`, pure, next to `quadIoU` / `overlappingCard`): `matchCards(detected, saved, min = 0.5)` → `{rankToCard, cardToRank}` (Maps, with the IoU): one to one, greedy by the highest IoU (as `picks.pair_cards` in Python), pairs below `min` left out. `detected`: `hint.cards` (`{rank, quad}`, photo px, as the saved quads); `saved`: `s.savedCards` (`cardOf` for the id).
- **Cards row** (`cardsInfo`, `src/web/picker/ui.js`): only when the photo has at least one saved card, each button gets a suffix "· saved card 3" or "· not saved", with a title ("matches saved card 3 (outlines overlap by 87 %)" / "no saved card overlaps it: still to annotate").
- **Saved cards list** (`savedInfo`): with a current detection that lists cards, each row adds "· detected as card 2" or "· not detected".
- Written-out labels; no new state (derived on render from `s.hint` and `s.savedCards`).
- Not in scope (answers): canvas labels; an Edit shortcut or editing switch from the Cards row; the static page (no saved cards).

## Verification

`npm run check`, `npm test`, `uv run python scripts/run_tests.py`, `uv run --group e2e tests/e2e/e2e_picker.py --skip-reconnect`; by eye on foto11 / foto01 with a scratch copy of the annotations (a screenshot crop of the Info tab).

## Outcome

- `matchCards(detected, saved, min = 0.5)` in `src/web/picker/picker.js`: one to one, greedy by the highest outline IoU (as `pair_cards` in Python); pairs below half left out; records without a card id count as card 1. Unit test in `tests/web/picker.test.js`.
- The Info tab (`src/web/picker/ui.js`): when the photo has saved cards, each *Cards* button gets a suffix *· saved card N* or *· not saved* (muted, italic), its title the overlap in %; with a current detection, each *Saved cards* row gets *· detected as card N* or *· not detected*. Derived on render, no new state: follows saving, Remove, choosing another card and a new detection.
- e2e (`saved_cards`, image24): after saving card 1, after saving card 2 and after Remove, waiting for the panel text. All checks green: `npm run check`, `npm test` (95), `scripts/run_tests.py` (ruff, pytest, web), e2e 261/261 without browser errors.
- By eye on foto11 and foto01 (scratch copy of the annotations, 4 saved cards each): every detected card names its saved card and back; there the saved order equals the pipeline's ranks, so the numbers coincide.
- No pipeline change: regression and benchmark not run.
