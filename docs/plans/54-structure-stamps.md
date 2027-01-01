# Plan 54: structure (TRAINER / ENERGY bar) and more stamps in `info`

Prompt: [54-prompt.md](54-prompt.md). Status: **done**, except more pictures (phase 5), which wait for the user. Branch `plan/54-structure-stamps` from `main` (08cffe3, version 0.28.0), in the main working directory.

## Progress

- [x] 0. Branch, plan and prompt stored, baseline in `out/plan54/` (not in git)
- [x] 1. Bars: outlines, cut-outs, templates, measurement
- [x] 2. Bars: recognition in `info`. Scans: 451 of 453 found, 269 of 332 kinds answered, none wrong. Softened and cut like photos: 422 found, 221 of 308 kinds answered, 2 wrong. None on 500 Pokémon cards. Real photos (`examples_miror/straight/`): 233 of the 323 that count as Trainer or Energy; the others have strong reflections or a misread era. By colour, 129 of 152 kinds are right there and 3 wrong. 9 % more time on Trainer and Energy cards
- [x] 3. Page: group *Structure*
- [x] 4. Stamps from local pictures: Pokémon League, Pokémon Card Gym, World Championships, Winner, Play! Pokémon, snowflake; 62 of 62 cards not used are found, none of 3,032 others. The general limit was strict enough, so there is none per stamp
- [x] 5. More pictures: no source allows loading them by program, so [lab/stamps/wanted.md](../../lab/stamps/wanted.md) lists what to save by hand. Nothing was downloaded
- [x] 6. Docs, version 0.29.0, outcome

- [x] 7. Follow-up (2027-01-01) after the user's review: kind of older cards, text boxes, stamps from saved pictures; see *Follow-up*

**Resume here:** the user merges (squash). When more pictures are there: [lab/stamps/wanted.md](../../lab/stamps/wanted.md).

All paths are relative to this project unless they start with `../card-data/`.

## Context

`info` recognises era, category, icons, texts and 22 stamps (21 set logos, the anniversary Pikachu). Two things are missing:

- **Stamps** such as *Pokémon League* (Gym Badge promos), *Pokémon Card Gym* (`examples/m-p-168_gastly.webp`) and *Play! Pokémon* (the red and black one).
- **The bar at the top of Trainer and Energy cards**, which looks different in every era and often names the kind (Item, Supporter, Stadium, Special Energy).

Pokémon cards get no new element here: nothing on them is as clear and not covered already.

**Decided with the user**

- New group *Structure* on the page, with the bar and the rule box, which moves there from *Icons* and *Texts*.
- One box around the whole bar; the kind is part of its value (`Trainer, Supporter`) and is left out where it is not printed or not clear.
- All stamps with a usable local picture, and more pictures from the web: check the usage policy and ask before any download.
- Main folder, branch `plan/54-structure-stamps`.

## What the exploration showed

- **Bars.** Trial with median edge maps of the bar, up to 20 cards per class, tested on 12 others per class (era taken from the metadata): agreement of at least 0.6 on 559 of 569 Trainer and Energy cards, and the category is then almost always right. The kind is less reliable (between a half and all right, depending on the era), as the trial compared the whole strip. It needs a comparison of only the part that differs, as for *Stage 1 / 2*.
- **Evolutions.** Most of the misses at Trainer cards are XY *Evolutions* and the Gym Badge promos: they are taken for Black & White, but print the Base Set bar. So bars of all eras must be compared. Their text boxes are wrong today for the same reason (known bug in `todo.md`).
- **Pokémon cards** reach up to 0.85, so the bar is only looked for if the category is Trainer or Energy.
- **Stamps.** The present method works, with your examples as patterns:

| Stamp | Found on | Lowest there | Highest elsewhere |
| --- | --- | --- | --- |
| Pokémon League | 15 cards (`XY202`–`XY210`, `BW100`, energies `bw1/107`–`111`) | 0.80 | 0.40 |
| Pokémon Card Gym | at least 16 Asian `S-P` promos | 0.66 (one pattern for Japanese, Chinese and Thai prints) | 0.50 |

- One local picture each: Play! Pokémon (`svp/101`), snowflake (`SWSH153`). *World Championships* has the same lettering on `SWSH296` and `svp/045`; *Winner* is on `np/11` and probably `np/4`, `np/9`; `basep/2` shows a movie stamp.
- **The metadata is not proof of a stamp**: `np/26` is listed with *Worlds 2004*, but its picture shows none. Every sample has to be looked at.
- **The lab already cuts these things out**, but the detection does not use it. No detection of bars exists yet.
  - `lab/icons/badges.py` has the kind `trainer-bar`: median of aligned cards (`cutouts.common`) and an outline per era. It made 7 bars: Supporter for Sun & Moon and Sword & Shield, *Tool* for Sword & Shield, all four kinds for Scarlet & Violet. Missing: everything before Sun & Moon and all Energy bars. The missing Item and Stadium bars now have 27 to 30 large images each, so a new run should give them.
  - It also cuts out *Pokémon League* from the five Black & White energies, with a measured outline, which the stamp can use as its mask.
  - `lab/layouts/frame.py` made 24 empty Trainer frames (EX to Mega Evolution) in `out/frames/all/`, none for Energy. They help to measure outlines by eye.
  - Large images are there for Trainer cards of all eras, though not of every kind. Energy has few or none for HeartGold & SoulSilver and Sword & Shield (English), e-Card and the special energies; there the small images have to do.
