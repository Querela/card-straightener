"""Contact sheet of complete drawings: lines by source and detail, widths by role, printed text left out.

Needs the cache of learned.py and subject.py.
  uv run lab/lineart-eval/mix.py [--mask isnet+u2netp] [card ...]   ->  out/lineart-eval/mix-*.jpg
"""

from __future__ import annotations

import argparse

import cv2
import numpy as np
from common import CARDS, OUT, ROOT, art, borders, drop_short, enlarge, flatten, hysteresis, ink_strength, join, sheet, thin

from card_straightener import layout
from card_straightener.imageio import load_image

CACHE = OUT / "cache"
# detail -> (subject: high, low, shortest line), (background: the same)
DETAIL = {"simple": ((0.45, 0.22, 45), (0.75, 0.45, 160)), "balanced": ((0.30, 0.14, 30), (0.55, 0.28, 80)),
          "detailed": ((0.20, 0.09, 20), (0.30, 0.14, 30))}
GAIN = {"teed": 0.75, "anime": 1.9, "contour": 0.7}  # brings the models' strengths to a similar range


def text_mask(name: str, shape: tuple[int, int]) -> np.ndarray:
    """Printed text on the art (1 = text), from the text detector on the whole card."""
    card = load_image(ROOT / "examples" / f"{name}.png").bgr
    x0, y0, x1, y1 = CARDS[name]
    h, w = shape
    m = np.zeros(shape, np.uint8)
    for b in layout.detect_text(card)[0]:
        pad = 0.25 * b.h
        ax, ay = (b.x - pad - x0) / (x1 - x0) * w, (b.y - pad - y0) / (y1 - y0) * h
        bx, by = (b.x + b.w + pad - x0) / (x1 - x0) * w, (b.y + b.h + pad - y0) / (y1 - y0) * h
        cv2.rectangle(m, (round(ax), round(ay)), (round(bx), round(by)), 1, -1)
    return m


def strength(name: str, source: str, shape: tuple[int, int]) -> np.ndarray:
    s = cv2.imread(str(CACHE / f"{name}-{source}.png"), 0).astype(np.float32) / 255 * GAIN.get(source, 1.0)
    return cv2.GaussianBlur(cv2.resize(s, shape[::-1], interpolation=cv2.INTER_CUBIC), (0, 0), 1.0)


def lines_of(s: np.ndarray, subject: np.ndarray, detail: str) -> np.ndarray:
    (h1, l1, n1), (h2, l2, n2) = DETAIL[detail]
    return np.where(subject > 0, drop_short(thin(hysteresis(s, h1, l1)), n1), drop_short(thin(hysteresis(s, h2, l2)), n2)).astype(np.uint8)


def render(lines: np.ndarray, subject: np.ndarray, widths: tuple[int, int, int] = (7, 4, 2)) -> np.ndarray:
    """Outline of the subject, lines inside it, background; drawn at double size for smooth lines."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))
    rim = cv2.dilate(subject, k) - cv2.erode(subject, k)
    roles = [lines & rim, lines & (1 - rim) & subject, lines & (1 - rim) & (1 - subject)]
    h, w = lines.shape
    out = np.zeros((2 * h, 2 * w), np.uint8)
    for part, width in zip(roles, widths):
        big = cv2.resize(part, (2 * w, 2 * h), interpolation=cv2.INTER_NEAREST)
        d = 2 * width
        out |= cv2.dilate(big, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d)))
    soft = cv2.GaussianBlur(out * 255, (0, 0), 2.2)
    soft = np.clip((soft.astype(np.float32) - 95) * 4, 0, 255).astype(np.uint8)
    return 255 - cv2.resize(soft, (w, h), interpolation=cv2.INTER_AREA)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cards", nargs="*", default=list(CARDS))
    p.add_argument("--mask", default="isnet+u2netp")
    a = p.parse_args()
    rows = []
    for name in a.cards or CARDS:
        img = enlarge(art(name))
        shape = img.shape[:2]
        # ISNet and u2netp miss different subjects, so by default whichever of the two is sure
        prob = np.max([cv2.resize(cv2.imread(str(CACHE / f"{name}-{m}.png"), 0), shape[::-1]) for m in a.mask.split("+")], axis=0)
        subject = (prob > 110).astype(np.uint8)
        text = text_mask(name, shape)
        ink = drop_short(thin(hysteresis(ink_strength(img), 0.18, 0.09)), 30)
        areas = flatten(img, min_area=1500)[0]
        cells = [(name, img)]
        classic = join([ink, borders(areas)])
        found = {"no model, balanced": classic, "teed, balanced": lines_of(strength(name, "teed", shape), subject, "balanced")}
        for d in DETAIL:
            found[f"anime, {d}"] = lines_of(strength(name, "anime", shape), subject, d)
        for title, lines in found.items():
            cells.append((title, render(lines & (1 - text), subject)))
        rows.append(cells)
        cv2.imwrite(str(CACHE / f"{name}-result.png"), cells[-2][1])
    for tag, wide, h in (("wide", True, 300), ("tall", False, 560)):
        part = [r for r in rows if (r[0][1].shape[1] > r[0][1].shape[0]) == wide]
        for i in range(0, len(part), 3):
            sheet(part[i:i + 3], OUT / f"mix-{tag}-{i // 3 + 1}.jpg", h)


if __name__ == "__main__":
    main()
