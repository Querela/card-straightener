# Icons on cards

December 2026, phase 3 of [plan 34](../../docs/plans/34-frames-icons.md). Question: which printed icons can be told from a flat card image? The result, [icons.npz](../../src/card_straightener/icons.npz) (about 430 kB), holds average edge maps and no pictures; [icons.py](../../src/card_straightener/icons.py) compares a card with them, about 45 ms per card.

Measured on cards that the templates were not made from. "Wrong" is the share of the answers, "on others" are answers on cards that have no such icon.

| Kind | Answered, 245 px | Wrong | On others | Answered, 600 px | Wrong |
| --- | --- | --- | --- | --- | --- |
| Energy type | 95.6 % | 0.2 % | 1.2 % | 95.6 % | 0.4 % |
| Stage (Basic, Stage 1, Stage 2, VMAX, VSTAR, MEGA, BREAK …) | 96.0 % | 0.4 % | 0.2 % | 93.7 % | 0 % |
| Rule mark (V, VMAX, VSTAR, ex, EX, GX) | 97.9 % | 0 % | 0.2 % | 97.2 % of 71 | 0 % |
| Portrait of the trainer (Journey Together, Destined Rivals, Ascended Heroes) | 86.5 % of 74 | 0 % | 0 % | 86 % of 7 | 0 % |
| Gym leader (Gym Heroes, Gym Challenge) | 96.7 % of 90 | 0 % | 0 % | 80 % of 15 | 0 % |
| Ancient, Future | 71 of 71 | 0 | 0 | | |
| Delta Species | 93 of 93 | 0 | 0 of 380 | | |

"On others" counts only cards of eras that print this kind of icon. Until 2026-12-27 it counted all cards, and that hid a real error: *GX* was reported on half of the ordinary Sun & Moon cards (see the next point but one). The 1st edition stamp has no metadata; it is never found on sets that did not have it (Base Set 2, Legendary Collection, promos), and on nearly all cards of the others.

