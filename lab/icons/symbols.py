"""Set symbols before Scarlet & Violet as transparent PNG, for private use only.

  uv run lab/icons/symbols.py   # -> out/icons/cutouts/symbol/<set>.png and symbol-print/<set>.png, with overviews (about 1 min)

There are two versions of each. `symbol` is TCGdex's own file: clean and mostly large, but a drawing that sometimes leaves
out details (the palm tree of Southern Islands has no trunk lines there). `symbol-print` is what the cards show: the median of
many cards of the set, enlarged, so small and a bit soft. Its outline is that of the file, moved to where it fits; where the
file is another drawing (REDRAWN), it is that of the print.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from cutouts import FEWEST, ROOT, SIZE, save, trimmed

from card_straightener import fields

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "layouts"))
from common import Card, cards, loosened
from eras import era

FILES = ROOT / "out" / "collection" / "symbols"
SHORT = 200  # px; smaller files are enlarged to at least this height, with sharp edges
ZOOM, COARSE = 6, 2  # px of the print per px of SIZE; the same while looking for its size
ROOM = 12  # px of SIZE around the known place
MOST = 20  # cards per set
FITS = 0.5  # correlation from which the symbol is found on a card
SCALES = np.arange(18, 52, 1.0)  # px of SIZE, the longer side of a printed symbol
NO_RIM = {"col1": 14, "lc": 3, "ecard1": 3, "ecard2": 3, "ecard3": 3}  # files without the white rim, or with a part cut off: its width in px
INK = ("base2", "base3", "base4", "base5")  # black only, printed straight on the frame
NO_EDGE = ("gym1", "gym2")  # black and white, but without a white rim
REDRAWN = ("si1", "neo2")  # the file shows another drawing than the cards, so not even its outline is used
FINE, WIDE = 10, 24  # for these: px of the print per px of SIZE; px of SIZE around the known place
EDGE = 1.7  # px of SIZE, their white rim
LETTERS = ("sv", "me")  # sets with a code instead, see badges.py


def drawn(name: str) -> np.ndarray | None:
    """TCGdex's file with transparency, its missing rim added, small ones enlarged; None without a usable file."""
    file = FILES / f"{name}.png"
    img = cv2.imread(str(file), cv2.IMREAD_UNCHANGED) if file.exists() else None
    if img is None or img.ndim != 3:
        return None
    if img.shape[2] == 3:
        img = np.dstack([img, np.full(img.shape[:2], 255, np.uint8)])
    k = int(np.ceil(SHORT / img.shape[0])) if img.shape[0] < SHORT / 2 else 1
    if k > 1:
        # Weighted by the transparency, so that the colours of transparent pixels do not shine through at the edges.
        a = img[..., 3:].astype(np.float32) / 255
        if len(np.unique(a)) < 3:  # a hard edge, whose steps would be enlarged as well
            a = cv2.GaussianBlur(a, (0, 0), 0.8)[..., None]
        both = cv2.resize(np.dstack([img[..., :3] * a, a]), None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        a = both[..., 3:].clip(1e-3, 1)
        colour = (both[..., :3] / a).clip(0, 255)
        # Steeper edges, as wide as in a large file; those of the colours only for black and white.
        a = ((a - 0.5) * k / 2 + 0.5).clip(0, 1)
        if np.ptp(colour[a[..., 0] > 0.9], axis=1).mean() < 12:
            colour = ((colour - 127) * k / 2 + 127).clip(0, 255)
        img = np.dstack([colour, a * 255]).astype(np.uint8)
    if rim := NO_RIM.get(name, 0) * k:
        img = cv2.copyMakeBorder(img, rim, rim, rim, rim, cv2.BORDER_CONSTANT, value=(255, 255, 255, 0))
        wide = cv2.dilate(img[..., 3], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * rim + 1, 2 * rim + 1)))
        a = cv2.erode(img[..., 3], np.ones((3, 3), np.uint8), iterations=max(1, rim // 6))[..., None] / 255  # without its dark edge
        img = np.dstack([img[..., :3] * a + 255 * (1 - a), wide]).astype(np.uint8)
    return trimmed(img[..., :3], img[..., 3])


def found(piece: np.ndarray, symbol: np.ndarray, sizes: np.ndarray, zoom: int = ZOOM) -> tuple[float, float, tuple[int, int]]:
    """Where the symbol fits the piece best: similarity, size (px of SIZE, longer side), place."""
    grey, behind = piece.mean(axis=2).astype(np.float32), float(np.median(piece))
    best = (-1.0, 0.0, (0, 0))
    for size in sizes:
        f = size * zoom / max(symbol.shape[:2])
        small = cv2.resize(symbol, None, fx=f, fy=f, interpolation=cv2.INTER_AREA).astype(np.float32)
        if small.shape[0] > grey.shape[0] or small.shape[1] > grey.shape[1]:
            continue
        a = small[..., 3] / 255
        _, score, _, at = cv2.minMaxLoc(cv2.matchTemplate(grey, small[..., :3].mean(axis=2) * a + behind * (1 - a), cv2.TM_CCOEFF_NORMED))
        best = max(best, (score, float(size), at))
    return best


def alone(of: list[Card]) -> np.ndarray | None:
    """The symbol as the cards show it, without the help of a file: black with a white rim.

    Flow:
      1. Cut the place with much room from each card, enlarged.
      2. Move each to where it fits the median best, a few times.
      3. The ink is what is dark near the middle; the outline is the rim around it.
    """
    # 1. The pieces.
    pieces = []
    for c in of:
        x0, y0, x1, y1 = fields.PLACES[era(c), c.meta["category"]]["set"]
        img = cv2.resize(loosened(c, cv2.imread(str(c.high))), SIZE, interpolation=cv2.INTER_AREA)
        pieces.append(cv2.resize(img[y0 - WIDE:y1 + WIDE, x0 - WIDE:x1 + WIDE], None, fx=FINE, fy=FINE, interpolation=cv2.INTER_LANCZOS4))
    shape = max({p.shape for p in pieces}, key=[p.shape for p in pieces].count)  # Pokémon or trainers, whichever are more
    pieces = [p for p in pieces if p.shape == shape]
    if len(pieces) < FEWEST:
        return None

    # 2. Aligned by the middle part, so that the frame of the art does not count; a tenth of a px of SIZE matters here.
    m, inner = 4 * FINE, (WIDE - 6) * FINE
    middle = np.median(np.stack([p[m:-m, m:-m] for p in pieces]), axis=0).astype(np.uint8)
    for _ in range(4):
        cut, sample = [], middle[inner:-inner, inner:-inner]
        for p in pieces:
            _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(p[inner:-inner, inner:-inner], sample, cv2.TM_CCOEFF_NORMED))
            if score > FITS:
                cut.append(p[y:y + middle.shape[0], x:x + middle.shape[1]])
        middle = np.median(np.stack(cut), axis=0).astype(np.uint8)

    # 3. Ink and rim.
    light = middle.mean(axis=2)
    core = light[inner:-inner, inner:-inner]
    black, white = np.percentile(core, (3, 97))
    # Nearly black for sure; its edge is in the middle between black and white, also where darker things are behind the rim.
    sure = (light < black + 0.25 * (white - black)).astype(np.uint8)
    ink = (light < (black + white) / 2).astype(np.uint8) & cv2.dilate(sure, np.ones((9, 9), np.uint8))
    r = round(EDGE * FINE)
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    count, labels, stats, middles = cv2.connectedComponentsWithStats(sure)
    biggest = 1 + int(np.argmax([s[4] if (np.abs(q / light.shape[::-1] - 0.5) < 0.2).all() else 0 for s, q in zip(stats[1:], middles[1:])]))
    mask = (labels == biggest).astype(np.uint8)
    inside = [k for k, (x, y, w, h, area) in enumerate(stats) if k and area > 60 and x > 0 and y > 0 and x + w < light.shape[1] and y + h < light.shape[0]]
    for _ in range(12):  # and all parts that are only a line apart from it, such as the bands of a trunk
        near = np.unique(labels[cv2.dilate(mask, np.ones((4 * r, 4 * r), np.uint8)) > 0])
        grown = np.isin(labels, np.intersect1d(near, inside)).astype(np.uint8)
        if (grown == mask).all():
            break
        mask = grown
    mask = cv2.dilate(mask, np.ones((9, 9), np.uint8)) & ink
    alpha = cv2.GaussianBlur(cv2.morphologyEx(cv2.dilate(mask, disc), cv2.MORPH_CLOSE, disc) * 255, (0, 0), FINE / 5)
    # Outside of the ink all is rim; what is behind it would shine through at its soft edge.
    far = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r + 1, r + 1))) == 0
    middle[far] = 255
    return trimmed(middle, alpha)


