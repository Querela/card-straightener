# Line art: how the pictures are made

This page explains the methods behind line art: what each one computes, in which order, and why. How to use the app and the command, with models and limits, is in [lineart.md](lineart.md). The same kind of page for getting the card out of a photo: [extraction-methods.md](extraction-methods.md).

The values were chosen by eye on a few cards, mostly scans of 245 px width; how they were compared is in the plans ([30](plans/30-lineart.md), [48](plans/48-follow-lines.md), [49](plans/49-shading-analysis.md)).

| Method | Code |
| --- | --- |
| [Preparing the picture](#preparing-the-picture) (size, text, subject) | [steps.py](../src/card_straightener/lineart/steps.py), [text.py](../src/card_straightener/lineart/text.py), [subject.py](../src/card_straightener/lineart/subject.py) |
| [Flat colours](#flat-colours) | [flatten.py](../src/card_straightener/lineart/flatten.py) |
| [Lines](#lines) | [lines.py](../src/card_straightener/lineart/lines.py), [render.py](../src/card_straightener/lineart/render.py), [vector.py](../src/card_straightener/lineart/vector.py) |
| [What the lines enclose](#what-the-lines-enclose) | [planes.py](../src/card_straightener/lineart/planes.py) |
| [Colour by numbers](#colour-by-numbers) | [numbers.py](../src/card_straightener/lineart/numbers.py), [pens.py](../src/card_straightener/lineart/pens.py) |
| [Tones](#tones) | [shading.py](../src/card_straightener/lineart/shading.py) |
| [Light and shadow](#light-and-shadow) | [shading.py](../src/card_straightener/lineart/shading.py) |
| [Planes of the composition](#planes-of-the-composition) | [composition.py](../src/card_straightener/lineart/composition.py) |
| [Basic shapes](#basic-shapes) | [composition.py](../src/card_straightener/lineart/composition.py) |
| [Main lines](#main-lines) | [composition.py](../src/card_straightener/lineart/composition.py) |
| [Card layout](#card-layout) | [skeleton.py](../src/card_straightener/skeleton.py) |
| [Statistics](#statistics), [fringes and specks](#fringes-and-specks), [pipette](#pipette) (only in the page) | [color-stats.js](../src/web/lib/color-stats.js), [colors.js](../src/web/lineart/analysis/colors.js) |
| [Guides](#guides) | [guides.js](../src/web/lineart/guides.js) |

## Terms

- **Area:** connected pixels of one flat colour.
- **Enclosed area:** what the lines enclose, whatever its colour. It is the layer *Enclosed areas* and the base of *Join colours within the lines*. The code calls it `plane`.
- **Plane:** a layer of depth in the *Analysis* picture *Planes*: background, middle, subject.
- **Lab:** a colour space with lightness (L) apart from colour (a, b), in which distances fit what the eye sees better than in RGB. **L** runs from 0 (black) to 100 (white) here. OpenCV stores it as 0 to 255, so some constants in the code are 2.55 times as large.
- **Working size:** the long side of the picture that is computed, 1024 px by default. Lengths and areas in px below refer to it and scale with it, unless stated otherwise.

## How the pictures depend on each other

```mermaid
flowchart LR
  card[Card] --> art[Art without text]
  art --> flat[Flat colours]
  art --> lines[Lines]
  art --> tones[Tones]
  art --> depth[Depth map]
  card --> subject[Subject]
  subject --> lines
  lines --> enclosed[Enclosed areas]
  subject --> enclosed
  flat --> joined[Joined colours]
  enclosed --> joined
  joined --> numbers[Colour by numbers]
  flat --> numbers
  joined --> light[Light and shadow]
  flat --> planes[Planes]
  subject --> planes
  depth --> planes
  planes --> shapes[Basic shapes]
  planes --> main[Main lines]
  lines --> main
```

Card layout, statistics and pipette need only the card itself; the layout also takes a frame set by hand as the art.

## Preparing the picture

1. **Size.** The chosen part of the card is brought to the working size. If that means enlarging it at least twice, a model for drawings (Real-ESRGAN) does it, so lines do not follow the pixels of a small scan.
2. **Text.** A text detector gives the lines of text; only places where the card's layout prints text count. In each, thin strokes that are lighter or darker than their surroundings are the letters, and only those in the most common colour, as a patterned background has strokes too. The letters grow a little to cover their outline.
3. **Filling.** Holes take the average colour of the known pixels around them, first from a very coarse version of the picture, then from finer and finer ones. Text goes before anything is drawn: removing the lines of letters afterwards leaves crumbs.
4. **Subject.** Two models each give a mask. One is good at compact shapes, the other at figures with limbs. Each mask is judged by itself (2 to 90 % of the picture, without specks and small holes), then they are united. On a full card they look only at the art window, as they take the card's frame for a subject. The search runs on the plainly enlarged picture, because the models erred more often on the smooth one. Marks add or remove the object at a point.

## Flat colours

The picture in a few colours, in clean areas.

1. **Smooth** with a bilateral filter (4 rounds): it averages only pixels of similar colour, so shading and texture fade but edges stay.
2. **Find the main colours** (14) with k-means in Lab: it places the colours so that all pixels are as close as possible to one of them. A fixed random seed gives the same result every time.
3. **Give each pixel** its nearest main colour.
4. **Smooth the borders** with a median filter: each pixel takes the middle value around it, which removes strokes thinner than half the filter (9 px, or 5 px with *Small details* at its default). The filter works on the numbers of the colours, not on the colours themselves.
5. **Merge small areas.** The smallest area joins the neighbour with the longest shared border, then the next, until none is below the limit (800 px).
6. **Colour** each area with the average of the original picture in it.

**What stands out may stay.** With *Small details* an area counts as up to 8 times larger than it is, the more its colour differs from *every* neighbour. The pupil of an eye stays. The blurred seam between two colours goes, as it lies between them and so is close to one.

The limit is about size only. A long thin area can be large enough to stay, though it is hard to colour ([to do](plans/todo.md#line-art-and-pens)).

## Lines

Each source gives a map of how strong a line is at each pixel. The settings decide from which strength a line is drawn.

| Source | How it sees a line |
| --- | --- |
| Edges (standard) | A small network (TEED) marks edges. It gives outline and texture nearly the same value, so the result is weighted by how much the colour changes there in a blurred picture |
| Drawing | A network that draws in the style of an illustrator |
| Ink | How much darker a pixel is than both sides, for strokes up to 11 px wide. An edge detector would mark both sides of a drawn stroke, which gives double lines |
| Borders | The borders of the flat colours, as strong as the two colours differ |

*Ink* and *Borders* are on by themselves only if no learned source is there.

From strength to lines, for each source:

1. **Two limits** (hysteresis). A line starts where it is strong and goes on while it is at least weak. So weak ends stay, but weak noise by itself does not. The *Detail* sliders move both limits and the shortest line; subject and background have their own.
2. **Thin** to 1 px, by peeling pixels from the outside without breaking the line (Zhang-Suen).
3. **Drop** short lines.

Then the sources are joined. A line within 5 px of one from an earlier source is the same line seen twice and is left out. Loose ends join another line up to 6 px away.

**Widths.** Lines close to the edge of the subject that also run along it are its outline. The others belong to the inside or the background. Texture that crosses the edge is not the outline; it would make the thick line bumpy.

**Paths for SVG.** The pixels become chains between ends and junctions. Each chain is averaged along its length to remove the pixel steps, reduced to the points that matter (at most 0.45 px off), and drawn as a curve through them. Areas share one border, so there are no gaps between neighbours.

## What the lines enclose

It is the base of *Join colours within the lines* and of the layer *Enclosed areas*. Flat colours alone do not know objects: a green body on a green hill is one area. Lines know the object but not the colour.

![Lines divide the picture into enclosed areas; similar colours join within each](img/lineart-areas.svg)

**Enclosed areas:**

1. The lines, and the edge of the subject where no line runs, are the walls.
2. **Seeds** are the parts at least 7 px away from every wall. Two rooms with a gap of up to about 14 px between them therefore have separate seeds. Rooms too narrow for that get seeds at 3 and then 1.5 px.
3. All seeds grow at the same speed until they meet a wall or each other. The pixels of the walls go to the nearest area.

**Joining the colours:**

1. The flat colours are cut at the borders of the enclosed areas.
2. Within one, the two neighbours with the most similar colour join, again and again, until the difference is too large. The slider sets how large. Lightness counts half, so shades of one colour join before different colours do.
3. Pieces below 150 px always join; they are mostly the seam along a line.
4. The joined area takes the colour of its largest part. An average of different colours would be muddy.

If an outline is open by more than the gap, body and background become one enclosed area, and their colours can join. The layer *Enclosed areas* shows this.

## Colour by numbers

1. The flat or joined colours are reduced to a palette. Similar entries become one. A small striking colour, such as red eyes in a dark picture, gets an entry of its own.
2. In each area the **largest circle that fits** is found. Its middle is the place of the number, its radius the size.
3. An area too narrow for a number joins its neighbour. If it stands out and a pen can fill it (a circle of about 1 mm in print), it stays, and the number stands beside it with a line.
4. The numbers go from light to dark.

**Closest pen.** The difference between two colours is measured with CIEDE2000, a formula that corrects where distances in Lab do not match the eye, mostly for yellows, purples and dark blues. About 1 is just visible; from about 10 on, two colours no longer look alike.

## Tones

The picture in a few greys, to see how light and dark are spread.

1. Smooth as for the flat colours (6 rounds) and take how bright each pixel is, see [below](#greys-from).
2. Find the levels (4) with k-means on the brightness alone, so they lie where the picture has its tones. Even steps made dark cards nearly black. A picture with fewer tones than asked for gets fewer.
3. Clean the areas as for the flat colours, with a limit of 1600 px.
4. Show the levels as greys spread evenly from dark to light, not in their own lightness, else a dark card is hard to read. So the greys give the **order** of the tones, not their exact brightness.

Without levels (*smooth*) it is a black-and-white picture: each pixel as a grey with its own brightness.

*Use the tones as colours* puts these areas in the place of the flat colours, for *Colours and lines* and for colour by numbers. Everything after that is the same, also joining within the lines. Without levels the flat colours become greys.

### Greys from

A grey has only one value, so three have to become one. *Greys from* chooses how:

| Choice | What it does |
| --- | --- |
| Lightness (default) | L of Lab. The pixel values are first turned into amounts of light, then weighed as the eye does (21 % red, 72 % green, 7 % blue), then put on a scale whose steps look equal |
| Strong colours brighter | The eye also takes a strong colour for brighter than a grey with the same light (Helmholtz-Kohlrausch effect). So L gains 0.143 times the chroma, how strong the colour is: the short form of the formula of Fairchild and Pirrotta (1991), used in [papers on grey conversion](https://library.imaging.org/admin/apis/public/api/ist/website/downloadArticle/cic/12/1/art00016) |
| Red, green or blue filter | Only this channel, as with a filter in front of black-and-white film. It is about the look: a red filter makes red things light and blue ones dark |

Left out after a comparison on four cards ([grey.py](../lab/lineart-eval/grey.py)): the weights of photo software (*luma*: 30, 59 and 11 % of the stored pixel values), which changed only 3 to 10 % of a picture in four tones; the plain average, which is less like the eye; and the brightest channel, which is often close to the red filter.

Light and shadow always use the lightness.

## Light and shadow

Marks where a thing is lighter or darker than its own colour, as a hint for a second layer of pen or a white pen.

1. **Base areas.** The flat colours are joined within the enclosed areas as [above](#what-the-lines-enclose), but lightness counts only 0.12. So the light and the dark side of a thing become one area.
2. **Typical lightness.** Each base area has the median of its pixels, which a few highlights do not change.
3. **Difference.** The picture is smoothed as for the tones. Where the smoothed picture is clearly lighter than that, there is light; where it is clearly darker, shadow. *Strength* sets the limit: at 60 it is a difference of about 13 in L.
4. **Clean.** Parts narrower than 7 px and pieces below 250 px go.

The base areas need the lines, so this step comes after them. With the subject as the only border more went wrong in the trials: tree trunks became white and eyes grey.

**What lies below** is a choice of its own and does not change where light and shadow are: the calm base colours, or the flat colours as they are, which already hold part of the shading. Light mixes in 55 % white, shadow takes 60 % of the colour. As hints for paper, light is dots and shadow is hatching, with an outline each; on the page of colour by numbers they lie below the borders and the numbers.

It cannot tell a pattern from shading. The dark stripes of a striped body can count as shadow.

## Planes of the composition

The picture as a few layers from far (light) to near (dark), like cut paper. It is made of the art window, or of a full art card within its border. Lengths scale with that part, so it looks the same however much of the card is drawn. The flat colours and lines below it have fixed settings, those of a new drawing.

1. The flat colours are joined separately in subject and background, with a high setting (70).
2. **How near is an area?** A mix of two hints: 60 % from a model that estimates depth (Depth Anything V2 Small), 40 % from darkness, as dark things often lie in front in drawings (*Depth*). Both are averaged over the area. Without the model only darkness counts.
3. The background is divided into 3 layers with k-means on that value. The subject is always the nearest layer of its own, so there are 4. Without *Subject on its own* everything is divided alike.
4. **Print:** where the [card layout](#card-layout) has text or icons, the picture says nothing about the art. These places do not count above, and take the layer of the nearest place that is not covered. The same is done behind the subject, so that it does not pull on the borders beside it.
5. **Simplify:** each pixel takes the layer that most of its surroundings have. The larger the surroundings, the calmer the shapes.
6. Areas below 2 % of the picture join the neighbour with the longest common border. Then the subject is laid on top, with its outline nearly as it is.

Depth here is only an order, not a distance: the model was made for photos, and many cards look flat to it.

## Basic shapes

An ellipse, box or triangle in place of each large part.

1. Take the connected pieces of each layer above 1.5 % of the picture. With *Shapes from: the lines* these are the joined colours within the enclosed areas instead, which gives more parts, such as head and body.
2. For each, compute three candidates: the ellipse with the same position, spread and direction, the smallest box around it (also turned), and the smallest triangle around it.
3. Keep the one with the best overlap: the shared area divided by the area that either of them covers. With *Also polygons* one of up to 7 corners wins if it overlaps clearly better (by 0.08).
4. Left out are pieces of the background above 40 % of the picture, shapes larger than that, pieces mostly under print, and shapes with an overlap below 0.45: they are arbitrary. The largest piece of the subject always gets a shape.

The far ones are drawn first, each in the grey of its layer.

## Main lines

The few lines that carry the picture.

1. **Candidates** are the borders of the layers of depth, and the lines of the drawing outside of the subject and along its edge. Lines within 2 % of the edge of the picture do not count, as they are mostly its frame, and neither do those under print.
2. Each becomes a path, strongly smoothed (*Smoothness*).
3. They are sorted by length; those from the drawing count 0.8 of theirs.
4. The longest are taken one by one. One that runs mostly beside a line already taken (within about 12 px) is skipped. It ends at 8 lines, or when the next is shorter than 8 % of the long side.

Finding a **vanishing point** was tried and dropped: straight lines outside of the subject were tested for a point where most of them meet. Only one of the six cards passed, with 10 straight lines, and it did not look convincing.

## Card layout

The card as flat areas: border, art window, text, small print, icons and stamps, one colour per kind. Nothing new is searched for it. It draws the places that the recognition of the card already finds ([card-info.md](card-info.md)). On an unknown card it shows only what was found and says what is missing.

- **Order:** large kinds lie below small ones: card, border, art, text, small print, icon, stamp. Without an art window (full art) the art is all that the border leaves. A frame set by hand takes the place of the art window.
- **Names** are in the middle of their area. If something lies there, they move to the place with the most room around it (the largest distance to the edge of what is still visible). Letters are at most 2.4 % of the card's height; if they would be below 0.75 %, the name is left out.
- **Colours** of art, text, icons and stamps can also be told apart with the common kinds of colour blindness; the names help, too.

## Statistics

Computed from the pixels of the opened card, or of the part of it that is drawn. Clear pixels, such as the corners of many scans, do not count; partly clear ones count by their share.

First every colour is counted once. Colours that differ by one step of 255 in a channel are counted together, represented by one that occurs. So everything after that takes about the same time for a small and a large scan (about 0.1 to 0.3 s).

| Diagram | How |
| --- | --- |
| Brightness | Pixels per lightness L in 50 steps. Dark, middle and light are the thirds of the scale |
| Red, green, blue | Pixels per value of each channel in 64 steps |
| Hues | Pixels per hue in 24 steps of 15°. Colours with hardly any colour in them (chroma below 10) have no meaningful hue and count as grey |
| Main colours | Up to 8, with k-means in Lab. The first guesses are colours as far apart as possible, so small striking ones have a chance, but they need 0.1 % of the pixels. Two that end up closer than 4 in Lab become one |

Every pixel belongs to the main colour that is closest to it. The share in the list and the pixels that are highlighted come from the same count. Pointing at a main colour darkens all others on the card, or lightens them if it is itself dark (L below 32), as black could not be told from darkened pixels.

## Fringes and specks

Edges in pictures are smoothed, and compression changes pixels near them. So nearly every colour also appears as thin lines around letters and shapes, which is misleading when it is highlighted on the card.

![Thin parts go first, shapes grow back, small pieces go last](img/lineart-fringes.svg)

1. **Drop what is thinner than a limit:** a pixel stays only if it is part of a square of that size of the same kind (a morphological opening).
2. **Grow back** by the limit less 1 px, only onto pixels that were there before, so corners and rounded edges of real shapes return.
3. **Drop pieces** of connected pixels below the smallest area.

*Smallest area* alone is not enough: a fringe of 1 px around a word can be hundreds of pixels long. Thickness finds it.

The limits mean the same on every scan:

| Limit | Rule | 245 px wide | 750 px | 1500 px |
| --- | --- | --- | --- | --- |
| Smallest area | 0.014 % of the picture; the slider changes the share | 12 px | 110 px | 440 px |
| Thickness | 2 px × square root of (width / 245 px), at least 2 px | 2 px | 3 px | 5 px |

The square root was chosen by comparing seven cards at two or three sizes, with the same shapes in each ([fringes.py](../lab/lineart-eval/fringes.py)). Share of the card that is left out, for a card straightened from a photo:

| Thickness | 245 px wide | 750 px | 1500 px (enlarged) |
| --- | --- | --- | --- |
| always 2 px | 10.4 % | 8.9 % | 7.1 % |
| **square root** | 10.4 % | 10.8 % | 10.4 % |
| in full proportion | 10.4 % | 15.4 % | 15.9 % |

In full proportion, letters and thin highlights that only a large scan shows clearly break up. Always 2 px leaves the edges of printed text. A card with a dense pattern differs more (42 % and 36 %), and small scans that were enlarged lose less than the original, as enlarging makes edges smoother.

- Only the highlighting is cleaned. Diagrams and shares still count every pixel, and a line says how much was left out.
- It is something else than the **tolerance**, which says how *similar* a colour has to be. Fringes are about *where* the pixels are.

Line art does not need this step: its median filter and the merging of small areas have a similar effect. On three cards at most one area per card was up to 6 px thick at the working size.

## Pipette

- **Average of a circle.** The pixels are averaged as amounts of light, not as the numbers in the file, which are not proportional to light. Averaging the numbers makes a mix of light and dark, such as print dots, too dark.
- **Mixed areas.** The pixels are divided into two groups. If their colours are clearly apart (28 in Lab) and the smaller one has at least 15 %, both are shown, as the average is then a colour that is not on the card.
- **Match in per cent:** 100 − 5 × the difference (CIEDE2000). 100 % is the same colour, 55 % the limit from which the legend calls a pen a poor match, 0 % a difference of 20 or more.
- **Sampled area:** a slider in steps that grow, from 1 px to a quarter of the card's width, so it reaches the same circles on small and large scans. A picked colour keeps its own area; the setting for the next ones is separate.
- **Names:** the same list and rule as in the legend of colour by numbers.
- **Same colour on the picture**, and a picked colour in *Statistics*: all pixels with a difference up to the tolerance, then without [fringes and specks](#fringes-and-specks).

## Guides

[guides.js](../src/web/lineart/guides.js). Lines of composition drawn over the art window, or the chosen frame; they do not look at the picture. Most of them are fixed shares of the frame, so they stretch with it. The triangle has its tip in the middle of the top edge. The golden spiral cuts a piece of 61.8 % off the frame again and again, eight times, with a quarter of an ellipse in each; it is stretched to the frame, so it is exact only in a frame of golden proportions. *Spiral section* are the cuts of these pieces. Golden triangles (right angles), radial (equal angles), circle and C-shape (round, 80 % of the shorter side) are computed from the proportions of the frame, as stretching would spoil them. Mirroring swaps the shares, 0 with 1.