- **The metadata does not say what is printed.** The cut-out *Tool swsh* reads *Item*: these cards print *Item* in the bar. So the kinds are named after the print, and part of the wrong kinds in the trial were right.
- **Your list of stamped cards** (`../card-data/extra-data/Pokemon_ Stamped English Cards Full List.xlsx`, about 2,000 entries, no card pictures) says which stamps are common: League 87 and more with places, Regional Championships 80, Professor Program 62, snowflake 55, Play! Pokémon, Pokémon Center 31, Poké Ball prerelease 26, McDonald's 24, GameStop and EB Games 19 each. It decides the order and the names. Its `pricecharting.com` links are possible sources.

## Steps

One commit per phase, tests green.

**0. Branch and plan.** `docs/plans/54-structure-stamps.md`, `54-prompt.md`, row in `docs/plans/README.md`; with *Progress* and *Resume here*.

**1. Bars: one source for cut-outs and detection.** Extend `lab/icons/badges.py` instead of starting anew:
- Its kind `trainer-bar` becomes `bar`, for Trainer and Energy of all eras. Outlines for the missing designs are measured on the medians and the empty frames, and added to `OUTLINES`; `lab/icons/catalogue.py` shows them. Small images where there are too few large ones.
- The outlines move to one table that the lab and the package share (px of 600 × 825, in the new `src/card_straightener/bars.py`), so box and cut-out cannot differ.
- New `lab/icons/bars.py`, after the pattern of `build.py` (`average`, `half`, contact sheet): edge maps per era, category, language and printed kind, only inside the outline → `src/card_straightener/bars.npz`. For the kind a second map with only the pixels in which the kinds of one era differ. The cut-outs stay in `out/`; the package gets edge maps only.
- Kinds are named after the print; every group is checked by eye on the contact sheet, and mixed ones are split.
- `test`: found, wrong, wrong kind, found on Pokémon cards. Limits are chosen from this. Spot check with few cards first.

**2. Bars: recognition.** `src/card_straightener/bars.py`: `find(card, era)` returns an `icons.Icon` named `Trainer`, `Trainer, Supporter`, `Energy, Special` …
- First the bars of the recognised era, then those of all others with a clear lead. Reuse `icons.Matcher` and `stamps.edge_map`.
- The box is that of the outline from phase 1, moved to where the match lies.
- `info.py`: new kind `bar` in `icons.ALL`, so record, summary, drawing and `boxes.py` get it. If a Trainer card clearly has the Base Set bar but another era, the places of Base Set are used for its texts; the reported era stays. This repairs the Trainer cards of *Evolutions*, not its Pokémon.
- `skeleton.py`: new kind *structure* for bar and rule box, same list in `src/web/lineart/analysis/studies.js`.
- Line art: *Remove icons and labels* would now also fill the bar on full art. Compare before and after on N (`2M6P_Classic_EN_21-2x.png`); keep it only if the result is better.

**3. Page.** `src/web/info/values.js` (`GROUPS`, `ICONS`, `entries`, `notFound`), `edits.js` (`missing`, `startBox`), `icons.js`, colour `--info-structure` in `src/web/ui/base.css`; read `docs/ui-style-guide.md` first. The keys `rule` and `text:rule` stay, so kept test data, presets and corrections remain valid.

**4. Stamps from local pictures.** `lab/stamps/stamps.py`, with `cutouts.common` for the medians and the League outline of `badges.py`. New stamps also become cut-outs in the catalogue:
- Groups with several cards: League, Gym (one pattern per print if one is not enough), World Championships, Winner. Find further cards with the first pattern, look at them, then average.
- Single pictures (Play! Pokémon, snowflake): outline given by hand, stricter limit per stamp, saved in `stamps.npz`. Listed in the README as made from one card.
- `lab/stamps/check.py`: new stamps, all languages, and Trainer / Energy cards among the others. A stamp that cannot be told apart safely is left out and listed.
- Line art's *Remove known stamps* gets the new ones by itself; check League and Gym by eye.

**5. More pictures: stop and ask.** From the list and the catalogue: which common stamps lack pictures, and how many are needed (about 3 to 5 each). Read terms and `robots.txt` of possible sources, then present options with number of requests, rate, size and run time. **No download before the user agrees.** Downloads belong to `../card-data`, with its caching and rate limits. Saving pages by hand is always an alternative. If nothing suitable is found, the plan ends without this phase. New pictures then go through phase 4.

