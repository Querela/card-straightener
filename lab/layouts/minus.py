"""Exact text as card minus frame, compared with the letters that the line art finds (`lineart/text.letters`).

Needs the local card collection and the text detector (`.models/ocr`). About 40 s per kind.

  uv run lab/layouts/minus.py sv Grass

  ->  the numbers, and out/frames/minus-<series>-<type>.png with two of the cards
"""

from __future__ import annotations

import sys
from collections import Counter

import cv2
import numpy as np
from eras import era
from frame import OUT, aligned, boxes, files, frame, helpers, kinds, loosened

from card_straightener.debug import titled
from card_straightener.layout import detect_text
from card_straightener.lineart.lines import ellipse
from card_straightener.lineart.text import fill, letters

TESTED = 10  # cards
PRINTED, EDGE = 28, 12  # difference (0..255) from the frame of a letter, and of its soft edge
WRONG = 30  # difference (0..255) from the empty frame that is still visible after filling
HALO = 2  # px of 600 around the letters


def main() -> None:
    """Flow:
      1. Leave ten cards out and make two frames from the others, half each: one is subtracted, the other one judges.
      2. Lay the ten cards on the frame.
      3. Per card: mark the letters both ways, fill them, and compare the places of the texts with the second frame.
    """
    series, kind = sys.argv[1:3]

    # 1. The frames.
    found = files([c for k, v in kinds().items() if k[:2] == ("en", series) and k[3] == kind and k[4] == "Basic" and k[5] in ("Common", "Uncommon") for c in v])
    design = Counter(era(c) for c, _ in found).most_common(1)[0][0]
    found = [f for f in found if era(f[0]) == design]
    test = found[::max(1, len(found) // TESTED)][:TESTED]
    rest = [f for f in found if f not in test]
    (first, _, _), (second, _, _) = (frame(half, helpers(half)) for half in (rest[::2], rest[1::2]))
    h, w = first.shape[:2]
    second = cv2.resize(second, (w, h))
    u, printed = w / 600, (first[..., 3] > 0) & (second[..., 3] > 0)
    places = np.zeros((h, w), bool)
    for _, (x0, y0, x1, y1) in boxes(test[0][0], False):
        places[round(y0 * u):round(y1 * u), max(0, round(x0 * u)):round(x1 * u)] = True
    places &= printed

    # 2. The cards; with more copies of the frame than cards, the frame is what they are laid on.
    cards = [cv2.resize(loosened(c, cv2.imread(str(p))), (w, h), interpolation=cv2.INTER_AREA) for c, p in test]
    cards = aligned(np.stack(cards + [first[..., :3]] * (len(cards) + 1)))[:len(cards)]

    # 3. The letters.
    halo, rows, numbers = max(1, HALO * u), [], []
    for (card, _), img in zip(test, cards):
        off = np.abs(img.astype(int) - first[..., :3]).max(2)
        core = (off > PRINTED).astype(np.uint8)
        minus = cv2.dilate(core | (cv2.dilate(core, ellipse(3)) & (off > EDGE)).astype(np.uint8), ellipse(halo)) * printed.astype(np.uint8)
        masks = {"nothing": np.zeros((h, w), np.uint8), "letters()": letters(img, detect_text(img)[0], (0, 0, 1, 1), halo), "card minus frame": minus}
        filled = {n: fill(img, m) for n, m in masks.items()}
        left = {n: np.abs(f.astype(int) - second[..., :3]).max(2)[places] for n, f in filled.items()}
        numbers.append([(left[n].mean(), (left[n] > WRONG).mean() * 100, masks[n][places].mean() * 100) for n in masks])
        if len(rows) < 2:
            shown = [(img, card.uid)]
            for n in ("letters()", "card minus frame"):
                shown += [(np.where(masks[n][..., None] > 0, (0, 0, 255), img).astype(np.uint8), n), (filled[n], f"{n}, filled")]
            rows.append(np.hstack([titled(cv2.resize(i, (480, 660), interpolation=cv2.INTER_AREA), t) for i, t in shown]))
    print(f"{series} {kind}: {len(test)} of {len(found)} cards, {w} px")
    for n, (mean, wrong, masked) in zip(masks, np.mean(numbers, axis=0)):
        print(f"  {n:17} mean difference {mean:4.1f}, visible in {wrong:4.1f} % of the pixels, marked {masked:4.1f} %")
    cv2.imwrite(str(OUT / f"minus-{series}-{kind}.png"), np.vstack(rows))


if __name__ == "__main__":
    main()
