# Plan 22: several annotated cards per photo

Prompt: [22-prompt.md](22-prompt.md) (the todo item of plan 20 "`--picks` / `--compare` and saved picker annotations with several cards per image"). Status: **done**. Branch: continue on `plan/20-multi-card` (answer), main working directory.

## Progress

- [x] 0. Plan stored (`docs/plans/22-multi-annotations.md`, `22-prompt.md`, README row in progress, todo pointer), committed
- [x] 1. Records: a card id per annotation, replace/add/remove by card, history file (feedback, bridge API, `feedback add --card`)
- [x] 2. Readers: `picks.load_records` per (image, card), `--picks` all cards, `--compare` / benchmark / ablation by best overlap
- [x] 3. Picker: the card being edited, *Saved cards* list, restore, *Annotate as new card*, the overlap question, outlines of the other saved cards, autosave per card
- [x] 4. Docs, outcome, todo ticked off (the user merges)

**Resume here:** done; the user merges `plan/20-multi-card` (answered for plan 20).

## Context

`data/annotations.jsonl` holds one record per photo: `feedback.upsert_annotation` replaces by path, `picks.load_records` keeps the last record per image, benchmark and ablation take one quad per photo, and the picker keeps one set of picks per image (autosave and restore by content hash). Since plan 20 the pipeline finds several cards in one photo (binder pages, stands), but only one of them can be annotated, so the other cards can neither be corrected nor used as references. The user wants to annotate several cards of a photo without overwriting, also when the pipeline found none, with an optional history.

Answers: explicit choice of the card being edited, and a question when a new outline overlaps a saved card; replaced/removed records go to a separate history file; readers compare by best overlap; same branch.

## Design

### Records (phase 1)

- A record gets `"card": <id>`: an id local to the photo, in saving order (1, 2, …), not the pipeline's rank; ids are never reused after a removal. A record without `card` is card 1 (all existing rows stay valid, no migration).
- `feedback.py`: `upsert_annotation(source, quad, note, path, checked_by, extra, card=None)`: `card=None` → a new card (next id), else replace that card's record (in place, keeping the file order). New `remove_annotation(source, card, path)`. Both append the old record to the history file `<annotations stem>.history.jsonl` next to it (`data/annotations.history.jsonl`, uploads: `<uploads>/annotations.history.jsonl`) with `replaced_at` and `reason` (replaced / removed). `annotations_of(rows, key) -> list[dict]` sorted by card. Helper `card_of(row)` = `row.get("card", 1)`.
- Bridge (`cli/picker.py`): `images()` returns `annotations` (list per image, by card) and keeps `annotation` (card 1, for the list state and older pages) ; `/api/picks?sha256=` returns `annotations`; `POST /api/save` takes `card` (missing/null = new card) and returns the record with its id; new `POST /api/remove` `{path, card}`. Overlap is not decided on the server (the page asks, see phase 3).
- `card-straightener feedback add … --corners … [--card N]` (default: card 1, as today).

### Readers (phase 2)

- `picks.Reference.card` (from `card`, default 1); `image_key` → (image, card), so `load_records` keeps the last record per card. Picker JSON and manifest rows: manifests already carry `card` (plan 20 rank), so `--compare --results` keeps one row per extracted card.
- `picks.match`: an image takes all references of its image (list), `pairs` become `(path, [refs])`; a new helper `best_reference(quad, refs)` (largest IoU via `cards.overlap` both ways) for comparing.
- `extract --picks`: renders every card of a photo; card 1 → `<stem>.<ext>`, others `<stem>-<card>.<ext>` (as `--cards`), via the existing `write_result`.
- `extract --compare`: each detected result (the primary, or every card with `--cards`) is compared with its best-overlapping reference; `compare.jsonl` rows get `card` and `reference_card`.
- `scripts/benchmark.py` / `scripts/ablation.py`: rows grouped per photo; the detected primary is scored against its best-overlapping reference (name `real/<photo>` unchanged, reference card noted). Today's 14 single-card rows give the same numbers.

### Picker (phase 3)

- State: `editing: {card: number | null}` (null: a new card), reset on a new image; `savedCards` from the bridge entry (`annotations`).
- Info panel, section *Saved cards (N)* (backend only, when ≥ 1 saved): one row per card "Card 2 · 8 points · date · note" with *Edit* (loads its picks, asking before dropping unsaved points, like the restore dialog) and *Remove* (confirm; goes to the history); *New card* clears the points and sets `editing` to null; the card being edited is marked. Written-out labels (UI preference).
- Annotate: saves to `editing.card`; with `editing` null and an outline overlapping a saved card (IoU > 0.5, computed in the page from the quads) a dialog asks *Replace card N* / *Save as new card* / *Cancel*. *Annotate ▾* gets *Annotate as new card* (always a new id). After saving, `editing` is that card. The toast names the card.
- Restore on opening an image: the dialog lists the local autosave and each saved card ("Saved card 2 (8 points, date)"), plus *Start fresh*; choosing a card sets `editing`.
- Autosave per card: localStorage key `sha` (card 1 / new, as today, so old autosaves still load) and `sha#<card>` for the others.
- Image list: state "annotated (3 cards)" in the title/tooltip; filters unchanged (annotated = ≥ 1 card).
- Viewer (visualization, see the memory): the other saved cards drawn as thin outlines with "Saved card N" (a visibility checklist entry *Saved cards*, on by default), so the user sees what is already done; the card being edited is the normal points/lines. With the detection's *Show other cards* on, both show (different dash).

