# Plan 25 — prompt

The user selected this todo item of plan 23 (docs/plans/todo.md) and asked whether it is an issue and should be addressed:

> `Options.skip` "inner_card" switches off the primary's rule only; `cards.inner_cards` (every further card) does not see it, so the ablation cannot measure it.

My answer: a real but small inconsistency (also "inner_pass" does not reach `inner_cards`); and the ablation scores only the primary's outline, so it could not measure further cards even with the skip passed on. Two steps proposed: (1) pass the skip to `find_cards` / `inner_cards`; (2) a per-card score in the ablation (pair every annotated card with a found card, report per-card error and recall). The user: "Do both."

## Answers during planning

- Branch: `plan/25-ablation-cards` from `plan/24-card-matching` (plan 24 not merged yet; merge 24 first).
- Main working directory.
- Add a `-masked_pass` variant (masked pass off) to the ablation, now that further cards are scored.
