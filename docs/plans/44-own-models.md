# Plan 44: self-trained models for finding, identifying and separating cards

Prompt: [44-prompt.md](44-prompt.md). Status: done (2026-12-30), version 0.21.0. Branch `plan/44-own-models` in a git worktree `../card-straightener-44`, begun on `plan/43-official-cards`, as this plan builds on `--official`, and rebased onto `main` on 2026-12-29, first after plan 43 (0.19.1), then after plan 45 (0.20.0); on 2026-12-30 after plan 46.

## Progress

- [x] 0. Worktree, plan and prompt stored
- [x] 1. Yardsticks: what exists, measured on our photos. **Stop: results**
- [x] 2. ~~Card finder: scenes, training, trial~~ (dropped: QuadDet is good enough)
- [x] 3. Card finder in `extract` and the picker
- [x] 4a. Identity: same art (network and index)
- [x] 4b. Identity: exact printing (language, set, number). **Stop: build in or not**
- [x] 5. Identity and "custom?" in `info`
- [x] 5b. Keeping the recognition up to date
- [x] 6. Line art subjects: trial only. **Stop: results**
- [x] 7. Docs, version, outcome; ask how to publish and merge

**Resume here:** all phases are done, rebased onto `main` with plan 46 (34a77d2). Left for the user: publish `models-1` ([publishing-models.md](../publishing-models.md)), merge, push.

**Answered by the user on 2026-12-29:** data of the Simplified Chinese copy may go into the list, until TCGdex has these sets (built in); malie.io as a second source of pictures, only as fallback and with its own switch (built in); own files as GitHub release `models-1`, which the user publishes ([docs/publishing-models.md](../publishing-models.md)); Apache-2.0 for them; 40 Japanese and Korean cards looked up (29 of the 34 in the list right, 20 certain, none wrong), three checked with the cards. The grouping project keeps its code; joining both is a plan of its own.

**For later plans too:** card lists per set at card-corner.de (named by the user) as a source to check numbers.

## Context

`extract` finds cards by edges and geometry. It fails where no candidate fits the card (foto03 24 %, foto10 18.6 % corner error) and where cards overlap (10–40 % off, also with `--official`). `info` knows the design of a card, but not which card it is. The todo lists of plans 01, 20, 23 and 30 propose learned models for this. This plan tries them, and builds in only what beats the present state on photos that were not used for training.

Decided with the user:

- Training on this computer only: CPU, small networks, nothing uploaded.
- All four parts: card finder, identity, custom or official, line art subjects (trial only).
- Self-trained weights and the identity index may be published, card pictures never.
- Open models are compared, and used or fine-tuned if better. Permissive licences only.
- Identity goes into the *info* app, not into an app of its own.
- **The goal is the exact printing: which language, which set, which number.** Reprints and translations with the same art are shown as linked cards on top of that.

## What the research showed

