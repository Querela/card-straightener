# Photos of the Miror app

Test data for official cards, December 2026, [plan 43](../../docs/plans/43-official-cards.md). `examples_miror/` holds 625 photos (642 × 897 px) that the card scanner app Miror took of the user's own cards, and `miror_cards.csv` with card id, print, condition and language. The app has cut them close to the card, but not exactly. Most cards are in sleeves, so there is glare, and some have stickers. **The folder is private and not in git**; nothing in the package or the tests needs it.

`truth.py` looks the cards up in the [local collection](../collection/README.md) and writes era, category, energy type and stage to `examples_miror/truth.jsonl`. The app's list is edited in `miror_cards.jsonl`, made from the csv once; the csv stays as it is. Twelve rows are corrected since 2026-12-29, as the card itself prints another set or number: they keep the app's id in `app_card` and have a `note` (all eight western energies are `mee`, not `sve`; Bebe's Search is `dp3-119`; Acerola's Mischief is `me1-113`; Mimikyu V is `swsh9-68`, the Plasma Energy `bw8-127`). Three cards are not found (one of McDonald's 2019, two of the Classic Collection). The ids of Japanese, Korean and Chinese cards are those of the *western* counterpart, so the printed number and the set are not compared. That holds for all of them, as the app knew no Asian cards or pictures (said by the user, 2026-12-29): the id gives the art, never the exact card. A few cards may have a placeholder set, because TCGdex did not have the real one yet; so when a result and the list disagree, look at the photo first.

```bash
# what the cards are -> examples_miror/truth.jsonl; with --choose also the list of cards to annotate
uv run lab/miror/truth.py --choose
# is the design recognised after extract? 57 cards in about 3 min; --all: all cards, about 40 min (2 min with --keep FOLDER after the first run)
uv run scripts/official.py
# the same with the known designs
uv run scripts/official.py --official
# annotate the chosen cards in the picker; the corners stay in the private folder
uv run card-straightener webapp examples_miror --only examples_miror/annotate.txt --annotations examples_miror/annotations.jsonl
# corner error of the annotated cards
uv run scripts/benchmark.py --annotations examples_miror/annotations.jsonl --no-save
```

`annotate.txt` names 42 cards: 36 spread over eras and languages, and 6 chosen by hand, with stickers or an outline that was wrong at the start. The word after the name is the half: limits are set on `tune` only, the final numbers come from `test`. The halves must not change any more.

## The kept straightened cards

`examples_miror/straight/` holds the results of `extract --official` for all 622 cards with known data (`<photo>-official.png`, 636 MB, private). With `scripts/official.py --official --all --keep examples_miror/straight` a change in `info` is measured in 2 minutes instead of 40. What to know before using them:

- **They show `extract` of version 0.19.1** (2026-12-29, `--official`, one card per photo; 0.20.0 gives the same). **The script does not notice when they are outdated:** after a change of the detection, the refinement, `prints.py` or the averages `mean-*` in `eras.npz`, use another folder or delete them first. They say nothing about `extract` itself.
- **Outdated for plain `extract` since 0.33.0,** which compares outlines with the known designs by default (plan 59). The results of `--official` itself have not changed by that.
- **Only with `--official`.** There are none for plain `extract` or other options such as a learned card finder; those need a folder of their own, as the file name only tells `--official` apart.
- **They are not ground truth.** Some outlines are wrong or a little off: the era is recognised on 89 % of them, on a plain crop of the same photos on 95 %. For exact outlines use the 50 annotated cards in `annotations.jsonl`.
- **The test half is no longer untouched.** `--half test` was measured several times for plans 43 and 45, so it is good for comparing versions, but not as an independent proof for new limits.
- **Not for training**, and never in git or on a page: they are the user's private photos.
