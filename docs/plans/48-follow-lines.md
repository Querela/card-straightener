# Plan 48: colour by numbers that follows the lines

Prompt: [48-prompt.md](48-prompt.md). Status: **done** (2026-12-30, version 0.23.0; second round 0.24.0, see the end). Built in the main working directory without a branch, as plan 47 was still uncommitted there and touches the same files.

## Context

Colour by numbers was made from the flat colours of step 4 alone. Its areas follow shading and texture, so the page can look quite different from the drawing of step 6.

## What changes for the user

A slider *Follow the lines* in step 7 (`--follow-lines`), 0 to 100 %, default 0: the page as before. The more, the more similar colours join within what the lines enclose. Above 0, changes of the subject and the lines keep step 7 in view and change it. How it works: [lineart.md](../lineart.md#join-colours-within-the-lines).

## What the trials showed

Tried on Gastly (EX6 63), Gastly (HGSS4 63) and Gengar (SM9 53).

| Question | Finding |
| --- | --- |
| One colour per enclosed area? | Too crude. Outlines are often open, and then body and background, or a glow and the grey behind it, become one. So clear colour changes always stay, also at 100. |
| Why did HGSS4 fail? | Not because of the subject, which is found well. Body and background are both nearly black, and neighbours with one number were joined. Borders between planes now stay, also with the same number on both sides. The subject's edge closes the outline where no line runs. |
| Which colours join first? | Lightness counts half: shading is mostly lightness, so it goes before other colours do. |
| Which colour does a joined area get? | That of its largest part. The mean of pink and grey was a muddy mauve. |

Areas on the page at a setting of 0 / 50 / 75 / 100: EX6 74 / 31 / 22 / 19, HGSS4 155 / 89 / 57 / 47, SM9 188 / 163 / 134 / 106. At 20 there can be slightly more than at 0, as the lines cut areas before much is joined. Colour by numbers takes up to about 1 s longer per card.

## Implementation

- [planes.py](../../src/card_straightener/lineart/planes.py), new: `planes` (what the lines enclose) and `follow` (joins the colours in it).
- [numbers.py](../../src/card_straightener/lineart/numbers.py): `make(plane=…)` keeps borders between planes. Without it the result is the same as before, so `OUTPUT.lineart` stays.
- [steps.py](../../src/card_straightener/lineart/steps.py): the cached numbers depend on the lines only if they are followed.
- Page: the slider, and `stepAfterChange` knows whether the lines count.

- The layer *Planes* in the *Layers* tab, also a picture of `--debug`: every plane in a colour of its own, which shows where an outline is open. Asked for by the user.

## Second round (version 0.24.0)

The user asked whether the planes would help in earlier steps, too. They can only be made after the lines, so what they can improve is *Colours and lines*, which had the same mismatch.

- **One slider for both**, now *Join colours within the lines* in step 6 (`join_colors`, `--join-colors`; was *Follow the lines* in step 7, `follow_lines`, `--follow-lines`). It does the same in both pictures, so a second one would only repeat it. The old name suggested that it changes the lines. Step 7 links to it.
- Moving it shows *Colours and lines*, unless colour by numbers is in view, as the drawing alone does not change.
- **Planes end exactly at the lines.** `cv2.watershed` put the borders some px beside them, which left fringes of the wrong colour along the outlines. The seeds now grow step by step up to the lines. A rule that joined narrow strips did not remove the fringes and was dropped.
- The areas on the page therefore differ a little from the numbers in the table above.