- **Rarity symbol:** `rarity.py`, December 2026. Drawn shapes, no templates from cards; numbers and method in [docs/card-info.md](../../docs/card-info.md#rarity-symbol). First sizes set by eye gave 9 % right for the diamonds of Black & White, fitted ones all. The signs since Scarlet & Violet were measured on 104 sharp images loaded for this (`lab/collection/malie.py`): only there could one see that shiny stars are hollow. Most of what looked like misses are cards without a symbol (Southern Islands, Dragon Vault, promos) for which TCGdex names a rarity.
- **Only the drawings of the card's era are compared** (`fields.py` recognises it), and an icon found exactly at its known place may be a little less clear.
- **Wrong images in the collection.** 154 Japanese cards (SM10, SM12, SV10, neo4 and others) had the image of the English card with the same number, as the ids of the sets differ only in upper and lower case or not at all. They taught the templates wrong names, and are now left out by [common.py](../collection/common.py). The metadata has errors as well: 20 promos without *GX*, Japanese V without a suffix. There the name of the card decides.
- **Most of the wrong answers are errors in the metadata.** TCGdex lists Japanese VSTAR cards as VMAX and a Darkness *Charizard ex* as Fire, and some Japanese V cards and promos have no type or suffix. The pictures show that the answer is right. `build.py test` writes the doubtful ones to `out/icons/doubtful-<kind>.json`.
- **Not in reach: the set.** Its symbol is about 10 px wide. On small images 36 % were right (54 % for the early sets, with the symbol below the art); on large images, compared with TCGdex's own symbol files, 34 %, and 60 % if the series is known. Where few answers are wrong, only a fifth of the cards get one. The printed number (`ocr.py`) is the better way.
- **Stamps are not in the metadata's pictures.** Staff, snowflake and Poké Ball League cards are listed as variants of an ordinary card, and its picture shows the ordinary card. So most stamps come from pictures saved by hand, see [lab/stamps](../stamps/README.md).
- **Stage 1 or Stage 2** differ in one digit, so only the pixels of the digit decide. Before HeartGold & SoulSilver it is too small (one in four was wrong), and the answer is *Stage 1 or 2*, as wherever the digit is not clear. EX series cards print the stage beside the art; they get no answer.
- **Templates of nothing** (`-`): what cards without an icon have at that place, so that it is not taken for one.
- **Templates that show the frame** instead of the icon fit cards of all types. They hardly showed in the test and gave wrong types on photos and anniversary cards, so `build.py` now drops type templates that fit other types.
- **The energy type on energy cards** is often answered as well, and rightly for basic energy: they print it at the same place.
- **Own photos:** on the flattened example cards and scans all answers are right, but many cards get none, as fan cards draw their icons differently.
- **Cut-outs** (`cutouts.py`, transparent PNG): the picture is the median of up to 24 cards of as many energy types as possible, as everything that does not belong to the icon differs between them. Finding the outline in the picture was not reliable (feedback of the user, 2026-12-26: cut off, shifted, background left), so outlines are given per era and only moved by a few px to the nearest edges: a disc for the energy types, a drawn shape for labels and rule boxes. Before Sun & Moon the stage stands on the frame without a label of its own, so only its letters are cut out, in one colour. A portrait is its badge plus what only this trainer's cards have around it. "sharp" in a name: from the larger images of malie.io.
- **Badges, rows, bars and set marks** (`badges.py`): most are cut without a drawn outline. They are printed on cards with other art or colours behind them, so what is the same on all these cards belongs to the mark. That works for Ancient, Future, Tera, Mega, the strikes and the set codes. An outline is given where the border of the card touches the mark (TAG TEAM, the row of weakness, resistance and retreat, the bars of Trainer and Energy cards) or where old scans differ too much in colour (Poké-POWER, Poké-BODY, *Ability*, Prism Star). ACE SPEC and the promo marks are cut by their contrast to what is behind them. Badges whose place differs, such as *Ability*, are found by their likeness to one sample. In the rows the symbols, and in the Mega banner the name, are covered with the colours beside them.
- **Title bars** (`bars.py`, plan 54): templates for [bars.py](../../src/card_straightener/bars.py), which finds the bar on a card. The outlines (`DESIGNS`) are shared with the cut-outs of `badges.py bar`, 43 of them, some from small images. Groups are named after what is printed, looked up on the medians: the metadata calls *Tool* what prints *Item* until Sword & Shield, and some promos and energies are listed wrongly (`WRONG`). The small words before Black & White are cut out by themselves (`build_words`); cards of Neo with a kind, which the metadata does not name, are listed in `PRINTED`. French, German, Italian, Spanish and Portuguese come from the 2,657 small images that card-data loaded for this. Numbers in [docs/card-info.md](../../docs/card-info.md#the-bar-of-trainer-and-energy-cards).
- **Missing cut-outs:** the row before Sun & Moon, whose labels stand directly on the frame. Rarity symbols: `checklist.py`. *Play! Pokémon Prize Packs*: neither TCGdex nor malie.io has a picture with their coloured stamp, only the metadata names it (`player-rewards-program`, 204 cards).
- **Set symbols before Scarlet & Violet** (`symbols.py`): two versions. TCGdex's files are clean, but drawn anew, and some leave out details: the palm tree of Southern Islands has no lines on its trunk, the pyramid of Neo Discovery another top. For these two (`REDRAWN`) nothing of the file is used, not even its outline: all 18 large cards of Southern Islands give a picture that is clear enough to trace. The other version is the median of the prints on up to 20 cards; it is right, but only about 35 px large. The card lists have no set symbols. Without a print: POP, Shining Legends, Dragon Majesty and four others, of which there are fewer than three large images.
- **As SVG** (`vectors.py`): both versions traced, and one between them, which is the one to use: the file, corrected only where the print clearly differs from it. To compare them, the file is blurred until it is as soft as the print. The overview shows all four next to each other, with the likeness of file and print. The file of *Ruby & Sapphire* (`ex1`) is itself damaged on the right.
- **Set codes as SVG** (`codes.py`): averaging and tracing the letters of the English cut-outs gave uneven edges, as they are only 13 px high, and similar free fonts were visibly different in *C* and *G* (feedback of the user, 2026-12-27). The codes of the Simplified Chinese sets use the same font three times as large, so the outlines are traced from those and cleaned into lines, corners and even curves; width, height, place and the thickness of the strokes are measured on the English cards: each letter is laid over all its prints, and the edges of its strokes are moved until the difference is smallest (idea of the user). Lines stay straight, corners sharp and curves smooth, so the blur of the prints does not get into the shape; letters with one or two prints are held closer to the traced shape. The *G* is drawn by hand on its only, blurred sample. The *C* is drawn as well, as the Chinese one is more closed than the English prints (noticed by the user): its arms open inside. Only in 30C it is more closed, by eye and by the difference to the print, so that code has its own form (`OTHER`). How far they open is a judgement by eye, as the prints are too small to decide it: the difference to them is about the same as with the traced one, and only outer edges that spread too are clearly worse. T, K and W are not among them, and R and 3 only blurred: these come from the free font Oswald. The gaps are those of a font: each letter has its own room on both sides, estimated over all codes, as single gaps are too small to measure. Since Mega Evolution the three large letters are set 1.16 times as wide as in Scarlet & Violet, at the same height, while the small *EN* is the same (noticed by the user, on the *C* of ASC and SCR); crowded codes (MEP, SCR, BLK) are up to 10 % narrower than their series. Equal gaps and one width per letter fit worse: mean difference to the prints 0.056 of 1, now 0.042. Codes of new sets of the series belong into `MEGA` in the script. The large pictures are from [tcg.mik.moe](https://tcg.mik.moe/cards), saved by the user to `data/collection/extra-data/cardlists/`; its robots.txt excludes Claude, so do not load anything from there. Whether that site has them from the publisher is not known.

- **Catalogue** (`catalogue.py`): a local page, `out/catalogue/index.html`, with all frames, cut-outs, set symbols, set codes, borders and own cards, filtered by kind, era and type. `--frames` first makes the frames of all kinds with 20 or more common and uncommon cards (146, 25 min or more in four processes, 100 MB).

```bash
# templates from all cards -> icons.npz, contact sheets out/icons/<kind>.jpg (about 40 s, the first time 1 min more and 0.9 GB in out/)
uv run lab/icons/build.py
# templates from half of the cards, and the test on the other half (about 1.5 min together)
uv run lab/icons/build.py half
uv run lab/icons/build.py test
# the same on large images (45 s, needs the half templates)
uv run lab/icons/large.py
# badges, 1st edition stamp and Delta Species, which the metadata does not name; always after build.py (1 min)
uv run lab/icons/marks.py
# rarity and energy symbols as vectors, from the card list PDFs in data/collection/extra-data/cardlists/ -> out/icons/cutouts/vector/
uv run lab/icons/checklist.py
# rarity symbols: how often they are right, on random cards (1.5 min); with `sizes` instead of `test`: the sizes of the shapes per era
uv run lab/icons/rarity.py test
# the same for every symbol since Scarlet & Violet, on the images of malie.io (1 min)
uv run lab/icons/rarity.py new
# transparent PNG files -> out/icons/cutouts/, overviews out/icons/cutouts-<kind>.png (about 20 s)
uv run lab/icons/cutouts.py
# bars of Trainer and Energy cards -> bars.npz, contact sheet out/icons/bars.png (about 1.5 min)
uv run lab/icons/bars.py
# templates from half of the cards, and the test on the other half (about 3 min)
uv run lab/icons/bars.py test
# badges, ability marks, rows, title bars, set codes, regulation marks -> the same folder (about 1.5 min; or name some kinds)
uv run lab/icons/badges.py
# set symbols before Scarlet & Violet: TCGdex's drawing and the print on the cards (about 45 s)
uv run lab/icons/symbols.py
# both, and one between them, as SVG and PNG of 1000 px (about 1 min; or name some sets)
uv run lab/icons/vectors.py
# set codes such as SVP EN as SVG and PNG, after badges.py (15 s; needs the page of tcg.mik.moe in data/collection/extra-data/cardlists/, otherwise all letters are from Oswald, which is loaded once, 170 kB)
uv run lab/icons/codes.py
```

The official card lists (PDF) are saved by hand in the browser, as the site checks for bots. From Scarlet & Violet on they contain the symbols as drawings; older ones use a symbol font.

## Fonts on the cards

Researched on 2026-12-26 for own cards; the sources are fan pages, not the publisher: [Know your Pokémon TCG fonts](https://pokemonaaah.net/news/2026/04/know-your-pokemon-tcg-fonts/), [list of fonts](https://pokemonaaah.net/art/fonts/), [Instructables](https://www.instructables.com/How-to-Make-a-Custom-Pok%C3%A9mon-Card/), [DeviantArt](https://www.deviantart.com/nepheskhaim/art/Pokemon-Card-Font-1291065154).

| Text | Font |
| --- | --- |
| Names, attacks | Gill Sans Condensed Bold; partly Gill Sans Nova since Diamond & Pearl |
| Rules, effects | Gill Sans Regular |
| Line below the art up to Gym, "Evolves from" | Gill Sans Bold Italic |
| Set codes since Scarlet & Violet | not in the sources; looks like Futura Condensed Extra Bold |
| HP, and damage since Diamond & Pearl | Futura Heavy; illustrator and number in its italic before |
| Pokédex text | Sanvito (Diamond & Pearl to XY), Optima (since Sun & Moon) |
| Line below the art, number since Diamond & Pearl | Frutiger |
| "TRAINER" of the first sets | Bauhaus |
| Japanese | Shin Go, Midashi Go MB31, Gothic MB101 |

All of these are commercial. The font of the energy symbols was never released; Essentiarum TCG is a fan's version.

The scripts use two processes on purpose: more did not fit into 6 GB of memory. Frames, icons and portraits are the publisher's artwork: the cut-outs stay in `out/`, for private use.
