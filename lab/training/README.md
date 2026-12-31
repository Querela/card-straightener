# Learned models for finding and identifying cards

December 2026, [plan 44](../../docs/plans/44-own-models.md). Question: which small models help `extract` and `info`, and do we have to train them ourselves? This folder has its own environment (torch), the package needs none of it.

## Setup

The open models of [CardCorpus](https://huggingface.co/cardcorpus/pokemon-card-scanner) are compared: detector, number reader, set code reader and language classifier, all Apache-2.0, 22 MB. Its matcher (DINOv3 License) and its index are not used. Model files go to `out/cardcorpus/model/`, the [reference code](https://github.com/cardcorpus/pokemon-card-scanner) (944a278) to `out/cardcorpus/code/scanner/`.

```bash
# the environment (torch, about 1.4 GB); --frozen leaves the lock file as it is
uv sync --frozen --project lab/training
# reference code and models of CardCorpus, both at the state that was compared
git clone https://github.com/cardcorpus/pokemon-card-scanner out/cardcorpus/code/scanner
git -C out/cardcorpus/code/scanner checkout 944a278
uvx hf download cardcorpus/pokemon-card-scanner pipeline.json models/{corner-reader,number-reader}.{json,safetensors} models/{detector,heads}.safetensors models/language-classifier.onnx --revision c2cd3ac13190eb1f5cba0c76a67510bcb017a968 --local-dir out/cardcorpus/model
```

**Not in git:** `out/training/` (card list, vectors, trained weights, 1.4 GB), `out/cardcorpus/` and the pictures in `out/collection/`. They are only in the folder where the training ran. Copy them to go on in another one or before a worktree is deleted; they hold no paths of the project folder. Keep a copy of `out/training/art/art.pt` elsewhere: without it the network has to be trained again.

## Measuring

These repeat the comparisons below. They are not needed for a release.

```bash
# outline: the detector alone, about 2 min
lab/training/.venv/bin/python lab/training/quaddet_eval.py
# outline: our refinement started from it, about 15 min in 2 processes
lab/training/.venv/bin/python lab/training/seeded_eval.py examples normal
# identity: card list, straightened Miror cards (6 min in two parts), then the comparisons
lab/training/.venv/bin/python lab/training/gallery.py
lab/training/.venv/bin/python lab/training/miror_cards.py 0 2 & lab/training/.venv/bin/python lab/training/miror_cards.py 1 2
export PYTHONPATH=lab/collection:lab/layouts:lab/miror:out/cardcorpus/code/scanner
lab/training/.venv/bin/python lab/training/identity_eval.py art phash16
lab/training/.venv/bin/python lab/training/identity_eval.py print 6
lab/training/.venv/bin/python lab/training/exact_eval.py
lab/training/.venv/bin/python lab/training/hash_limits.py
```

**Memory:** `identity_eval.py` once held all pictures at full size (1.4 GB) and was killed. It now opens them at 300 px.

## Outline: QuadDet (1.4M parameters, 5.7 MB)

Alone it finds 123 of 127 annotated cards, with a median corner error of 1.2 to 1.3 %. Not found: image05, image15, image30, foto06. About 0.9 s per photo with 3 threads.

As the start of our refinement, with today's outline where it finds nothing. Corner error, a missed card counts as 100 %. *Close*: edges are searched only near the outline (`prints.CLOSE`).

| | Examples (51 cards): mean | median | over 5 % or missed | Normal official photos (22): mean | median | over 5 % or missed |
| --- | --- | --- | --- | --- | --- | --- |
| `extract` | 3.13 % | 0.86 % | 10 | 30.2 % | 7.0 % | 13 |
| `extract --official` | 2.69 % | 0.61 % | 8 | 14.3 % | 0.76 % | 8 |
| QuadDet, usual search | 1.49 % | 0.35 % | 4 | 1.78 % | 0.86 % | 2 |
| QuadDet, close | 1.25 % | 0.52 % | 2 | 1.41 % | 0.81 % | 1 |
| QuadDet, close, `--official` | 1.09 % | 0.28 % | 2 | 1.39 % | 0.73 % | 1 |

- Clearly better: foto10 18.6 → 2.1 %, image32 13.5 → 0.3 %, foto01's fourth card 15.3 → 1.7 %, foto08's third 10.8 → 2.9 %, overlapping cards of the normal photos.
- foto03 24 → 4.6 %: found, but the refinement does not improve it.
- Worse: foto07 0.6 → 4.3 %, foto05 2.4 → 5.9 %, image13 0.0 → 1.2 %, image10 0.3 → 1.3 %. A rule has to keep today's outline where it is good.
- It was trained on real photos that are not published. Some of the examples come from the web and could be among them; the private photos can hardly be.

## Identity, 622 Miror cards

**Same art.** 93 % of the cards have a picture of their art in the collection. Of these:

| Method | First right | Among the first five | Time |
| --- | --- | --- | --- |
| picture hash (pHash, 256 bits), whole card and art window | 96.9 % | 99.0 % | 4 ms |
| DINOv2-S, whole card and art window | 84.2 % | 92.7 % | 235 ms |

- The hash needs a good outline: corners off by 1 % 96 %, by 2 % 85 %, by 3 % 61 %, by 5 % 21 %.
- With a least similarity of 0.30 (tune half) it answers for 91 % of all cards, and 97 % of the answers are right, cards without a picture included.
- Some wrong answers have a high similarity (up to 0.79). Not examined; missing links between art groups or wrong labels of the app are possible.

**Exact card** (set and number, 417 western cards): the picture alone gives 344 (82 %). Most others have no picture: 30th Celebration (29 cards) and the energies of `sve` (9). On a sample of 71, the picture gives 56, with the number that was read 61. When the number is also searched among cards without a picture, 30th Celebration should follow (its number and total were read right on 3 of 4), not tried yet.

**Exact card, second trial** (`print_eval.py`, 2026-12-29, 213 western cards of the tune half): 209 right (98.1 %), 0.13 s per card. The test half is not looked at yet.

- *Missing pictures* (`missing.py`): 515 English cards since Scarlet & Violet got one from malie.io, 214 of them newly loaded (122 MB). They were the largest group of errors.
- *Asking instead of reading*: the printings of the five most similar arts are known, so the number reader only says which of their numbers is on the card. 6 strips are enough (3 places, 2 scales); all 180 of the authors' version chose no better.
- *Cards without a picture*: a number with total that at least two strips agree on is also searched in the metadata of all cards.
- *Wrong labels*: 6 of the 10 differences were errors of the app that named the photos, such as the energies of `mee`, named `sve`. They and four more energies are corrected in `miror_cards.jsonl` ([lab/miror](../miror/README.md)). Only differences and the energies were checked, so an error that both make stays hidden.
- *Left*: me2.5-261, sma-SV81, swshp-SWSH302 (the picture is not recognised at all) and sm10-108 (no picture, number read as 108/234).

**Language** (sample of 104): 102 right (7.4 MB, 39 ms). The two wrong ones are German.

**Number** (71 western cards of the sample): right on 53, wrong on 18. 2.7 s per card, as it reads 180 strips. The places in `fields.py` would need only a few.

**Set code:** 1.3 s, read on few cards, often incomplete.

**Limits of these numbers:** Miror photos are cut close and lie flat, and the app itself has named the cards. The exact set of the 205 Asian cards is not known, only that of the western counterpart.

## Own art network and recognition (phases 4 and 5)

`art_train.py`: MobileNetV4-small, 128 numbers per card, ArcFace with one class per art, trained on made-up photos of 27,035 scans (`art_photo.py`), 8 min per epoch with 4 threads and 2 loaders. No private photo is used.

- **Collapse:** the first run fell from 63 to 2 % within 500 steps, as Adam also moved the directions of all arts that were not in the batch. They now move by plain gradient steps, and a spot check at steps 0, 100, 200, 400 and each epoch stops a run that gets worse.
- **Result:** epochs 5 and 10 were equal, so it was stopped there. With all corners off by 5 % the right art is still found on 97 % (picture hash: 21 %). The hash is not needed any more.
- **Size:** 6.4 MB, with 8-bit weights 1.7 MB; the same 97.7 % (`export_identity.py`).
- **Links** (`link.py`): 148 groups are reprints the grouping project does not join (same name, rules and drawing); 146 pairs only share the drawing, such as two Snover of different types.
- **Whole recognition** (`identity_tune.py`, tune half): see [card-info.md](../../docs/card-info.md#which-card-it-is).

## Subject of the art, a trial (phase 6)

`subject_train.py`, 2026-12-29: can one small network replace the two open models that find the subject for the line art? MobileNetV4-small with a light decoder, 1.3M parameters, 27 ms per card, taught by both (u2netp and ISNet) on 1,058 cards; labels 55 min, training 16 epochs in 30 min. **Not built in.**

- **The teachers:** both find something on 111 of 1,200 cards, only u2netp on 1,030, only ISNet on 1; nothing on 32, contradictions on 26. So on typical cards ISNet (44 to 176 MB) adds little.
- **Overlap** with both together on 39 cards that were kept apart: own network 0.56, u2netp alone 0.89, ISNet alone 0.25. This is no quality, as u2netp makes up most of "both together", and it is often wrong.
- **By eye** on 40 cards: clearly better on about 10, where the open models take only a part or nothing (Umbreon, Slowbro, Mimikyu V, Kecleon), clearly worse on about 6 (Zacian, Tyranitar, Mewtwo), else alike.
- **Mistake on the way:** ISNet finds nothing on a small scan that is not enlarged smoothly first.
- **Next, if wanted:** masks corrected by hand for some hundred cards, as the network cannot learn from its teachers what they do not know; and all three together, as they fail on different cards.

## New sets and languages: keeping it up to date

**What comes from the grouping project** (`data/collection`, only read, only needed to make the list again): the catalogue (`output/catalogue.sqlite`), and the pictures (`cache/`). The app needs none of it, only `known-cards.npz`. Its code stays there (plan [53](../../docs/plans/53-card-data.md)).

New sets need no training to be recognised: their pictures only have to get into the list. All steps can be repeated and go on where they stopped. The times are for a new set of some hundred cards.

1. **Card list, pictures and art groups,** in the grouping project (`data/collection` points to it). It loads each picture once, at most about 3 per second; its `docs/images.md` has the rules.

   ```bash
   cd data/collection
   # newest card list of TCGdex, then our copy of it (about 2 min)
   git -C cards-database pull origin master && bun src/export-cards.ts
   # list of the pictures there are, then only the missing ones
   uv run pkmn-cards assets fetch && uv run pkmn-cards images fetch
   # image features of the new pictures, then the groups
   uv run pkmn-cards study features && uv run pkmn-cards meta group && uv run pkmn-cards fuse
   # sharp pictures of English cards that TCGdex has none of
   uv run pkmn-cards malie lists && uv run pkmn-cards catalogue build && uv run pkmn-cards malie fetch --missing
   # all in one database; then look at what changed
   uv run pkmn-cards catalogue build && uv run pkmn-cards mapping check
   ```

2. **Make them known here,** with those of malie.io ([rules](../collection/README.md)).

   ```bash
   lab/training/.venv/bin/python lab/training/gallery.py
   lab/training/.venv/bin/python lab/training/missing.py --register
   ```

   The Simplified Chinese cards come from tcg.mik.moe through the catalogue, only if there are new ones. The script reads from the scans how the numbers of a set end (`020/072`), but the reader drops repeated digits: compare the endings it prints for new sets with a card, and enter wrong or missing ones in `curated/number-endings.yaml` of the card data project. When TCGdex has these sets, delete `out/training/chinese.json` and leave this out.

   ```bash
   PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/chinese.py
   ```

3. **What is new, and its vectors.** `status` names the next step.

   ```bash
   lab/training/.venv/bin/python lab/training/update.py status
   lab/training/.venv/bin/python lab/training/update.py vectors
   lab/training/.venv/bin/python lab/training/link.py --register
   ```

4. **Measure.** `measure` compares made-up photos of new arts with those of trained ones and says whether training is needed; the results are kept in `updates.jsonl`. An equal scan with the same name counts as found, as reprints of energies are not linked. `identity_tune.py` repeats the measurement with real photos, which must not get worse.

   ```bash
   lab/training/.venv/bin/python lab/training/update.py measure
   lab/training/.venv/bin/python lab/training/export_known.py
   lab/training/.venv/bin/python lab/training/identity_tune.py
   ```

5. **Only if `measure` says so: train further,** from the present weights with all pictures, 2 epochs (about 20 min). It can be stopped and started again with the same command, and stops by itself if it gets worse. Compare first; the new network is only in use once it is `art.pt`.

   ```bash
   lab/training/.venv/bin/python lab/training/art_train.py train --name art-2 --resume art --epochs 2
   lab/training/.venv/bin/python lab/training/update.py measure --name art-2
   # if it is better: keep the old one, use the new one, make all vectors again (4 min), then step 3 and 4 again
   cp out/training/art/art.pt out/training/art/art-before.pt && cp out/training/art/art-2.pt out/training/art/art.pt
   lab/training/.venv/bin/python lab/training/update.py vectors
   PYTHONPATH=out/cardcorpus/code/scanner lab/training/.venv/bin/python lab/training/export_identity.py
   ```

6. **Release.** Each one gets a new number and is never changed, so older copies of the site go on working ([how to publish](../../docs/publishing-models.md)). The files are published before the change of `models.py` is merged, as the site's build loads them.

   ```bash
   # collects the files and prints their checksums for src/card_straightener/models.py
   lab/training/.venv/bin/python lab/training/update.py release models-2
   ```

**Do new sets need training?** Tried on 2026-12-29: a network trained for 3 epochs without everything first seen since September 2025 (1,178 arts, the whole Mega Evolution series with its new frame; `--until 2025-09-01`). Of 1,500 made-up photos each, it finds 100 % of the arts it knows and 100 % of those it has never seen, with the same likeness (lowest 5 %: 0.80 and 0.79) and the same lead over the next art (0.34 and 0.36). So the list is enough. These are photos made from the same scans that are in the list, so they are easier than real ones; the comparison of the two groups is what counts.

**Another language:** the classifier knows twelve (`LANGUAGES` in `identity.py`). One that is not among them is recognised by art and number only, and the language stays open. Its names come with the card list; the classifier is not ours, so a new language would need training of our own.