### Out of scope

Collected in [todo.md](todo.md) under *22*.

## Code

- `src/card_straightener/feedback.py`, `cli/feedback.py`, `cli/picker.py`, `picks.py`, `cli/extract.py`, `scripts/benchmark.py`, `scripts/ablation.py`.
- `src/web/lib/storage.js` (save/remove/picks with card, autosave key), `src/web/picker/{app,picker,ui,viewer}.js`, `src/web/style.css`.
- Tests: `tests/python/test_picker_bridge.py` (save new/replace/remove, history, images/picks lists), `tests/python/test_picks.py` or the existing picks tests (load_records per card, match lists, best_reference, --picks outputs), a feedback test (records without card = 1, id never reused); `tests/web/picker.test.js` (editing state, overlap helper, autosave keys); `tests/e2e/e2e_picker.py` (annotate two cards, restore, replace via the question, remove).

## Verification

- `uv run python scripts/run_tests.py`, `npm run check`, `uv run --group e2e tests/e2e/e2e_picker.py --skip-reconnect`.
- `uv run python scripts/benchmark.py` and `scripts/ablation.py`: the same numbers as before on today's annotations (one card each).
- `uv run python scripts/regression.py check` unchanged (no pipeline change).
- By hand on a copy of the annotations (`card-straightener picker --annotations <scratch>/ann.jsonl`): foto11, annotate card 1 (Adopt), *New card*, Cards row → card 2, Adopt, Annotate → two records; reopen → the restore dialog lists both; edit card 2 and Annotate → replaced, the old one in the history file; a fresh outline over card 1 → the question; Remove card 2 → gone from the list, in the history. `extract --picks <scratch>/ann.jsonl examples/foto11.jpg` → `foto11.jpg`, `foto11-2.jpg`; `--compare` with `--cards all` compares each card with its own reference.

## Outcome

Implemented as planned. Differences and notes:

- Records: `feedback.upsert_annotation(..., card=1)` keeps its old default (replace card 1) for `feedback add`; the bridge passes `card` from the page, where a missing or null card is a new one. `card_of`, `annotations_of`, `history_path`, `remove_annotation` in `feedback.py`; the bridge refuses a card that is not saved (409, e.g. removed in another tab) and a card id that is not a positive integer (400).
- The bridge's `/api/picks` finds the photo by the newest record with that content and returns all cards of its path; saving a file opened from disk goes to its uploaded path, so its cards are the ones of that path (the page only replaces a card of the same file).
- Readers: `picks.Reference.card`, `image_key` per (image, card), `match` pairs an image with all its references, `iou` / `best_reference` / `best_quad`. `extract --compare` now also takes `--card`, `--at` and `--cards` (they were refused with `--compare` since plan 20); still not with `--picks`, which renders the recorded cards. Benchmark and ablation: the same fingerprints and scores for today's one-card photos (the two items differing from the saved 12-18 run were re-annotated after it).
- Found on the way: `debug.compare_image` and `_panel` (`outline_points.jpg`) failed on landscape photos (the photo tile was a pixel narrower than the crop strip); fixed.
- Picker: autosave keys `hash` (card 1, and older autosaves), `hash#N`, `hash#new`; the restore dialog lists each card's last unsaved picks and each saved card; *Edit* uses the same dialog for one card and loads without asking when there is only one choice. *New card* and *Edit* write a pending autosave first, so switching cards loses nothing. The eye's checklist got *Saved cards* (6 groups). The e2e section `saved_cards` (12 checks) waits for the page state after each save: the file is written before the page has handled the answer.
- Visualization (the new memory): the other saved cards are drawn in the viewer (dotted, *Saved card N*); no debug image, as nothing in the pipeline changed.
- After the user's test on foto11 (card 1 saved, then card 2 chosen in the Cards row, adopted and annotated: it replaced card 1, which stayed in the history): *Adopt* now sets the card being edited to the saved card the adopted outline overlaps (IoU > 0.5), else a new card; and *Annotate* never replaces the card being edited when the outline does not overlap it (IoU < 0.5): it is saved as a new card (or the overlap question for another saved card). The e2e section follows that flow (14 checks).