def printed(name: str, symbol: np.ndarray, of: list[Card]) -> np.ndarray | None:
    """The symbol as the cards show it.

    Flow:
      1. Cut the place with some room from each card, enlarged.
      2. Size of the symbol: the one that fits most cards; then its place on each card.
      3. Median; the outline of the file, and for prints without a rim only the ink, or what is the same on all cards.
    """
    if name in REDRAWN:
        return alone(of)
    # 1. The pieces, of different energy types as far as possible.
    kinds = defaultdict(list)
    for c in of:
        kinds[c.type].append(c)
    mixed = [c for i in range(max(map(len, kinds.values()))) for q in kinds.values() for c in q[i:i + 1]][:MOST]
    pieces = []
    for c in mixed:
        img = cv2.imread(str(c.high))
        x0, y0, x1, y1 = fields.PLACES[era(c), c.meta["category"]]["set"]
        img = cv2.resize(loosened(c, img), SIZE, interpolation=cv2.INTER_AREA)
        part = img[max(0, y0 - ROOM):y1 + ROOM, max(0, x0 - ROOM):x1 + ROOM]
        pieces.append(cv2.resize(part, None, fx=ZOOM, fy=ZOOM, interpolation=cv2.INTER_CUBIC))

    # 2. Size and places.
    coarse = [cv2.resize(p, None, fx=COARSE / ZOOM, fy=COARSE / ZOOM, interpolation=cv2.INTER_AREA) for p in pieces[:8]]
    first = [r for r in (found(p, symbol, SCALES, COARSE) for p in coarse) if r[0] > FITS]
    if not first:
        return None
    rough = np.median([r[1] for r in first])
    size = np.median([found(p, symbol, np.arange(rough - 3, rough + 3.1, 0.5))[1] for p in pieces[:5]])
    f = size * ZOOM / max(symbol.shape[:2])
    shape = cv2.resize(symbol, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    h, w = shape.shape[:2]
    cut = []
    for p in pieces:
        score, _, (x, y) = found(p, symbol, np.array([size]))
        if score > FITS:
            cut.append(p[y:y + h, x:x + w])
    cut = [c for c in cut if c.shape[:2] == (h, w)]
    if len(cut) < FEWEST:
        return None

    # 3. Median and outline.
    stack = np.stack(cut).astype(np.float32)
    middle = np.median(stack, axis=0)
    alpha = shape[..., 3]
    if name in INK:  # as dark as the print is, all in the colour of the ink
        light = middle.mean(axis=2)
        ink = np.percentile(light, 3)
        behind = cv2.GaussianBlur(np.percentile(light, 90, axis=1).astype(np.float32)[:, None], (1, 0), 1, sigmaY=ZOOM)  # per row, as the art's frame is just above
        alpha = np.minimum(alpha, (((behind - light) / (behind - ink) - 0.25) / 0.5).clip(0, 1) * 255).astype(np.uint8)
        middle = np.full_like(middle, np.median(middle[light < np.percentile(light, 10)], axis=0))
    if name in NO_EDGE:
        differs = cv2.GaussianBlur(np.median(np.abs(stack - middle).mean(axis=3), axis=0), (0, 0), ZOOM / 3)
        alpha = np.minimum(alpha, ((26 - differs) / 8).clip(0, 1) * 255).astype(np.uint8)
    return trimmed(middle, alpha)


def main() -> None:
    cv2.setNumThreads(1)
    sets = defaultdict(list)
    for c in cards():
        if c.lang == "en" and c.high and c.high.exists() and "set" in fields.PLACES.get((era(c), c.meta["category"]), {}):
            sets[c.set["id"]].append(c)
    files = {f.stem: s for f in sorted(FILES.glob("*.png")) if not f.stem.startswith(LETTERS) and (s := drawn(f.stem)) is not None}
    save("symbol", files, (150, 130, 12))
    with ThreadPoolExecutor(2) as pool:
        made = dict(zip(files, pool.map(lambda n: printed(n, files[n], sets[n]) if sets[n] else None, files)))
    print("  large images:", {n: len(sets[n]) for n, i in made.items() if i is None})
    save("symbol-print", {n: i for n, i in made.items() if i is not None}, (150, 130, 12))
    print("  only as a file:", *(n for n, i in made.items() if i is None))
    print("  cards without a file:", *(n for n in sorted(sets) if n not in files and not n.startswith(LETTERS)))


if __name__ == "__main__":
    main()