| Finding | Consequence |
| --- | --- |
| [CardCorpus](https://huggingface.co/cardcorpus/pokemon-card-scanner) publishes QuadDet: 1.4M parameters, MobileNetV4-small, finds centre and four corners per card, trained on synthetic scenes and real photos. Listed as Apache-2.0 | Yardstick, and possible starting point. It shows that this size is enough |
| [LeoTri](https://huggingface.co/LeoTri/pokemon-card-detector) distilled it to YOLO11n: 31 px corner error at 1600 px | AGPL, not used. It also shows that a network finds the card, but our edge steps must still place the outline |
| [One project](https://github.com/philmantatsky/real-time-trading-card-recognizer) got 98.6 % on synthetic photos and 0 % on real ones with a triplet loss. It cites [TCG-AR](https://arxiv.org/abs/2607.02090) with 1.7 % for triplet and 85.1 % for ArcFace | Judge by real photos only; use a classification loss (ArcFace) |
| [tcg-cheap](https://github.com/Alergeek-Ventures/tcg-cheap/pull/375) trained a MobileNetV4-small to imitate DINOv2 and runs it in the browser | The same way is open to us: DINOv2-S vectors of 28,851 cards are already in the grouping project's cache |
| The CardCorpus matcher is under the DINOv3 License | Not used; DINOv2 (Apache-2.0) is the teacher |
| [Mirage](../../lab/mirage-eval/README.md): extra candidates alone changed no result | The finder must also have a say in the ranking, not only add candidates |

The external figures are those of their authors. Licence files are read in full before anything is downloaded or used.

## Working beside other sessions

- **Own environment:** training lives in `lab/training/` with its own `pyproject.toml` (torch CPU, timm, onnx). The package gets no new dependency: it runs ONNX through `models.py` as now.
- **Data:** `examples*/` are copied, not linked (links broke the picker checks before). `data/collection` is linked and only read. `.models/` is copied. Private annotations are read from the copy; new ones by the user are fetched again before final measurements.
- **Load:** one heavy job at a time, `nice -n 19`, 4 threads for training and 2 elsewhere, `prlimit`. Before each heavy job check free memory and running jobs. Training saves a checkpoint every few minutes and pauses itself while less than about 1 GB is available, so it can be stopped at any time.
- **Ports:** other than 8765, where the Miror annotation server may be running.
- **Tests:** independent light checks (ruff, web tests, type check) run side by side; memory-heavy ones after each other and never during training, as that would also distort timings.
- `todo.md` was regrouped by topic on 2026-12-29 (branch of plan 45); this branch does not change it before phase 7, so there is nothing to merge. The number 44 is checked again at the start.

## Phases

### 0. Store the plan
Worktree and branch; `docs/plans/44-own-models.md`, `44-prompt.md`, README row. The affected items in `todo.md` carry the keyword `plan 44`.

### 1. Yardsticks
- **Outline:** `scripts/benchmark.py --recall` on the examples, normal official photos and annotated Miror cards, with and without `--official`; then QuadDet on the same photos: recall, corner error, best IoU per card, extra cards.
- **Identity:** `lab/training/identity_eval.py` on the 622 Miror photos with known card (`lab/miror/truth.py`), after `extract --official` and on a plain crop. Measured separately, as each has its own truth:
  - *Same art:* first right and among the first five, with pHash and the existing DINOv2-S vectors. All languages, through the art groups of the grouping project.
  - *Language:* the Miror list names it for every photo (285 German, 98 Japanese, 78 English, 70 Korean, 44 Italian, 37 Chinese, 12 French, 1 Spanish).
  - *Exact printing* (language, set, number): the ids are exact for the about 420 western cards. For the about 200 Asian ones they name the western counterpart, so the true set is missing. I prepare a list of 40 with the possible printings from the art groups, and **the user picks the right one**.
  - *Number:* how often the existing text recognition (PP-OCR, `ocr.py`) reads it right at the place `fields.py` knows.
- **Splits, fixed before any tuning:** plan 43's halves stay as they are; Miror photos get a tune and a test half for identity. Private photos are never used for training, only for measuring and for limits.
- **Stop:** if QuadDet or plain DINOv2 is already good enough, the plan is shortened.

### 2. Card finder: training and trial
- **Scenes:** `lab/training/scenes.py` builds on `synth.py` (`background`, `project_card`, `bend_card`) without changing it, as the benchmark scenes depend on it. New: 0 to 12 cards, overlaps, fans, binder pages, sleeves and top-loaders with their parallel lines, hands, screenshots, card backs, framed pictures and other rectangles as wrong answers. Rendered at network size. Cards from the collection, split by art group. Real backgrounds only from CC0 sources, after checking their usage policy.
- **Network:** MobileNetV4-small or smaller with ImageNet weights (Apache-2.0), input about 512 px. Outputs: card centre, four corners (also hidden ones), and a mask of the visible card. The mask is new against QuadDet and is meant for covered cards.
- **Run:** first 5 minutes to measure speed, then a stated estimate. At most one night (about 8 h) per network and two full runs; if QuadDet is better, fine-tuning it replaces the second.
- **Goal:** on the test photos more annotated cards with a candidate above 0.9 IoU than now, no more false cards. foto03, foto10 and the overlapping cards are reported singly.
- **Stop:** numbers and a contact sheet; the user decides.

### 3. Card finder in the pipeline
- `src/card_straightener/finder.py`: input, output, `available()`, like `depth.py`; entry `finder` in `models.py`.
- **Candidates:** its outlines join `raw` in `generate_candidates` as source `learned`, also snapped to lines. Its agreement becomes a term in the choice of the first candidate, with a least confidence and a `Decision`, like `prefer_known_print`. The refinement still places the sides on real edges.
- **Several cards:** `cards.find_cards` gets its cards as proposals; the visible mask tells which part of a side counts, for scoring and for the likeness in `prints.py`.
- **Switches:** `Options.finder`, `extract --card-model`, picker setting and optional download, as for the depth model (`cli/webapp.py`, `browser.py`, `src/web/detect/`). Off by default in the CLI; whether it becomes the default is decided by the numbers.
- **Picture:** debug tile and picker layer *learned cards* (corners, visible mask, confidence) in `debug.py` and `layers.py`.

### 4. Identity: training and trial
Two steps, because reprints and translations have the same picture: first the art, then which printing of it. The small print only has to decide between the few printings of one art, which is much easier than among 42,800 cards.

**4a. Same art**
- **Network:** MobileNetV4-small, 128 numbers per card. It learns from the DINOv2 vectors and with ArcFace, one class per art group. Training pictures are scans with photo effects: outline off by up to 4 %, glare, sleeve, white balance, blur, small stickers.
- **Input:** whole card and art window are compared; same frame with other art (basic energies) is the known weak point.
- **Index:** one 8-bit vector per picture, about 3.5 MB for 27,000 cards. The 154 cards with wrong pictures are left out. Exact comparison, no search library. The Simplified Chinese sets come from the user's local copy (`data/tcgmikmoe`), as TCGdex has few of them.
- **Goal:** clearly better than pHash and close to DINOv2-S on the Miror test half, at a few MB. If not, DINOv2-S with 8-bit weights is the fallback.

**4b. Exact printing**
- **Possible printings:** all cards of the art group, from the metadata of all 42,800 cards, so also those without a picture. If the art group is unknown or has gaps, number and set mark search the metadata directly.
- **Language:** a small network on strips of the name and the text, at the places of `fields.py`. German, English, French, Italian, Spanish and Portuguese share the alphabet and need text to learn from, so about 150 large scans per missing language are loaded from TCGdex with `lab/collection/fetch.py` (about 900 pictures, 0.3 GB, about 20 min at its present slow rate).
- **Number and total** ("050/185"): the strongest sign of the set. PP-OCR if phase 1 shows it is good enough, otherwise a small digit reader trained on the number places of the scans, whose true text is known from the metadata. Letters such as TG, GG, SVP are included.
- **Set mark:** the symbol, or the printed code since Scarlet & Violet, compared only with the sets that are still possible. Recognising it among all sets failed before because it is too small (`lab/icons`); between two to ten it may work.
- **Together:** the three signs are added up with weights set on the tune half. Era, energy type and regulation letter from `info` re-order as well, but never exclude.
- **Goal:** language right on at least 95 % and the exact printing on at least 80 % of the photos with the right art, test half. These are targets, not estimates. A sign that does not help is dropped.
- **Stop:** numbers per language, confusions, sizes; the user decides.

### 5. Identity in `info`
- `src/card_straightener/identity.py`, called by the info app and `cli/info.py`, separate from `inspect`, so `info` works as before without the models.
- **Answer:** the card with language, set, number and name, a confidence, and the next candidates. Certainty is stated per part, for example "art sure, German sure, set uncertain: sv03.5 or sve". It shows which signs were read (number, set mark, language), so a wrong reading is easy to see.
- **What the card data knows:** if the card is recognised for sure, kind of trainer or energy (Item, Supporter, basic, special …), energy type and stage come from its metadata, as far as they are there, and correct what `info` read from the picture. This is the item of plan 45 that was left for `todo.md`; for cards that are not recognised it stays there.
- **Linked cards:** below that the other printings of the same art, by language and set, from the art groups. Links to TCGdex are opened by the user, nothing is fetched. All four turns are tried if the first is unclear.
- **Custom or official:** a hint with its reasons, not a verdict: *known card*, *no close match*, *known design with other art*, *unusual design*. A number that does not fit the art is another sign. Only 26,700 of about 42,800 cards have pictures, so "no close match" does not mean custom, and the text says so. Limits are set on official cards in photos and the custom cards in the examples; these are few, so the hit rate is reported as uncertain.
- **Correcting:** the user can choose another printing from the list, stored with the page's other corrections.
- **Page:** a section in the panel (`src/web/info/panel.js`), optional download through the existing model dialog, which gets the use `info`. The places that were read are drawn on the card, as the other finds are. Read `docs/ui-style-guide.md` first.
- Third-party notices for every model and for TCGdex data (`third-party.json`, `public/licenses/`); the terms for republishing card names are checked first. Whether vectors made from the Simplified Chinese copy may be published is asked separately.

### 5b. Keeping the recognition up to date
New sets appear now and then, and TCGdex and others add them later; older sets and other languages are still being added as well. So (wish of the user, 2026-12-29) one documented process, `lab/training/update.py`, whose steps can be stopped and continued:

1. **What is new:** refresh the card list and the pictures (`lab/collection`, malie.io for missing English ones), slowly and only what is missing. It says how many cards and pictures per set are new.
2. **Groups and links** again (grouping project, `gallery.py`, `link.py`).
3. **Vectors only for the new pictures,** with the network as it is. A new set needs no training: its cards become known as soon as their vectors are in the list.
4. **Measure:** the tune photos as before, and for the new sets made-up photos of their scans, compared with those of sets the network was trained with. A report in one table, with the last one beside it.
5. **Train further only if the new sets are recognised clearly worse,** from the last weights, with the new arts added (`art_train.py` gets `--resume`), with the spot checks and the stop on collapse. Afterwards all vectors are made again.
6. **Export:** files, checksums, a new release number in `models.py`; published only after the user's answer. The old release stays, so older copies of the site go on working.

To find out how well step 3 works without training, the sets that came last are left out of a training run once and then added as new ones.

### 6. Line art subjects (trial)
- ISNet and u2netp mark the subjects in about 3,000 art windows (about 80 min at 1.6 s each, 1.7 GB of memory). Masks that are empty or where both disagree strongly are dropped. A small network of at most 5 MB learns from them.
- Compared on the 10 cards of `lab/lineart-eval` and 30 new ones, by overlap and by eye.
- **Stop:** contact sheet. Building it in (a new source in `lineart/subject.py`) is a follow-up.

### 7. Finish
`docs/approach.md`, `docs/card-info.md`, README, `lab/training/README.md` (data, commands, times, results, also failed attempts), minor version bump in its three places (from 0.20.0), outcome. Weights and index are prepared with SHA-256 for `models.py`. Uploading them and merging happen only after the user's answer, with "I merge myself" first.

**`todo.md`**, by the rules at its top (finished items are deleted, one bold line per item, the rest under *Details*, number of the plan at the end). No `plan 44` keyword may be left:

- Delete if the final measurement confirms it: *A learned card finder*; *Official identity*; *Official or custom card?*.
- Measure one by one with the card finder, then delete or rewrite with the new numbers: *foto03 and foto10*, *foto01 card 4 and foto08 card 3*, *Strongly overlapping cards*, *Cards partly hidden by another card*.
- Not covered by this plan, so the keyword goes and the item stays: *Era, kind of card, right way up, is it a card at all* in the picker; the part about video and crowded tables of *A classifier for card detection*.

- *Kind of trainer or energy card* (plan 45): answered for recognised cards by phase 5; keep it only for unknown cards.

Rebased onto `main` with plan 45 (0.20.0) on 2026-12-29.

## Outcome (2026-12-29)

**Card finder:** `--card-model` and a picker setting, off by default. QuadDet, an open model, was good enough, so no finder of our own was trained. How it works: [approach.md](../approach.md), section 1.

| Corner error, share of the diagonal | before | `--card-model --official` |
| --- | --- | --- |
| examples (51 cards): mean, median | 3.1 %, 0.9 % | 1.2 %, 0.4 % |
| … cards within 2 % | 65 % | 84 % |
| foto03, foto10 | 24.0 %, 18.6 % | 0.7 %, 0.7 % |

| Normal photos (22 cards) | `--official` alone | `--card-model --official` |
| --- | --- | --- |
| mean of the found cards, cards missed | 5.7 %, 2 | 1.4 %, 0 |
| three strongly overlapping cards | 41.3, 22.5, 9.8 % | 0.2, 1.6, 0.3 % |

- Two good cards of the normal photos get worse (0.4 → 7.3 % and 0.2 → 4.5 %), the reason why it is not on by default.
- The four extra cards on the examples are real ones that are partly hidden or cut off and not annotated; the outline of three of them is far off.

**Which card it is, in `info`:** a network trained here (1.7 MB), a number reader, a language model and a list of 49,906 cards. How it works: [card-info.md](../card-info.md#which-card-it-is).

- Miror photos, tune half: art right on 211 of 213 western cards, the exact printing on 209. It calls 190 of them certain, none of those wrong. The numbers of the test half are under *Results of phase 4*; it was not measured again.
- 93 Asian cards: language right on 92, a printing in the card's own language for 58 (at first 20). Of 40 looked up by the user, 34 are in the list: 29 right, 20 certain, none of those wrong.
- Custom cards: with a card's art taken out of the list, 199 of 306 photos get the hint *possibly custom*, 46 are taken for an official card. A hint, not a verdict.
- New sets need no training, only new entries in the list ([how](../../lab/training/README.md#new-sets-and-languages-keeping-it-up-to-date)).

**Line art subjects:** the trial was better on about 10 and worse on about 6 of 40 cards, so it is not built in; an item in [todo.md](todo.md).

**Different from the plan:** no scenes and no finder of our own; no recognition of the set mark, as number, language and picture were enough; Simplified Chinese cards and malie.io were added.

**Before the first use** the user publishes the own files as release `models-1` ([publishing-models.md](../publishing-models.md)); until then downloading them fails, and `info` works without them as before.

## Not in this plan

Live video, reading name, attacks and other free text, telling holo, reverse holo and first edition apart, card condition, other card games, an app of its own for matching.

## Verification

- **Without the models nothing changes:** `uv run scripts/regression.py check` and `scripts/benchmark.py` give the same results as before.
- **With them:** corner error, recall, false cards and time per photo on the test halves; custom cards must not get worse. `scripts/official.py` on the sample of 57.
- **Export:** ONNX and torch give the same output; 8-bit weights are measured on photos again, not assumed equal.
- **Unit tests** with a fake model through `models.set_runner`: candidates, gates, cards, index search, choice of the printing from number, set and language, wording of the hint. No private photos and no model files needed.
- `uv run scripts/run_tests.py`, `npm run check`, `e2e_picker.py --synthetic --skip-reconnect`, a new check for the info page; all of them also in a clean clone without `.models/`.
- The info page and the picker are tried in the browser with the real models, for time and memory.

## Results of phase 1 (2026-12-29)

Details: [lab/training/README.md](../../lab/training/README.md).

- **Card finder:** the open detector QuadDet (Apache-2.0, 5.7 MB) as the start of our refinement lowers the mean corner error from 3.1 to 1.3 % on the examples and from 30 to 1.4 % on the normal official photos (missed cards count as 100 %). A few cards that are good today get worse. Training a finder of our own does not look necessary.
- **Same art:** the picture hash is right on 96.9 % of the Miror cards whose art is known, DINOv2-S on 84.2 %. A network does not look necessary, as long as the outline is within about 1 %.
- **Language:** the open classifier is right on 102 of 104.
- **Energies** (`lab/training/energies.py`, with the list of a wiki page that the user saved): the first printings of all 103 special energies on it are known, with a picture. TCGdex lacks ordinary basic energies of Sword & Shield. The site does not let programs in, so the user also saved its nine pages of the basic energies: `energies.py --register` adds 61 of their pictures as cards of their own (all nine types of Sword & Shield, Team Up, Brilliant Stars, Japanese decks …), only for the comparison, not for training. They carry no printed number, or one TCGdex does not list. On the 19 energy photos of the tune half nothing changes (15 with the art of the list; for three of the other four the Japanese reprint in `S4a` is found, which the art groups do not link). None of these photos shows an ordinary Sword & Shield energy, so the gain itself is not measured.
- **A second outline helps** (`lab/training/two_outlines.py`, picture hash, tune half, 304 photos): the art is right on 97.0 % with QuadDet and our refinement, on 95.1 % with `extract --official` (the cards that plan 45 kept in `examples_miror/straight/`), on 97.7 % with whichever has the higher score. Three of the seven left are the right art after all: Japanese reprints in `S4a` of `swsh1-186`, `swsh2-171` and `swsh2-172`, which the art groups do not link (likeness of the scans 0.8 to 0.9). To try in *info*: both outlines when the first one is unsure.
- **Exact card:** 82 % of the western cards by the picture alone; most others have no picture in the collection. The number is read right on 53 of 71, but takes 2.7 s.

**Decided by the user after phase 1:** QuadDet is built in, no training of our own finder. Identity: picture hash, the open language model and number reader, and also a small network of our own for the art (4a), for worse outlines. Missing English sets since Scarlet & Violet are loaded from malie.io, slowly, within the 5 GB limit, after stating the amount.

## Results of phase 4 (2026-12-29)

- **Own network** (MobileNetV4-small, 2.9M parameters, 128 numbers per card, trained on scans only): stopped after 10 of 20 epochs (80 min), as epochs 5 and 10 gave the same. Right art on the tune half with all corners off by 1 / 2 / 3 / 5 %: 97.7 / 97.7 / 97.7 / 97.0 %; the picture hash alone 96 / 85 / 61 / 21 %.
- **Right art, test half** (measured once, 311 photos): network 97.4 %, hash 96.5 %, both 96.8 %. Western cards 100 / 99.0 / 100 %. Eight of the ten misses of both together are the same card in a Japanese set, which the art groups do not link (same name, likeness of the scans 0.6 to 0.9). So together they are not better than the network alone there; on the tune half they were (98.4 instead of 97.7 %).
- **Exact printing, western cards:** tune 210 of 213 (98.6 %), test 197 of 204 (96.6 %), about 70 ms for the number. At first 195: two photos show that the list was wrong (`dp2-109` prints 119/132, `me2.5-180` prints 113/132), corrected in `miror_cards.jsonl`. Of the seven left, three cards have no picture, three are old reprints whose number at the lower right was not read, and on one a sticker covers the number.
- **Unknown cards:** with the art of a card taken out of the index, 95 % of the photos score below 0.72 (network), and 96 % of the right matches score above. The other 5 % include reprints that are not linked, so the real separation should be better. Good enough for a hint, not for a verdict.
- **Not measured:** the exact set of Asian cards (the list names the western counterpart); custom cards.
- **For phase 5:** link the Japanese reprints (same name and similar scans); read the number at the place `info` knows for the era.


**Decided by the user after phase 4:** all four parts go into *info* (exact card, values from the card data, "possibly custom" as a hint, Asian cards with an uncertain set). The page follows `lab/training/mockup.py` (second version):

- **Two tabs:** *Card* (what was recognised) and *Regions and Values* (today's *Values*, renamed), as these are two separate concerns.
- **Models missing:** no download button in the tab, only a notice that says what is missing and where it is: *Optional models…* in the menu of the connection dot, as in the picker. A button opens that menu.
- **Card pictures** beside the recognised and the similar cards, in the card's language if there is one; pointing at one shows it larger beside the panel. A switch *Side by side* in the toolbar puts the official card next to the user's own instead, and keeps it there. They come from TCGdex (`assets.tcgdex.net`, which allows it), only after the user has switched it on; without it nothing leaves the page, and everything else works. Our own client instead of their SDK ([tcgdex.js](../../src/web/lib/tcgdex.js), wish of the user): low resolution in lists, high only for the comparison and only after the pointer has rested on a card; card data kept for a day; at most two requests at once, and a pause after errors.
- **Your answer:** *Official*, *Custom* or *Artwork* is preselected as the recognition suggests; it counts only once the user confirms it, or chooses another card from the list. It is part of *Save: JSON* and of the library, like the corrected boxes.
- **Foldable:** card data from TCGdex (`api.tcgdex.net`, in the card's language), and links, for now only the card's page at tcgdex.net.
- **Training with the answers:** the user wants confirmed cards to be usable for training. That changes the rule *private photos are never used for training* only for photos confirmed for it; the Miror photos stay for measuring.

**Added by the user on 2026-12-29:**

- **The card alone can be saved,** without judging the boxes. The confirmed card is an answer of its own beside the corrected boxes; confirming it says nothing about the boxes, and the JSON says which of the two was checked. Boxes must not be cleared for that: a removed box means "nothing is printed there".
- **TCGdex not allowed:** no place for a picture at all, as in the first mockup. *No picture* only where TCGdex is allowed and has none. The decision is kept in `localStorage`.
- **Loupe:** a switch that magnifies the same region of both cards, for the comparison side by side.
- **malie.io as a second source of pictures?** Its addresses follow a rule (all 5,069 in the lists we have: set, number, `std`), JPG 0.16 MB. But only English cards since Scarlet & Violet, and its `robots.txt` excludes programs while the site offers the data; its pictures may not be kept by the browser (`no-store`). Asked the user; not built in before the answer.

**Found while building (2026-12-29):**

- **Korean cards** have set and number of the Japanese printing (checked with 70 photos), as TCGdex lists only 239 of them. Photos with a printing in their own language: 42 of 93 Asian ones instead of 20.
- **Simplified Chinese:** `data/tcgmikmoe` has 9,796 cards with pictures, 9,321 of them with the English counterpart (set code and number), so they can be linked exactly. Numbers read on the photos fit (1106/07 = `CBB3C 1106`, 020/072 = `CS6.5C 020`). Not built in: publishing data from it is the user's decision.
- **Japanese cards without a picture** (most of them) are not linked to their western counterpart by the grouping project. They could be linked by translated name, type, HP and attacks.

**For later plans** (to `todo.md` in phase 7): links to other sites (Serebii, Cardmarket …) with correct mapping, for which TCGdex has the product numbers of Cardmarket and TCGplayer; a card browser and search to choose a card that was not suggested, with data of one's own if it is not in the list; training with the confirmed cards.