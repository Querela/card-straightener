# Card info: how a card is recognised

`card-straightener info` ([info.py](../src/card_straightener/info.py)) tells what a flat card shows and where. There is no neural network in it, except in [which card it is](#which-card-it-is): every other part is a comparison with averages, or a small linear model, that `lab/` computed from the local card collection. All of it is NumPy and OpenCV, so it also runs in the browser, and a card takes about 0.4 s.

Two rules apply to every part: *unknown* is a valid answer, and the package holds only edge averages, weights and colour profiles, never pictures.

| Part | Question | Method | Data |
| --- | --- | --- | --- |
| [art.py](../src/card_straightener/art.py) | Which layout, where is the art? | nearest of 83 average edge maps | `layouts.npz`, also for the check of `extract` |
| [borders.py](../src/card_straightener/borders.py) | Which printed border? | nearest colour profile around the card | `borders.npz` |
| [fields.py](../src/card_straightener/fields.py) | Which era, and Pokémon, Trainer or Energy? | linear model over edges | `eras.npz` |
| [fields.py](../src/card_straightener/fields.py) | Where are name, HP, attacks …? | table of places per era, laid on the card, narrowed to the letters | `eras.npz`, table in the code |
| [icons.py](../src/card_straightener/icons.py) | Which type, stage, rule mark, portrait, badge? | masked correlation with average edge maps | `icons.npz` |
| [bars.py](../src/card_straightener/bars.py) | Which bar is at the top of a Trainer or Energy card, and which kind does it name? | masked correlation with average edge maps; the kind by its colour, before Black & White by its letters | `bars.npz`, outlines in the code |
| [rarity.py](../src/card_straightener/rarity.py) | Which rarity symbol, and where? | masked correlation with drawn shapes; number and colour of the stars | table of places and sizes in the code |
| [stamps.py](../src/card_straightener/stamps.py) | Which stamps are on the art? | see [Stamps](approach.md) | `stamps.npz` |

## Why edges

The same frame is printed in eleven colours, one per energy type, as foil, and scanned with different brightness. Where the lines are stays the same. So nearly all parts look at the strength of the edges only: the step of the colour channel in which it is largest, cut off at 40 of 255. The cut-off stops a black letter from counting ten times as much as a frame line. Colour is used where it is the answer: for borders, and as a second opinion for the energy type.

## Era and category

- **Question.** An era is a design with its own places: base (with Gym), neo, ecard, ex-e (the first EX sets, with a dot code at the lower edge), ex, dp (with Platinum), hgss, bw (with XY), sm, swsh, sv (with Mega Evolution).
- **Features.** The maps of the vertical and the horizontal edges, each reduced to 31 × 42 cells: 2,604 numbers, centred and scaled to the same spread, as edges are about a third weaker in a photo than in a scan. That is coarse enough that texts, which differ from card to card, become an even grey, and fine enough to tell frame lines 2 % of the width apart.
- **Model.** Era and category are one answer: there is a class for each pair (`sv/Trainer`), and one weight per cell and class; the class with the highest sum wins. Its lead over the best class of another era tells how sure it is; below 0.05 it is unknown. The weights come from least squares with a penalty for large weights (ridge regression), solved in one step, so there is no training loop and no randomness. Every class counts much the same, however many cards it has.
- **Why one answer.** Until 0.19.1 the category had weights of its own, the same for all eras. But each era has other frames, so what fitted none of them was taken for *Energy*, the cards with the fewest lines: 73 of 128 Pokémon cards on photos whose era was right.
- **Learned for photos.** Each card is learned from seven pictures: the scan, and with each side cut up to 2 % further in or out, blurred, with less contrast, and both. Without the other cuts the era is right far less often on photos, as their outline is never exact. The scans up to HeartGold & SoulSilver are cut 1.8 % tighter than the card, so for them the cuts lie around the edge of the real card; before that, Base Set was taken for Neo after `extract --official`.
- **Why linear.** There are about 7,000 cards to learn from and the frame is always at the same place, so a cell can directly mean "a line here speaks for Black & White". It takes about 65 kB and 5 ms. The nearest layout alone was not enough: 27 of the 83 layouts are shared by several eras.
- **Quality.** On 2,440 scans that were not used: the era is right on 98.7 %, the category on 99.5 %. What is left are mostly twins: trainer cards of Base Set and Neo, and EX with its first sets, share nearly all of their frame. On 622 photos of real cards ([lab/miror](../lab/miror/README.md)), cropped by a fixed margin, both are right on 95 and 96 %; after `extract --official` on 89 and 91 %, as some outlines are wrong. Before (0.19.1): 79 and 65 %, and 77 and 63 %.
- **Sideways.** BREAK and LEGEND cards are printed sideways, their text follows the art. They are a category of their own, are left out of all averages, and give a warning instead of places.

## Places of the texts

1. The table `PLACES` says where an era prints each text, in px of a 600 × 825 card, measured on sample cards.
2. `fit` lays the card on the average edges of its era, by one shift and one scale (up to 18 px and 4 %). Some scans of Sun & Moon are cropped tighter, which would move everything by up to 14 px. On full art few lines are left to compare, and the best fit can be a wrong one. So a large move also has to agree with where the badge, the type and the stage were found: the move or no move, whichever is nearer. If two or more icons were found and neither is within 6 px, `fit_to` searches the scale and shift that bring these icons to where they are. Without any icon the print counts as not moved. Full art often prints the row with the name about 8 px higher than other cards; that row then follows the icon, and the rest stays.
3. In each place the letters are looked for: thin strokes that are darker, or lighter, than their surroundings (a closing minus the picture). Pieces with the size of a letter are joined to blocks. The box goes around the largest block and those near it. Blocks with under 4 % of its ink are specks, except a word of at least three letters in the text of a Trainer card that is not full art: the short last line of a long text. In the attacks only rows with at least three letters count, as the background has spots, and the box keeps the full width because of the energy costs on the left and the damage on the right. In front of artwork, where lines and dots look like letters one by one, a row needs seven pieces of the height of a letter that stand on one line; shorter rows count next to such a one.
4. The HP needs its own way, as the curve of the frame, foil and long names are close to it: the pieces with the height of a digit that stand on one line, from the energy type to the left. Long lines are taken out first. Where the letters HP are small (since Diamond & Pearl), the box always has room for them, by the height of the digits, as artwork easily hides them. The first sets print the HP in red, which differs from the card in colour more than in brightness, so there the Lab channels a and b are searched as well. If nothing there can be an HP (black letters on starry foil), the box is where a two-digit HP usually is, so it can be a few px off.
5. In the EX series Basic and evolved Pokémon have different places. Whether there are letters where evolved ones print their stage tells them apart.

6. The regulation mark has a place of its own beside the set. Scarlet & Violet prints it before the code of the set, Sword & Shield after it: 6 px further right on Japanese cards, whose code is wider than a symbol. The right edge of the mark, a straight line, tells which one it is. Where that is not clear, as always below 500 px width, one box holds both positions.

Nothing is read: these are places, not texts. Known limits: Pokémon of XY *Evolutions*, which imitate the first sets but are taken for XY, get wrong places (its Trainer cards are told by their [bar](#the-bar-of-trainer-and-energy-cards)); on tightly cropped full art some boxes can be a few px off.

## Icons, badges and the 1st edition stamp

- A template is the median edge map of up to 30 cards with the same icon. Pixels that differ between these cards, such as the art behind it, are set to 0 and not compared.
- The match is the correlation over the remaining pixels, tried at every position of a small region. The type also loses points for a wrong colour, as flame and leaf are similar at 20 px.
- Only the templates of the card's era are compared. Before, a template of another era was often nearly as good, and the answer was withheld for lack of a lead.
- An answer needs an agreement (0.6 to 0.7) and a lead over the next name (0.05, or 0.02 if it is very clear). *Stage 1* and *Stage 2* differ in one digit, so between them only the pixels of the digit decide.
- Badges (TAG TEAM, Ancient, Future, Single, Rapid and Fusion Strike), *Delta Species* and the 1st edition stamp are not in the card data. Their templates start from a few known cards, collect all cards that look alike, and are averaged again. Of the stamp only the pixels count that differ from sets that never had one: without that, the template drifted onto the edge of the frame.

Numbers per kind: [lab/icons/README.md](../lab/icons/README.md). Not recognised: the set, whose symbol is only 10 px wide on small images.

## The bar of Trainer and Energy cards

- **What it is.** The plate at the top with the word TRAINER or ENERGY. Every era has its own design, 20 in all, and since e-Card many bars also name the kind (*Item*, *Supporter*, *Stadium* …). The page shows it as *Title bar* in the group *Structure*, together with the rule box. It is only looked for on Trainer and Energy cards: a few Pokémon cards have lines that are nearly as similar.
- **The design** comes from the whole bar, compared with an average edge map per language and kind. The bars of the recognised era come first (agreement of at least 0.5), then all others of the category (0.7). If neither fits, those of the era are tried again turned by 1.5° to both sides (0.45), for photos.
- **The kind** comes from the colour in which it is printed, which is the same in all languages: Supporter red to orange, Stadium green, Item blue, Pokémon Tool purple. On a photo the light has a colour as well, so half of the colour of the plate is subtracted first. Without a clear colour the letters decide, on the pixels in which the kinds of that design differ. It is left out if neither is clear.
- **Before Black & White** the kind is a small word without a colour of its own, whose letters are only 5 px high at 245 px. So it is compared by itself at twice that size, by what is darker or lighter than its surroundings, with the words of all languages in the data (English, French, German, Italian, Spanish, Portuguese, as far as the cards exist). The right word agrees with 0.8 to 1.0, others with at most 0.57; from 0.65 on it counts, with a lead of 0.15. On XY *Evolutions* 0.5 is enough, as full art behind the word disturbs it. From e-Card to HeartGold & SoulSilver the word is in the bar and part of its value. In the first sets, and in *Evolutions*, which imitates them, it stands below the bar beside the name: there it is the entry *Kind* with a box of its own, and the box of the name ends where it starts.
- **It says what is printed,** not what the card counts as: Pokémon Tools of Black & White to Sword & Shield print *Item*, and ordinary Trainer cards of the first sets print no kind, so none is told. The metadata is no help for these: TCGdex lists no kind for Neo and a few wrong ones later.
- **Imitations.** The Trainer cards of XY *Evolutions* and the Gym Badge promos print the bar of Base Set and are otherwise taken for Black & White. With that bar they get the places of the first sets, with an own lower right corner, an own place for the text (which reaches down to the thick black line) and an own art window. Full art cards of this kind get no window. The era in the result stays.
- **Quality** (`lab/icons/bars.py test`, templates from one half of the cards, tested on the other, ten languages): 1,271 of 1,275 bars found on scans, the kind answered on 882 of 941 and wrong on one; softened and cut like photos 1,160 found, 5 of 691 kinds wrong; none on 500 Pokémon cards. On real photos about 70 % are found, the others have strong reflections or a wrong era; 3 of 152 kinds are wrong there (measured before the small words were added). It takes about 15 ms on a Trainer or Energy card, more if the first search finds nothing. Missing: the full art *Brock's Grit* (`xy12/107`), whose word is hardly visible.

## Rarity symbol

- It stands right after the number, on the same line, so once the card is laid on its era the place is known to about 3 px of 600. A longer number (`SV122/SV122`) moves it to the right.
- Circle, diamond and star are so plain that they are drawn by the code instead of averaged from cards. Only their sizes are measured, per era, by which size keeps the three apart best ([lab/icons/rarity.py](../lab/icons/rarity.py)). Wrong sizes cost more than anything else: a slightly large circle beats every diamond.
- Each colour channel is compared by itself, and lighter counts like darker: a white star on a yellow card shows only in blue.
- Before Scarlet & Violet a star says *Rare* for every kind of rare card, Holo, Ultra and Secret alike.
- Since then there are signs of several parts: one to three stars, black, white, golden or in two colours, with a white line or hollow, and the symbols of *Mega Hyper Rare*, *Black White Rare* and the 30th anniversary set. Each is drawn and compared as a whole (`SIGNS`); three stars together are much clearer than each by itself. Two rules keep golden stars apart: with a white line (*Illustration rare*) the ink is darker than the line, and in a hollow star (*Shiny rare*) the line itself is gold. A single coloured star gets no name if a larger sign was nearly found.
- What stays *unknown* or without a box: hollow golden stars on yellow cards in small images, which the eye does not see either, and white or golden stars on art of the same colour.
- *Amazing Rare* is told by its many colours on a card that has one there.
- Japanese cards since Sword & Shield print letters (C, U, RR …), 5 px to the left or 10 px to the right of where the symbols are. These places are left out, as a blurred R is like a circle.
- The box of the number ends where the symbol starts.

Results on random cards of all eras (`lab/icons/rarity.py test`): 600 px images are answered in 92 %, none of 218 wrong; 245 px images, where the symbol is 4 px wide, in 90 %, 1.7 % of these wrong. On the sharp images of malie.io (`rarity.py new`, up to 30 cards per symbol since Scarlet & Violet) every kind is right in all or nearly all cases, except *Illustration rare* (22 of 30 large, 26 of 30 small, the others without a name or not found) and *Mega Attack Rare* (5 of 7). The least agreements were set on part of these cards, and of some symbols only 2 to 12 cards exist. It takes about 20 ms.

## The page

`src/web/info.html` runs the same Python code, on the backend (`POST /api/info`) or in the browser (`browser.info`, Pyodide, no model needed), and gives the same values; [e2e_info.py](../tests/e2e/e2e_info.py) compares them. A dot tells how clear a match is: green from a similarity of 0.7, amber below (`CLEAR` in [values.js](../src/web/info/values.js)); era and category have no such number. The border is the rim outside its box, every other entry is what lies in its box. *Line width* scales the lines of the drawing, as in the picker.

*Presets* (the sliders in the toolbar, `R`) keep what is shown under a name: line width, labels, hidden boxes and groups, *Side by side* and its loupe. They change neither corrections nor the permissions for TCGdex and malie.io ([library.md](library.md#presets)).

### Correcting the boxes

*Edit* changes what a click does: it selects a box, which can then be moved, resized or removed, and missing ones can be added. The page keeps only the corrections, as a list of boxes by name (`layout`, `border`, `type`, `stamp:2`, `text:hp` …; null for a removed one), and lays them over the record ([edits.js](../src/web/info/edits.js)). So the list, the labels and both saved files follow from one place, and the recognised box stays known. The undo history holds these lists; the browser keeps them for the last 50 pictures, by their SHA-256.

The saved JSON has the corrected boxes where the recognised ones were, and `edited` with both: `{"layout": {"from": [...], "to": [...]}}`. `from` is null for an added box, `to` for a removed one. An added icon or stamp has the name null, as nothing is read.

A small preview shows what is in the selected box, also while it is dragged. It takes the room beside the card at the top left, moves to the right if it would cover the box, and lets clicks through, so that every handle stays within reach. The shell is shared with the picker (`createMiniPreview`).

### Test data

*Keep as test data* sends all boxes of the card to the backend (`POST /api/info-boxes`), which writes one record per picture to `data/info-boxes.jsonl` ([boxes.py](../src/card_straightener/boxes.py)): the checked `boxes`, what was `recognised` at that time, version and commit, and the SHA-256 of the file instead of the picture. It says that all boxes are right, not only the corrected ones. The values (type, stage, names) are not confirmed.

When a card is opened, the page first looks for corrections in this browser, and if there are none, for kept test data (`GET /api/info-boxes?sha256=`), so *Reset all* and opening the card again leads back to the kept boxes. A box that was not recognised when the card was kept, but is now, stays as it is: nobody has judged it yet.

```bash
# what is recognised now, compared with the kept boxes; about 0.4 s per card
uv run scripts/info_boxes.py check
```

For each box it gives the largest difference of a side and the shared area, when it was kept and now, and a summary per kind. A box that a person had removed and that is found again is *wrong*. One that is found in addition is only *new*, as it may have been overlooked.

## Which card it is

[identity.py](../src/card_straightener/identity.py), only with the optional models `identity` and `print` (`card-straightener info --identity`, and the tab *Card* of the page). Three small networks give the signs, and a list of about 50,000 cards puts them together:

1. **Picture.** Our own network (1.7 MB) turns the card into 128 numbers that are alike for cards with the same art. They are compared with those of 29,000 pictures. Reprints and translations have the same art, so this gives a few printings, not one.
2. **Number.** The reader does not have to read freely: it says how well six strips of the lower edge fit to each number that is still possible. A number that is read freely also brings in cards the list has no picture of: if the translated name fits, it is that printing.
3. **Language.** A classifier looks at name, text and lower edge.

The three are added up, with weights that hardly matter within a factor of three. Each part has its own certainty: art, printing, language. *Possibly custom* needs a picture unlike all known ones; a number that belongs to another card only supports it, as a wrong reading is common on old cards.

**Reprint or only the same drawing?** Cards are the same if name, type, HP and attacks are the same as well. A Snover of type Grass and one of type Water with one drawing are two cards, and are listed separately.

**Quality** on photos that were used to set the weights (`lab/training/identity_tune.py`): of 213 western cards the art is right on 210, set and number on 208. 188 printings are called certain, none of them wrong. If the card is taken out of the list, 215 of 306 get the hint *possibly custom*.

**Asian cards** depend on the list more than on the networks. On 93 photos the language is right on 92, and 58 get a printing in that language. The user looked up 40 Japanese and Korean cards (`lab/training/asian_check.py`): of the 34 that are in the list, 29 are right, and 20 are called certain, none of them wrong.

- *Japanese:* two thirds of the Asian cards have no picture. They are found by the number that was read, if kind, type, stage and language fit and no known name speaks against it.
- *Korean:* TCGdex has 239 cards. Since Sun & Moon the sets have the codes of the Japanese ones and for Pokémon nearly always their numbers, so a Korean card is named by the Japanese printing, and the page says so. Trainers and energies often have another number (checked with the cards: Premium Power Pro in `M1L` 082, Japanese 081; Jet Energy in `SV8a` 187, Japanese 185). It is certain only if the number was read.
- *Simplified Chinese:* 13,360 cards come from tcg.mik.moe, until TCGdex has them. The page has no picture of them and shows another printing with the same drawing.

**Pictures** come from TCGdex, and with a switch of its own from malie.io, only for cards TCGdex has no picture of (515 English ones since Scarlet & Violet). Both are off until the user allows them ([card-pictures.js](../src/web/lib/card-pictures.js)).
