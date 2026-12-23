# Plan 22 — prompt

The user selected this todo item of plan 20 (docs/plans/todo.md) as the next task:

> `--picks` / `--compare` and saved picker annotations with several cards per image (a record has no card index yet). The user's question during phase 5: annotate several cards of one photo in the picker without overwriting, also when the pipeline found none (no ranks). Idea: a saved outline that overlaps an existing record of the same photo (IoU > 0.5) replaces it (the same card, corrected), one that does not is added as another card; each record gets a card id local to the photo (order of saving), not the pipeline's rank; replaced records optionally kept as history. Readers (`benchmark.py`, `regression.py`, `--picks`, the picker's restore) then take a list per photo.

## Answers during planning

- Replace or add: explicit: the picker knows which saved card is being edited; a new outline overlapping a saved card asks (replace card N / save as new card); *Annotate ▾* has *Annotate as new card*.
- Replaced or removed records: a separate history file (`data/annotations.history.jsonl`).
- Readers with several reference cards: best overlap (benchmark, ablation, `--compare`); `--picks` renders all cards.
- Branch: continue on `plan/20-multi-card`.