**6. Finish.** `docs/card-info.md`, READMEs in `lab/`, help text of the page, `README.md` where stamps are listed; `docs/plans/todo.md` (kind of Trainer card done, *Evolutions* only for Pokémon left, missing stamps). Version 0.29.0 in `pyproject.toml`, `__init__.py`, `uv.lock`. Outcome in the plan, then ask how to merge.

**Not in this plan:** importing the stamp list into the catalogue. It does fit better in `card-data`, where it can be matched to cards and compared with TCGdex's `stamp` field; I add it to `../card-data/docs/plans/todo.md`. Also not: reading the text of a stamp (year, place, *Staff*).

## Verification

- **Your examples:** Gastly → *Pokémon Card Gym*; Gym Badge `XY203`–`XY210` → *Pokémon League*, bar `Trainer` and right text boxes; `EN_5` and `EN_21` → bar, and still Pikachu; `281596` and `787895` → `Energy`; `svp/101` → *Play! Pokémon*. Also your Image 2, if it is part of a photo of a whole card.
- **Numbers:** `lab/icons/bars.py test` and `lab/stamps/check.py`. Goal: bar found on at least 95 % of the Trainer and Energy cards not used, under 1 % wrong; no stamp on cards without one. Also with the softened and differently cut views of `eras.py`, and by eye on kept photos in `examples_miror/straight/`.
- **Nothing else changes:** `uv run scripts/info_boxes.py check` before and after; time per card (now about 0.4 s) should grow by less than 10 %.
- **Tests:** new `tests/python/test_bars.py` and `test_stamps.py` (each template recognises itself, nothing on noise), `test_info.py`, `tests/web/info.test.js`, `tests/e2e/e2e_info.py` (page and backend agree, new group).
- `uv run scripts/run_tests.py --since HEAD` while working. Before finishing the complete `uv run scripts/run_tests.py` and the browser checks `e2e_info`, `e2e_lineart`, `e2e_gallery` through the same runner, which runs parts side by side as memory allows.

## Outcome

**Title bar.** `info` finds the bar of Trainer and Energy cards in 20 designs and names the kind where it is printed. Numbers per kind of picture are under *Progress* and in [card-info.md](../card-info.md#the-bar-of-trainer-and-energy-cards). The goal of 95 % is reached on scans (451 of 453), not on photos (233 of 323).

**Stamps.** Six new ones. All 62 cards with *Pokémon League* or *Pokémon Card Gym* that were not used for the patterns are found, and none of 3,032 other cards gets a stamp. *World Championships*, *Winner*, *Play! Pokémon* and the snowflake are known only from the one to four cards that they were made from.

**Different from the plan**

- The kind comes first from its colour, not from the letters: the colour is the same in all languages.
- A second search with the bar turned by 1.5°, for photos. It was not planned; the first test on real photos found only 208 of 323.
- The colour of the light is partly taken out before the kind is read. That lowered the wrong kinds on photos from 10 to 3 of 152.
- *Evolutions* Trainers got places of their own for number, set and rarity, as only the upper part is like Base Set. After a report that the text box ended too soon, also for the text and the art window; the short last line of a long text now counts on Trainer cards of all eras.
- No stricter limit for stamps from a single picture: other cards agree with them no more than with the others.
- The stamp *Pokémon League* is on 57 local cards, most of them in ordinary sets, not on 15. The metadata does not show that.
- *Worlds 07* and the stamp of the first movie are left out, each being on one card only.

**Follow-up (2027-01-01),** after the user had looked at the result:

- *Kind* before Black & White, in the bar or beside the name. The colour does not help there and the letters were too small at 245 px, so the word is compared by itself at twice that size.
- Languages: the user agreed to load 2,657 small Trainer and Energy images (fr, de, it, es, pt; 41 MB) from TCGdex into card-data. Kinds answered on scans rose from 269 of 332 to 882 of 941, over ten languages.
- Text boxes of Trainer cards began too low on e-Card to Diamond & Pearl and took in the header of Pokémon Tools on Black & White and Sword & Shield. The places are corrected, and a line that runs in from above no longer counts. Boxes that touch the upper edge of their place: 20 → 4 (dp), 26 → 1 (bw), 9 → 0 (ex), 15 → 3 (swsh) of 1,443 cards.
- Seven more stamps (Battle Road, Prerelease, golden snowflake, Pokémon Center, GameStop, EB Games, McDonald's), better ones for *Winner* and the snowflake. They cover only icon and letters, as the user asked, not a rectangle. Their limits are lower than the general one, each set above the best of 29,320 other pictures.
- Found while checking: straightened cards are 1.5 % taller than the pictures of the patterns, which pushed *GameStop* below its limit on a card it was made from. Stamps near their limit are now compared in both shapes.

**Open:** see *Card info* in [todo.md](todo.md).
