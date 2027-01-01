# Card extraction: how the steps fit together

From a photo to a flat card: what each step does, what it needs, and what it hands on. This page is the map. It explains the ideas and leaves out measurements and special cases; those are in the pages it links to:

| Page | Answers |
| --- | --- |
| [approach.md](approach.md) | every step in detail, with limits, results on the example photos and known problems |
| [outline.md](outline.md) | how the outline is described: lines, bend, corner radius, points |
| [occlusion.md](occlusion.md) | how fingers and stands in front of the card are found |
| [card-info.md](card-info.md) | what the flat card shows: design, icons, texts, which card it is |
| [porting.md](porting.md) | how the same code runs in the browser |
| [lineart-methods.md](lineart-methods.md) | the same kind of map for line art |
| [modules.md](modules.md) | the map of the code: modules, data files, models and the `lab/` scripts that make them |

The command `card-straightener extract`, the backend of the picker and the picker in the browser all run the same Python code ([pipeline.py](../src/card_straightener/pipeline.py)).

## The whole way

Solid arrows are always taken, dashed ones only with an option or in a special case. Rounded boxes are optional helpers.

```mermaid
flowchart TD
  photo[Photo] --> flat{"Already a flat scan?"}
  flat -- yes --> warp
  flat -- no --> signals["Signals: edges, lines, background"]
  signals --> cands["Candidates: many four-sided outlines, each with a score"]
  cands --> choose["Choose one: which rectangle is the card?"]
  choose --> cards["Card list: further cards in the photo"]
  cards --> refine["Refine: each side onto its edge, full resolution"]
  refine --> bend["Bend: how each side curves"]
  bend --> snap["Border snap: sides on the inner border line move out"]
  snap --> print["Level and align by the print"]
  print --> anchor["Corner anchor: side ends onto visible corners"]
  anchor --> warp["Rectify: flat card"]
  warp --> corners["Corner check: verdicts and radius"]
  corners --> out[Card image]
  warp --> analysis["Analysis: numbers and warnings"]
  corners --> analysis

  depth(["Depth map"]) -.-> signals
  depth -.-> cands
  known(["Known card designs"]) -.-> choose
  known -.-> refine
  finder(["Learned card finder"]) -.-> cards
  texts(["Text detector"]) -.-> analysis
  occ(["Occlusion mask"]) -.-> analysis
  warp -.-> occ
  depth -.-> occ
  teed(["Learned edges"]) -.-> occ
  given["Given outline: picker file or earlier run"] -.-> warp
```

It has four parts:

