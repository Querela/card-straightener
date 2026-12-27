# Card info: how a card is recognised

`card-straightener info` ([info.py](../src/card_straightener/info.py)) tells what a flat card shows and where. There is no neural network in it: every part is a comparison with averages, or a small linear model, that `lab/` computed from the local card collection. All of it is NumPy and OpenCV, so it also runs in the browser, and a card takes about 0.4 s.

Two rules apply to every part: *unknown* is a valid answer, and the package holds only edge averages, weights and colour profiles, never pictures.

| Part | Question | Method | Data |
| --- | --- | --- | --- |
| [art.py](../src/card_straightener/art.py) | Which layout, where is the art? | nearest of 83 average edge maps | `layouts.npz` |
| [borders.py](../src/card_straightener/borders.py) | Which printed border? | nearest colour profile around the card | `borders.npz` |
| [fields.py](../src/card_straightener/fields.py) | Which era, and Pokémon, Trainer or Energy? | linear model over edges | `eras.npz` |
| [fields.py](../src/card_straightener/fields.py) | Where are name, HP, attacks …? | table of places per era, laid on the card, narrowed to the letters | `eras.npz`, table in the code |
| [icons.py](../src/card_straightener/icons.py) | Which type, stage, rule mark, portrait, badge? | masked correlation with average edge maps | `icons.npz` |
| [stamps.py](../src/card_straightener/stamps.py) | Which stamps are on the art? | see [Stamps](approach.md) | `stamps.npz` |

## Why edges

The same frame is printed in eleven colours, one per energy type, as foil, and scanned with different brightness. Where the lines are stays the same. So nearly all parts look at the strength of the edges only: the step of the colour channel in which it is largest, cut off at 40 of 255. The cut-off stops a black letter from counting ten times as much as a frame line. Colour is used where it is the answer: for borders, and as a second opinion for the energy type.

## Era and category

- **Question.** An era is a design with its own places: base (with Gym), neo, ecard, ex-e (the first EX sets, with a dot code at the lower edge), ex, dp (with Platinum), hgss, bw (with XY), sm, swsh, sv (with Mega Evolution).
- **Features.** The maps of the vertical and the horizontal edges, each reduced to 31 × 42 cells: 2,604 numbers. That is coarse enough that texts, which differ from card to card, become an even grey, and fine enough to tell frame lines 2 % of the width apart.
- **Model.** One weight per cell and answer; the answer with the highest sum wins. Its lead over the second one tells how sure it is; below 0.05 it is unknown. The weights come from least squares with a penalty for large weights (ridge regression), solved in one step, so there is no training loop and no randomness. Every era counts the same, however many cards it has.
- **Why linear.** There are about 7,000 cards to learn from and the frame is always at the same place, so a cell can directly mean "a line here speaks for Black & White". It takes 34 kB and 5 ms. The nearest layout alone was not enough: 27 of the 83 layouts are shared by several eras.
- **Quality.** On cards that were not used: the era is wrong on about 1 %, mostly between Sword & Shield and Scarlet & Violet on full art. The category is wrong on 3.5 %, nearly always *Pokémon* for an Energy or a sideways card. A stage, a rule mark or a delta mark that was found corrects it; a card taken for a sideways one also needs an energy type, a rule mark or an evolved stage for that.
- **Sideways.** BREAK and LEGEND cards are printed sideways, their text follows the art. They are a category of their own, are left out of all averages, and give a warning instead of places.

## Places of the texts

1. The table `PLACES` says where an era prints each text, in px of a 600 × 825 card, measured on sample cards.
2. `fit` lays the card on the average edges of its era, by one shift and one scale (up to 18 px and 4 %). Some scans of Sun & Moon are cropped tighter, which would move everything by up to 14 px. On full art few lines are left to compare, and the best fit can be a wrong one. So a large move also has to agree with where the badge, the type and the stage were found: the move or no move, whichever is nearer. If two or more icons were found and neither is within 6 px, `fit_to` searches the scale and shift that bring these icons to where they are. Without any icon the print counts as not moved. Full art often prints the row with the name about 8 px higher than other cards; that row then follows the icon, and the rest stays.
3. In each place the letters are looked for: thin strokes that are darker, or lighter, than their surroundings (a closing minus the picture). Pieces with the size of a letter are joined to blocks. The box goes around the largest block and those near it. In the attacks only rows with at least three letters count, as the background has spots, and the box keeps the full width because of the energy costs on the left and the damage on the right. In front of artwork, where lines and dots look like letters one by one, a row needs seven pieces of the height of a letter that stand on one line; shorter rows count next to such a one.
4. The HP needs its own way, as the curve of the frame, foil and long names are close to it: the pieces with the height of a digit that stand on one line, from the energy type to the left. Long lines are taken out first. Where the letters HP are small (since Diamond & Pearl), the box always has room for them, by the height of the digits, as artwork easily hides them. The first sets print the HP in red, which differs from the card in colour more than in brightness, so there the Lab channels a and b are searched as well. If nothing there can be an HP (black letters on starry foil), the box is where a two-digit HP usually is, so it can be a few px off.
5. In the EX series Basic and evolved Pokémon have different places. Whether there are letters where evolved ones print their stage tells them apart.

6. The regulation mark has a place of its own beside the set. Scarlet & Violet prints it before the code of the set, Sword & Shield after it: 6 px further right on Japanese cards, whose code is wider than a symbol. The right edge of the mark, a straight line, tells which one it is. Where that is not clear, as always below 500 px width, one box holds both positions.

Nothing is read: these are places, not texts. Known limits: cards of XY *Evolutions*, which imitate the first sets but are taken for XY, get wrong places; on tightly cropped full art some boxes can be a few px off.

## Icons, badges and the 1st edition stamp

- A template is the median edge map of up to 30 cards with the same icon. Pixels that differ between these cards, such as the art behind it, are set to 0 and not compared.
- The match is the correlation over the remaining pixels, tried at every position of a small region. The type also loses points for a wrong colour, as flame and leaf are similar at 20 px.
- Only the templates of the card's era are compared. Before, a template of another era was often nearly as good, and the answer was withheld for lack of a lead.
- An answer needs an agreement (0.6 to 0.7) and a lead over the next name (0.05, or 0.02 if it is very clear). *Stage 1* and *Stage 2* differ in one digit, so between them only the pixels of the digit decide.
- Badges (TAG TEAM, Ancient, Future, Single, Rapid and Fusion Strike), *Delta Species* and the 1st edition stamp are not in the card data. Their templates start from a few known cards, collect all cards that look alike, and are averaged again. Of the stamp only the pixels count that differ from sets that never had one: without that, the template drifted onto the edge of the frame.

Numbers per kind: [lab/icons/README.md](../lab/icons/README.md). Not recognised: the set, whose symbol is only 10 px wide on small images.

## The page

`src/web/info.html` runs the same Python code, on the backend (`POST /api/info`) or in the browser (`browser.info`, Pyodide, no model needed), and gives the same values; [e2e_info.py](../tests/e2e/e2e_info.py) compares them. A dot tells how clear a match is: green from a similarity of 0.7, amber below (`CLEAR` in [values.js](../src/web/info/values.js)); era and category have no such number. The border is the rim outside its box, every other entry is what lies in its box. *Line width* scales the lines of the drawing, as in the picker.
