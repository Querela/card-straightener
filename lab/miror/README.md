# Photos of the Miror app

Test data for official cards, December 2026, [plan 43](../../docs/plans/43-official-cards.md). `examples_miror/` holds 625 photos (642 × 897 px) that the card scanner app Miror took of the user's own cards, and `miror_cards.csv` with card id, print, condition and language. The app has cut them close to the card, but not exactly. Most cards are in sleeves, so there is glare, and some have stickers. **The folder is private and not in git**; nothing in the package or the tests needs it.

`truth.py` looks the cards up in the [local collection](../collection/README.md) and writes era, category, energy type and stage to `examples_miror/truth.jsonl`. Three cards are not found (one of McDonald's 2019, two of the Classic Collection). The ids of Japanese, Korean and Chinese cards are those of the *western* counterpart, so the printed number and the set are not compared.

```bash
# what the cards are -> examples_miror/truth.jsonl; with --choose also the list of cards to annotate
uv run lab/miror/truth.py --choose
# is the design recognised after extract? 57 cards in about 3 min; --all: all cards, about 40 min
uv run scripts/official.py
# the same with the known designs
uv run scripts/official.py --official
# annotate the chosen cards in the picker; the corners stay in the private folder
uv run card-straightener webapp examples_miror --only examples_miror/annotate.txt --annotations examples_miror/annotations.jsonl
# corner error of the annotated cards
uv run scripts/benchmark.py --annotations examples_miror/annotations.jsonl --no-save
```

`annotate.txt` names 42 cards: 36 spread over eras and languages, and 6 chosen by hand, with stickers or an outline that was wrong at the start. The word after the name is the half: limits are set on `tune` only, the final numbers come from `test`. The halves must not change any more.