1. **Find** a rough outline in a small copy of the photo: [signals](#signals), [candidates](#candidates-and-their-score), [choice](#choosing-the-card), [card list](#several-cards).
2. **Adjust** it in the full photo: [refine](#refine-the-sides), [bend](#bend), [border snap](#border-snap), [print](#level-and-align-by-the-print), [corner anchor](#corner-anchor).
3. **Make** the flat card: [rectify](#rectify), [corner check](#corner-check).
4. **Judge** it: [analysis](#analysis), [occlusion mask](#occlusion-mask). These never move the outline.

## Where to look at each step

The debug grid comes with `card-straightener extract PHOTO --debug`; the layers are in the picker's *Layers* tab.

| Step | Code | Debug grid | Layer in the picker |
| --- | --- | --- | --- |
| Signals | [signals.py](../src/card_straightener/signals.py) | tiles 2 to 5 | *edges*, *lines*, *foreground*, *contours* |
| Candidates | [candidates.py](../src/card_straightener/candidates.py) | tile 6 | *candidates* |
| Choice | [candidates.py](../src/card_straightener/candidates.py) | `steps.jpg` | *decisions* |
| Card list | [cards.py](../src/card_straightener/cards.py) | `cards.jpg` | *cards* |
| Refine | [refine.py](../src/card_straightener/refine.py) | tile 7 | *refined* |
| Bend | [pipeline.py](../src/card_straightener/pipeline.py), [warp.py](../src/card_straightener/warp.py) | tiles 9 and 9b | in *fit* |
| Border snap, print, corner anchor | [pipeline.py](../src/card_straightener/pipeline.py), [corners.py](../src/card_straightener/corners.py) | `steps.jpg` | *border snap*, *align*, *corner anchor* |
| Final outline | [outline.py](../src/card_straightener/outline.py) | tiles 1, 1b, 1c, `edge_grid.jpg` | *fit*, and the *Edges* tab |
| Analysis | [analysis.py](../src/card_straightener/analysis.py) | tile 11 | *glare* |
| Depth map | [depth.py](../src/card_straightener/depth.py) | tile 8 | *depth* |
| Known designs | [prints.py](../src/card_straightener/prints.py) | – | *known print* |
| Card finder | [finder.py](../src/card_straightener/finder.py) | – | *learned cards* |
| Occlusion | [occlusion.py](../src/card_straightener/occlusion.py) | tile 1d | *occlusion* |

## Terms

- **Working image:** a copy of the photo with at most 1024 px on its long side. Everything is searched there; only the adjusting reads the full photo.
- **Quad:** four corners in the photo, from top left clockwise.
- **Side support:** the share of a side along which there really is an edge, 0 to 1. It is low where something hides the side or the background has the same colour.
- **Outline:** the quad, how each side bends, and the radius of the corners. These three describe the card completely ([outline.md](outline.md#the-outline-of-tile-1b-a-model-not-points)).
- **Card space:** the flat card, 750 × 1048 px by default. Most adjustments measure here, because sides are straight and a width means the same everywhere; the result is mapped back to the photo.

Most limits are shares of the card or the picture, so photos of different sizes are treated alike.

## Lines, not corners

A card has rounded corners, and they are often hidden by a finger or chipped. So corners are never searched first. Every step works with the four **sides**, and a corner is where two of them meet. The picker does the same: you click on edges.

![Two points per edge, lines extended, corners at the intersections](img/outline-edge-lines.svg)

## Part 1: find the outline

### Signals

What can be seen in the picture, before anything is known about cards.

- **Edges:** where the colour changes. The change is measured in Lab, a colour space close to what the eye sees, and the strongest channel counts, so a red card on a green table has an edge even if both are equally bright.
- **Lines:** short straight pieces, joined into long lines where they lie on one.
- **Background:** the outer ring of the photo gives the usual background colours. Each pixel gets a probability of not being background, and a segmentation (GrabCut) makes a clean shape of it.
- **Contours:** the outlines of the shapes in the edges and in the foreground.

### Candidates and their score

Many possible outlines are made in several ways, as each fails on some photos: from the contours, from pairs of nearly parallel lines, and from contours moved onto lines. For the best ones, each side in turn is also placed anew from the other three and the known shape of a card (63 × 88 mm), in case it is hidden.

Each gets one score, a **product** of several terms. All have to be reasonable, and a single bad one pulls it down:

- edges along all four sides, across the side and not along it;
- the shape of a card, after perspective is taken into account;
- background outside, something else inside, and a change of colour between them;
- size and angles;
- sides that end at the corners. An edge that goes on belongs to a table, a box or a stand.

### Choosing the card

A card is full of rectangles: border, art window, text box. And a card can lie in one: a sleeve, a frame, a picture in a screenshot. So the best score is not always the card, and three rules may replace it:

| Rule | When |
| --- | --- |
| Go **outwards** | a larger candidate with parallel sides and edges all around encloses the winner: that one was an inner line of the card |
| Take **one of two** | the winner is two cards side by side, which together nearly have the shape of a card as well |
| Go **inwards** | a clearly smaller, well outlined card lies in the winner: that one was a frame |

The layer *decisions* shows which rule acted.

### Several cards

The other candidates are searched for more cards: well outlined, about as large, and not overlapping one already found. If there are at least two, the found ones are masked and the search runs again, so weaker neighbours get a chance. Every card then goes through parts 2 to 4 on its own. `--cards all`, `--card` and `--at` choose which.

## Part 2: adjust the outline

Each step starts from the outline of the one before. Each records what it measured, what it moved, or why it did nothing. The order matters: bends are measured on straightened sides, the border needs bends to be known, and corners are only reliable when the sides are nearly right.

### Refine the sides

At many points along each side the edge is searched at a right angle to it, in the full photo. A line is fitted through these points so that single wrong ones do not count. There are several rules for which edge to take (the strongest, the outermost, the nearest), and the line with the most edge points on it wins; if it is close, the outermost.

The search reaches further outwards than inwards, because candidates tend to sit on an inner line. That can go too far, onto a sleeve. So the **shape of the card is the referee**: if the result is not 63:88, sides go back while that helps.

### Bend

Cards curl. On the straightened card, the remaining distance between each real edge and a straight line gives a smooth curve per side. The card is then straightened by these four curves, spread evenly over its area, and measured again until the edges are straight.

![Quad, homography, bend profile and corner radius](img/outline-model.svg)

### Border snap

Most cards have a border of the same width on all sides, and that makes it a **ruler**. If two sides show the inner line of the border at the same distance, a side without it probably sits *on* that line. If there is also an edge one border width further out, the side moves there.

This can explain a wrong shape better than the referee before. So the outline without the referee's changes is tried too, and it wins if its shape is right after the snap.

### Level and align by the print

Long horizontal lines of the print (attacks, the row with the weakness) show whether the card is level.

- **Top and bottom half differ:** the outline is wrong. If one of these sides is poorly supported, it is turned until both halves agree.
- **Both are tilted alike:** the print itself is slightly turned on the card, as on some metal cards. If it is clear, the card is turned to level the print (`--align`).

### Corner anchor

A smooth curve cannot follow a single corner that curls up. Where a rounded corner is clearly visible a few pixels beside the outline, the ends of its two sides are bent onto it. The change fades out towards the other corners.

## Part 3: make the flat card

### Rectify

The photo is mapped onto the card shape by perspective and bend. Around the card there can be a margin with the real surroundings, or transparency with rounded corners.

A picture that is **already flat** skips everything before: it has the shape of a card and its corners are transparent or evenly filled. So does a **given outline**, from the picker or an earlier run; it is used exactly as it is.

### Corner check

The template of a rounded corner is laid on each corner of the flat card (not for flat scans). The verdict is *ok*, *hidden*, *cut* (outside of the photo) or *off* (it fits better a few pixels away). If at least three clear corners agree on a radius, the transparent corners use it, as custom cards are often cut differently.

## Part 4: judge the result

### Analysis

Numbers and warnings: tilt, shape, side support, sharpness, glare, parts outside of the photo. With the text detector it also says whether the card looks like a printed one. Warnings have names, so results can be filtered. The full list is in [analysis.py](../src/card_straightener/analysis.py).

### Occlusion mask

What covers the card? Something in front of it changes **both** sides of the outline at the same place. Glare changes only the inside, a different background only the outside. From such places the covered area grows into the card. Clear stands hardly change the colours and are found from edges that cross the outline at a slant.

## Optional helpers

The designs for the check are part of the package; the card finder, depth map, edges and text detector are [optional models](cli.md#optional-models). Everything works without them. Each adds one kind of knowledge that the edges do not have, and each may only do certain things:

| Helper | Knows | Changes | Cannot |
| --- | --- | --- | --- |
| Depth map, `--depth` | what is nearer | adds candidates; supports sides with a step in depth; marks down outlines without one | place a side exactly, as it is blurred |
| Known designs, `--official` | what official cards look like | which candidate is taken, moves it, and which edge a side takes | help with custom cards; may mislead with imitations |
| Check, on by default | how the card would look under each outline | which of the finished outlines is taken; places a side beyond the photo | find an outline that none of the others proposes |
| Card finder, `--card-model` | what a card looks like in a photo | which cards there are, and where to start | place corners as exactly as edges do, so its outlines are refined too |
| Occlusion mask, `--occlusion` | what covers the card | nothing, it only reports | move the outline |
| Learned edges, `--edge-model` | edges of objects, not of texture | which crossing edges count for the occlusion mask | act without `--occlusion` |
| Text detector, models `ocr` | where text is | the note on printed or painted cards | move the outline |

The rule behind it: **knowledge proposes, edges in the photo decide.** A model may say where to look, but the place of a side comes from an edge, except where none is found.

## The picker

The picker is for photos on which the detection fails, and for correcting it. It shares the description of the outline with the pipeline, not only the result:

```mermaid
flowchart LR
  photo[Photo] --> detect["Detection: the steps above"]
  detect --> hint["Hint and layers"]
  hint -- "Adopt: corners" --> points["Points on the edges"]
  hint -- "Adopt: outline" --> guides["Bend and arc guides"]
  clicks[Your clicks] --> points
  clicks --> guides
  points --> lines["A line per edge"]
  lines --> quad["Quad: where the lines meet"]
  guides --> curve["Bend and corner radius"]
  quad --> out[Flat card]
  curve --> out
  quad --> file["Saved outline"]
  curve --> file
  file -- "as JSON, extract --picks" --> same["The same outline in the command"]
  file -- Annotate --> ref["Reference to measure the detection"]
```

- **Points** on an edge give its line, and lines give the corners. A **pin** sets a corner directly.
- **Bend guides** say where an edge curves. They shape the output but do not move the corners. **Arc guides** set the corner radius.
- **The detection** runs on the backend, or in the browser with the same Python code. Without any, picking still works.
- **The output** is made in the page itself, with a copy of the mapping in JavaScript ([bend.js](../src/web/lib/bend.js), [warp.js](../src/web/lib/warp.js)). Tests keep the bend in step with the Python version.
- **The steps of part 2 do not run on your points.** What you place is what you get. The *Edges* tab shows how well it fits.

How its result compares with `extract`, and what its JSON holds, is in [webapp.md](webapp.md#corner-picker), how it uses the outline in [outline.md](outline.md#what-the-picker-uses).

## What happens with the flat card

The result is the input of the other tools: [card info](card-info.md), [print bleed](bleed.md) and [line art](lineart.md). A card that is still tilted or has the wrong border makes them worse, as they look for things at fixed places on the card.

## How we know that it works

- **Benchmark:** the outline compared with corners set by hand, and with generated photos whose corners are known.
- **Regression guard:** outlines that somebody confirmed must not move.
- **Ablation:** each step switched off in turn, to see what it is worth ([ablation.md](ablation.md)).

Details: [approach.md, section 7](approach.md#7-measure-synthpy-scriptsbenchmarkpy-feedbackpy). What still fails is under [known limits](approach.md#known-limits).
