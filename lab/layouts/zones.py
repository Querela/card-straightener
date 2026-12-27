"""Art window and text zones of every layout found by cluster.py.

  uv run lab/layouts/zones.py text [part parts]   text zones, cached (slow: the detector on 10 cards per layout)
  uv run lab/layouts/zones.py                     ->  out/layouts/zones.json, zones.jpg
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener import layout
from card_straightener.debug import titled
from card_straightener.art import STRONG

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, OUT, H, W, load

GRID = (21, 30)  # text zones: columns, rows
CARDS = 60
# Checked by eye on zones-*.jpg. Full art: the box stopped at a text row or in the art. Strict: framed, but
# the art has common edges of its own (energy symbols, circles), so only a line along the whole side counts.
# The numbers belong to one run of cluster.py; check them again after a new run.
FULL = {1, 6, 14, 23, 24, 25, 34, 37, 41, 42, 48, 50, 51, 52, 53, 56, 58, 59, 61, 64, 66, 67, 70, 71,
        73, 74, 75, 76, 77, 78, 81}
# Set by hand: the art runs over the frame. Pokémon ex has a window without side lines; V and VMAX reach
# the card's narrow border and end above the weakness bar, VMAX and VSTAR art also goes behind the name.
BY_HAND = {**dict.fromkeys((12, 26), (0.048, 0.102, 0.955, 0.479)), **dict.fromkeys((22, 29, 44), (0.035, 0.095, 0.962, 0.855)),
           **dict.fromkeys((18, 39, 54, 65), (0.025, 0.015, 0.975, 0.855)),
           # Base Set trainer: the line under the banner is not the window. Prism Star: black pieces beside the art.
           11: (0.102, 0.232, 0.898, 0.552), 82: (0.086, 0.107, 0.903, 0.431)}
STRICT = {32, 38, 46, 57, 60, 68, 69, 80}
INFO = json.loads((OUT / "clusters.json").read_text())


def sample(k: int, n: int) -> list[np.ndarray]:
    files = INFO[k]["cards"]
    return [load(COLLECTION / f) for f in files[::max(1, len(files) // n)][:n]]


def text_zones(k: int) -> np.ndarray:
    """Share of the cards that print text in each cell; text as large as artwork lettering does not count."""
    heat, cards = np.zeros(GRID[::-1], np.float32), sample(k, 10)
    for c in cards:
        m = np.zeros(GRID[::-1], np.float32)
        for b in layout.detect_text(c)[0]:
            if b.h < 0.075:
                x0, x1 = int(b.x * GRID[0]), int(np.ceil((b.x + b.w) * GRID[0]))
                m[int(b.y * GRID[1]):int(np.ceil((b.y + b.h) * GRID[1])), x0:x1] = 1
        heat += m
    return heat / len(cards)


def lines(k: int) -> tuple[np.ndarray, np.ndarray]:
    """Mean strength (0..1) of the vertical and the horizontal edges."""
    out = [np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)]
    cards = sample(k, CARDS)
    for c in cards:
        for o, d in zip(out, ((1, 0), (0, 1))):
            o += np.minimum(np.abs(cv2.Sobel(c, cv2.CV_32F, *d, ksize=3, scale=1 / 4)).max(2) / STRONG, 1)
    return out[0] / len(cards), out[1] / len(cards)


def window(ex: np.ndarray, ey: np.ndarray, enough: float = 0.6, line: float = 0.7) -> tuple[list[float] | None, list[float]]:
    """The box around the middle of the art that ends at lines all cards share; None = no window (full
    art). Also the support of its sides: left, top, right, bottom. `line` is the mean strength of a shared line; the
    texture of many pictures averages about 0.5 just inside the frame."""
    x0, x1, y0, y1 = round(0.3 * W), round(0.7 * W), round(0.22 * H), round(0.36 * H)

    def side(e: np.ndarray, at: range, a: int, b: int) -> tuple[int, float]:
        """The first line (over `enough` of the span) from the middle outwards, and its support."""
        for i in at:
            s = float((e[i, a:b] > line).mean())
            if s > enough:
                return i, max(float((e[j, a:b] > line).mean()) for j in (i, i + (1 if at.step > 0 else -1)))
        return at[-1], 0.0
    top, st = side(ey, range(y0, round(0.04 * H), -1), x0, x1)
    bottom, sb = side(ey, range(y1, round(0.96 * H)), x0, x1)
    left, sl = side(ex.T, range(x0, round(0.02 * W), -1), top + 8, min(bottom, round(0.6 * H)) - 8)
    right, sr = side(ex.T, range(x1, round(0.98 * W)), top + 8, min(bottom, round(0.6 * H)) - 8)
    support = [round(v, 2) for v in (sl, st, sr, sb)]
    if min(st, sb) == 0 or bottom > 0.68 * H or top > 0.27 * H:
        return None, support
    return [round(v, 4) for v in ((left + 1) / W, (top + 1) / H, right / W, bottom / H)], support


def main() -> None:
    cache = OUT / "text"
    cache.mkdir(exist_ok=True)
    if sys.argv[1:2] == ["text"]:
        part, parts = (int(v) for v in sys.argv[2:4]) if len(sys.argv) > 2 else (0, 1)
        for k in range(part, len(INFO), parts):
            if not (cache / f"{k}.npy").exists():
                np.save(cache / f"{k}.npy", text_zones(k))
        return
    out, tiles = [], []
    for k, info in enumerate(INFO):
        ex, ey = lines(k)
        w, support = window(ex, ey, 0.9 if k in STRICT else 0.6)
        if w is None:
            w, support = window(ex, ey, 0.9 if k in STRICT else 0.6, 0.55)
        if k in FULL or k in BY_HAND:
            w = list(BY_HAND[k]) if k in BY_HAND else None
        elif w is None:
            print(f"layout {k}: no window found, support {support}", flush=True)
        heat = np.load(cache / f"{k}.npy")
        out.append({"window": w, "support": support, "text": heat.round(2).tolist(), "group": info["groups"][0][0], "cards": len(info["cards"])})
        img = sample(k, 3)[1].copy()
        red = cv2.resize(heat, (W, H), interpolation=cv2.INTER_NEAREST)[..., None] * 0.6
        img = (img * (1 - red) + np.array([0, 0, 255]) * red).astype(np.uint8)
        x0, y0, x1, y1 = w or (0.035, 0.03, 0.965, 0.97)
        cv2.rectangle(img, (round(x0 * W), round(y0 * H)), (round(x1 * W) - 1, round(y1 * H) - 1), (0, 255, 0) if w else (255, 0, 255), 2)
        e = cv2.cvtColor((np.maximum(ex, ey) * 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        tiles.append(titled(np.hstack([e, img]), f"{k} {'window' if w else 'full'} {support}  {info['groups'][0][0]}"[:62]))
    (OUT / "zones.json").write_text(json.dumps(out))
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 7)
    for i in range(0, len(tiles), 42):
        part = tiles[i:i + 42]
        cv2.imwrite(str(OUT / f"zones-{i // 42 + 1}.jpg"), np.vstack([np.hstack(part[j:j + 7]) for j in range(0, len(part), 7)]))


main()
