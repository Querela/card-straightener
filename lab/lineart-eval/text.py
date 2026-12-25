"""Printed text filled in before the lines are computed, and the anime upscaler.

  uv run lab/lineart-eval/text.py card   ->  out/lineart-eval/text-<card>.jpg (one card per process: memory)
"""

from __future__ import annotations

import resource
import sys
import time

import cv2
import numpy as np
from common import CARDS, OUT, ROOT, art, drop_short, enlarge, hysteresis, informative, join, sheet, teed, thin, upscale4
from mix import CACHE, DETAIL, GAIN, render

from card_straightener import layout
from card_straightener.imageio import load_image

SIDE = 1024


def letters(name: str, img: np.ndarray) -> np.ndarray:
    """Pixels of printed letters with their halo (1): strong thin light or dark strokes inside the detected text lines."""
    card = load_image(ROOT / "examples" / f"{name}.png").bgr
    x0, y0, x1, y1 = CARDS[name]
    h, w = img.shape[:2]
    light = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0]
    out = np.zeros((h, w), np.uint8)
    for b in layout.detect_text(card)[0]:
        # The detector's boxes are tight around the middle of the letters: more room above, below and at the ends.
        px, py = 0.7 * b.h * 88 / 63, 0.45 * b.h
        ax, ay = max(0, round((b.x - px - x0) / (x1 - x0) * w)), max(0, round((b.y - py - y0) / (y1 - y0) * h))
        bx, by = min(w, round((b.x + b.w + px - x0) / (x1 - x0) * w)), min(h, round((b.y + b.h + py - y0) / (y1 - y0) * h))
        if bx - ax < 8 or by - ay < 8:
            continue
        part = light[ay:by, ax:bx]
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, (by - ay) // 2 | 1),) * 2)
        strokes = np.maximum(cv2.morphologyEx(part, cv2.MORPH_BLACKHAT, k), cv2.morphologyEx(part, cv2.MORPH_TOPHAT, k))
        out[ay:by, ax:bx] |= (strokes > 28).astype(np.uint8)
    return cv2.dilate(out, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))


def push_pull(img: np.ndarray, hole: np.ndarray) -> np.ndarray:
    """Fill holes from ever coarser averages of the known pixels (only resize, no `photo` module)."""
    known = (1 - hole).astype(np.float32)[..., None]
    levels = [(img.astype(np.float32) * known, known)]
    while min(levels[-1][0].shape[:2]) > 4:
        c, k = levels[-1]
        size = (max(1, c.shape[1] // 2), max(1, c.shape[0] // 2))
        levels.append((cv2.resize(c, size, interpolation=cv2.INTER_AREA), cv2.resize(k, size, interpolation=cv2.INTER_AREA)[..., None]))
    fill = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)
    for c, k in reversed(levels[:-1]):
        up = cv2.resize(fill, c.shape[1::-1], interpolation=cv2.INTER_LINEAR)
        a = np.minimum(k * 1.0, 1)
        fill = c + up * (1 - a) if k is known else np.where(k > 0.02, c / np.maximum(k, 1e-6) * a + up * (1 - a), up)
    return np.clip(fill, 0, 255).astype(np.uint8)


def lines(img: np.ndarray, subject: np.ndarray, both: bool) -> np.ndarray:
    def of(s: np.ndarray, source: str) -> np.ndarray:
        s = cv2.GaussianBlur(s.astype(np.float32) * GAIN[source], (0, 0), 0.8)
        (h1, l1, n1), (h2, l2, n2) = DETAIL["balanced"]
        return np.where(subject > 0, drop_short(thin(hysteresis(s, h1, l1)), n1), drop_short(thin(hysteresis(s, h2, l2)), n2)).astype(np.uint8)
    a = of(informative(img, "anime"), "anime")
    return join([a, of(teed(img), "teed")], near=13) if both else a


def main() -> None:
    rows = []
    for name in sys.argv[1:]:
        img = enlarge(art(name), SIDE)
        t = time.time()
        fine = enlarge(upscale4(art(name)), SIDE)
        t_up = time.time() - t
        subject = (np.max([cv2.resize(cv2.imread(str(CACHE / f"{name}-{m}.png"), 0), img.shape[1::-1]) for m in ("isnet", "u2netp")], axis=0) > 110).astype(np.uint8)
        hole = letters(name, img)
        t = time.time()
        telea = cv2.inpaint(img, hole, 5, cv2.INPAINT_TELEA)
        t_telea, t = time.time() - t, time.time()
        pulled = push_pull(img, hole)
        print(f"{name}: upscaler {t_up:.1f} s, inpaint {t_telea * 1000:.0f} ms, push-pull {(time.time() - t) * 1000:.0f} ms", flush=True)
        fine = push_pull(fine, hole)
        w = (5, 3, 2)
        rows.append([(name, img), ("text filled: photo.inpaint", telea), ("text filled: core only", pulled),
                     ("anime", render(lines(pulled, subject, False), subject, w)),
                     ("anime + teed", render(lines(pulled, subject, True), subject, w)),
                     ("upscaler, anime + teed", render(lines(fine, subject, True), subject, w))])
        cv2.imwrite(str(CACHE / f"{name}-filled.png"), pulled)
        cv2.imwrite(str(CACHE / f"{name}-final.png"), rows[-1][-1][1])
        print(f"peak {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB", flush=True)
        sheet([rows[-1][:3], rows[-1][3:]], OUT / f"text-{name}.jpg", 860)


main()
