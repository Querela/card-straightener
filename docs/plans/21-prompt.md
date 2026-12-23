# Plan 21 — prompt

> Mask found cards before generating more candidates (the user's idea during phase 5): the card list already drops every candidate overlapping an accepted card, but the generators keep only the 32 strongest lines (line_quads) and the 4 largest contours, which the first card's edges and frames can fill. Drop lines and contour pixels inside accepted cards and run line_quads / contour quads again on the existing signals (no new signals, cheap), then the same gates. Might recover foto01's and foto11's missed cards.
>
> Continue on this branch.

## Answers during planning

- A read-only probe showed that the masked candidates reach the missed cards but fail the strict gates (one weak side); looser gates for the masked pass recover foto01 2→3 and foto11 3→4 without false cards on single photos. When should the pass run? Answer: "By default with >= 2 cards but it would be good if we can also force it (when using the Python CLI)."
