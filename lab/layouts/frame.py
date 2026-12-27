"""An empty card frame, made from many cards of one kind: names, attacks and art differ from card to
card, so the median of each pixel is the frame. Optionally with your own artwork behind it.

Needs the local card collection (see README.md). The frames are the publisher's design: for private
use, written to out/ and never part of the package or of git.

  uv run lab/layouts/frame.py --list
  uv run lab/layouts/frame.py --series sv --type Grass --stage Basic --rarity Common
  uv run lab/layouts/frame.py --series sv --type Grass --stage Basic --rarity Common --art picture.png
  uv run lab/layouts/frame.py --series swsh --type Supporter --rarity Uncommon --best 30

  ->  out/frames/<name>.png (art transparent), <name>-card.png (with --art), <name>-piece.png (Stage1 and Stage2: what lies on the Basic frame)
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import cv2
import numpy as np

from card_straightener import fields
from card_straightener.art import FULL_ART, edge_vector, recognise

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card, cards, loosened
from eras import era

OUT = ROOT / "out" / "frames"
FIELDS = ("lang", "series", "category", "type", "stage", "rarity")
SAME_NAME = 2  # cards of one Pokémon
ENOUGH = 12  # cards; with fewer, text shines through
SHARED = 12  # mean difference (0..255) up to which a pixel is the same on all cards
MOST = 60  # cards, for memory: 60 images of 600 x 825 px are 90 MB
OFF = 5  # px of 600 that a card's print may be off
LETTER = 16  # difference (0..255) from the background that counts as something printed on it
EDGE = 2  # px of 600 around a letter that are not background either
FREE = (3, 0.08)  # so many cards, and so large a share of them, have to be without a letter at a pixel
SAME = 0.6  # share of the cards that agree on a pixel, from which it is a line of the frame or free background
LEFT = 12  # contrast (0..255) of the rest of a letter that nearly all cards have, such as the 0 of the HP
AROUND = 6  # px of 600 around the places of the texts
# Which places are emptied. Of the row with weakness, resistance and retreat only the values, the words stay.
FIXED = {"hp": 1, "value": 1, "number": 1, "illustrator": 1, "name": 0.12}  # fields where all cards share letters (names: the first stroke)
HELPED = ("attacks", "lore", "text", "value", "number", "illustrator", "species")  # places that look the same on all cards of one energy type
PLAIN_BARS = {"sm", "swsh", "sv"}  # eras whose row of weakness, resistance and retreat is a bar with one colour per row of pixels
AGREE = 26  # difference (0..255) up to which a pixel in the art window belongs to the frame, e.g. a label that reaches into it
CHANGED = 7  # difference (0..255) between the Basic frame and the one of an evolved Pokémon
BUSY = {"base", "gym", "neo", "ecard", "ex-e", "ex", "dp", "hgss"}  # eras with a cloudy background behind the texts, for which a kind has too few large images
EDITION = (23, 434, 73, 494)  # px of 600 x 825, the 1st edition stamp of the first sets
UNSTAMPED = ("base1", "base4")  # sets of the same design whose images mostly have no stamp; those of Jungle to Neo Destiny all have it
DISC = (40, 446, 57, 464)  # px of 600 x 825, the black disc in its middle …
BLACK = 25  # … which is so much darker (0..255) than what is around it
PATCH = 7  # difference (0..255) of the blurred frames from which a text area of the large images is a wrong patch
LABEL = 60  # px of 600, the same for the label of the stage
WIDE = 260  # px of 600, the longest name in the line "Evolves from"
BAND = 10  # px of 600 around the places of the stage that may differ
THIN = 7  # px of 600; holes up to twice this thickness are filled with a fitting piece, others smoothly
TEXTS = ("name", "hp", "evolves", "species", "attacks", "lore", "illustrator", "number", "text")
VALUES = {
    "swsh": [(92, 706, 160, 736), (252, 706, 328, 736), (420, 706, 566, 736)], "sm": [(92, 708, 170, 738), (258, 708, 344, 738), (446, 708, 556, 738)],
    "bw": [(48, 717, 122, 745), (154, 717, 236, 745), (112, 756, 200, 783)], "hgss": [(76, 766, 166, 797), (258, 766, 352, 797), (440, 766, 540, 797)],
    "dp": [(90, 760, 184, 792), (266, 760, 366, 792), (440, 760, 542, 792)], "ex": [(84, 758, 160, 794), (250, 758, 330, 794), (424, 758, 524, 794)],
    "base": [(66, 703, 138, 738), (268, 703, 372, 738), (454, 703, 560, 738)], "ecard": [(66, 719, 146, 752), (222, 719, 316, 752), (368, 719, 470, 752)],
}
VALUES |= {"sv": VALUES["swsh"], "neo": VALUES["base"]}


@cache
def kinds() -> dict[tuple[str, ...], list[Card]]:
    """FIELDS -> the cards that have an image."""
    out = defaultdict(list)
    for c in cards():
        lang = "en" if c.folder == "data" else "ja"
        out[(lang, c.series, c.meta["category"], c.type, c.meta.get("stage") or "-", c.meta.get("rarity") or "-")].append(c)
    return out


def files(found: list[Card]) -> list[tuple[Card, Path]]:
    """The large images if there are enough of them, else the small ones. Of one Pokémon only a few: the 28 Unown, for
    example, share a grey oval, which would stay in the frame."""
    def few(images: list[tuple[Card, Path]]) -> list[tuple[Card, Path]]:
        names: Counter[str] = Counter()
        return [i for i in images if not names.update([i[0].name.split()[0]]) and names[i[0].name.split()[0]] <= SAME_NAME]

    high, low = [(c, c.high) for c in found if c.high], [(c, c.low) for c in found if c.low]
    return next((f for f in (few(high), few(low)) if len(f) >= ENOUGH), low)


def helpers(chosen: list[tuple[Card, Path]]) -> list[tuple[Card, Path]]:
    """Other cards of the same series and energy type with images of the same size, without full art."""
    first, path = chosen[0]
    used, high = {c.uid for c, _ in chosen}, path == first.high
    return [(c, p) for k, group in kinds().items() if k[:4] == ("en" if first.folder == "data" else "ja", first.series, first.meta["category"], first.type)
            and k[5] in ("Common", "Uncommon", "Rare") for c in group if c.uid not in used and (p := c.high if high else c.low)]


def aligned(stack: np.ndarray) -> np.ndarray:
    """The cards (n x h x w x 3) moved and scaled so that their frames lie on each other.

    Flow:
      1. Choose small patches where the cards agree and that have clear edges in both directions.
      2. Find each patch on each card, a few px around its place.
      3. Per card the shift and scale that fit these places best.
    """
    n, h, w = stack.shape[:3]
    u = w / 600
    gray = np.stack([cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) for c in stack])
    middle = np.median(gray, axis=0).astype(np.uint8)

    # 1. The patches.
    spread = cv2.boxFilter(np.mean(np.abs(gray.astype(np.int16) - middle), axis=0).astype(np.float32), -1, (3, 3))
    pw, ph, off = round(48 * u), round(30 * u), max(2, round(OFF * u))
    gx, gy = np.abs(cv2.Sobel(middle, cv2.CV_32F, 1, 0)), np.abs(cv2.Sobel(middle, cv2.CV_32F, 0, 1))
    patches = []
    for y in range(off, h - ph - off, ph // 2):
        for x in range(off, w - pw - off, pw // 2):
            part = np.s_[y:y + ph, x:x + pw]
            patches.append((min(gx[part].mean(), gy[part].mean()) / (4 + spread[part].mean()), x, y))
    patches = sorted(patches, reverse=True)[:40]
    at = np.array([(x, y) for _, x, y in patches], np.float64)

    # 2. and 3.
    out = []
    for card, g in zip(stack, gray):
        places, weights = [], []
        for x, y in at.astype(int):
            _, score, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(g[y - off:y + ph + off, x - off:x + pw + off], middle[y:y + ph, x:x + pw], cv2.TM_CCOEFF_NORMED))
            places.append((x + dx - off, y + dy - off))
            weights.append(max(score, 0) ** 4)
        places_, weights_ = np.array(places, np.float64), np.array(weights)
        if (weights_ > 0.4).sum() < 8:
            out.append(card)
            continue
        good = weights_ > 0.4
        m = np.zeros((2, 3))
        for axis in (0, 1):
            m[axis, axis], m[axis, 2] = np.polyfit(at[good, axis], places_[good, axis], 1, w=weights_[good]) if np.ptp(at[good, axis]) > 0.4 * w else \
                (1, np.average(places_[good, axis] - at[good, axis], weights=weights_[good]))
        ok = abs(m[0, 0] - 1) < 0.02 and abs(m[1, 1] - 1) < 0.02
        out.append(cv2.warpAffine(card, m, (w, h), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE) if ok else card)
    return np.stack(out)


def boxes(card: Card, trainer: bool) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Where cards like this one print texts, px of 600 x 825."""
    name = era(card) or "swsh"
    places = fields.PLACES[name, "Trainer" if trainer else "Pokemon"]
    if card.meta.get("stage") == "Basic":
        places = {n: p for n, p in (places | fields.BASIC.get(name, {})).items() if n != "evolves"}
    out = []
    for text, (x0, y0, x1, y1) in places.items():
        if text in TEXTS:
            # Not into the art above or below, nor into the energy type to the right of the HP.
            up = down = 2 if text in ("evolves", "species", "illustrator", "number") else AROUND
            down = 2 if text == "name" else -1 if text == "attacks" else down  # the stage or the row of weakness is right below
            up = 1 if text == "lore" else up
            out.append((text, (x0 - AROUND, y0 - up, x1 + (0 if text == "hp" else AROUND), y1 + down)))
    return out + ([] if trainer else [("value", v) for v in VALUES.get(name, [])])


def emptied(stack: np.ndarray, u: float, fixed: float, bar: bool = False) -> np.ndarray:
    """A part of the card without the texts printed on it (n x h x w x 3, `u` px per px of 600): where some cards have a letter, others show
    what is behind it.

    Flow:
      1. Where most cards agree, that is the frame or the background. Elsewhere: are the letters darker or lighter than
         the background? The first guess of the background is the other side.
      2. Per card take out what differs from the background, and make the background from the rest; three times.
      3. Letters that nearly all cards have at the same place (HP, the 0 of its number, x2, the dot of the rarity) are
         still there, as thin strokes. They are looked for in the left part of the field, `fixed` = share of its width.
      4. The holes are filled: in a `bar` with the colour of the row, else thin ones with fitting pieces of the same
         field and thick ones smoothly.
    """
    n, h, w = stack.shape[:3]

    # 1. The first guess.
    low, middle, high = np.percentile(stack, (8, 50, 92), axis=0)
    dark = float((middle - low).mean()) >= float((high - middle).mean())
    agree = (np.abs(stack.astype(np.int16) - middle.astype(np.int16)).max(axis=3) <= LETTER).mean(0) >= SAME
    back = np.where(agree[..., None], middle, np.percentile(stack, 72 if dark else 28, axis=0)).astype(np.float32)

    # 2. The background from the cards that show it.
    grow = np.ones((2 * max(1, round(EDGE * u)) + 1,) * 2, np.uint8)
    hole = np.zeros((h, w), bool)
    for _ in range(3):
        off = np.stack([cv2.dilate((np.abs(c - back).max(axis=2) > LETTER).astype(np.uint8), grow) for c in stack.astype(np.float32)]) > 0
        free = (~off).sum(0)
        hole = (free < max(FREE[0], FREE[1] * n)) & ~agree
        values = np.where(off[..., None], 999, stack.astype(np.int16))
        values.sort(axis=0)
        ys, xs = np.nonzero(~hole & ~agree)
        back[ys, xs] = values[free[ys, xs] // 2, ys, xs]

    # 3. The rest of the letters.
    image = back.clip(0, 255).astype(np.uint8)
    if fixed:
        size = round(17 * u) | 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        bright = np.median(image) > 90  # dark letters, else white ones
        channel, operation = (image.min(axis=2), cv2.MORPH_BLACKHAT) if bright else (image.max(axis=2), cv2.MORPH_TOPHAT)
        hat = cv2.morphologyEx(cv2.copyMakeBorder(channel, size, size, size, size, cv2.BORDER_REPLICATE), operation, kernel)[size:-size, size:-size]
        # What reaches the left end of the field is a part of the frame, such as the dark side of the header of Metal cards.
        _, labels, stats, _ = cv2.connectedComponentsWithStats((hat > LEFT).astype(np.uint8))
        ours = np.isin(labels, [i for i, (x, _, a, _, area) in enumerate(stats) if i and x == 0 and a < 60 * u and area > 60 * u * u])  # wider ones are lines that also touch letters
        # Faint letters need the low limit; clear ones the high one, as at the low one they are joined to a line.
        for limit in (LEFT, max(LEFT, 0.35 * float(hat.max()))):
            _, labels, stats, _ = cv2.connectedComponentsWithStats((hat > limit).astype(np.uint8))
            # Of the size of letters; longer ones are lines of the frame.
            good = [i for i, (x, y, a, b, area) in enumerate(stats) if i and x < fixed * w and area > 6 * u * u and a < 60 * u and 5 * u < b < 40 * u]
            hole |= np.isin(labels, good) & ~ours

    # 4.
    if hole.any():
        near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * round(4 * u) + 1,) * 2)
        whole = cv2.dilate(cv2.morphologyEx(np.pad(hole, 20).astype(np.uint8), cv2.MORPH_CLOSE, near)[20:-20, 20:-20], grow)
        if bar:
            for colors, missing in zip(image, whole):
                if (missing == 0).sum() > 0.1 * w:  # else the row stays a hole
                    colors[missing > 0] = np.median(colors[missing == 0], axis=0)
                    missing[:] = 0
        image = stamped(image, whole, u)
    return image


def smoothly(image: np.ndarray, hole: np.ndarray) -> np.ndarray:
    """Holes filled with the mean of the known pixels around them, near ones first."""
    out, known = image.astype(np.float32), (hole == 0).astype(np.float32)
    for sigma in (1.5, 3, 6, 12, 25, 50, 100):
        weight = cv2.GaussianBlur(known, (0, 0), sigma)
        near = (weight > 0.12) & (known == 0)
        out[near] = (cv2.GaussianBlur(out * known[..., None], (0, 0), sigma) / np.maximum(weight, 1e-6)[..., None])[near]
        known[near] = 1
    soft = cv2.GaussianBlur(out, (0, 0), 1.5)
    return np.where(hole[..., None] > 0, soft, image).clip(0, 255).astype(np.uint8)


def stamped(image: np.ndarray, hole: np.ndarray, u: float) -> np.ndarray:
    """Fills holes as with a clone stamp: each with the piece of the same field whose surroundings fit best, adjusted to
    the colours around the hole. A thick hole, or one for which no piece without holes is found, is filled smoothly.

    Flow:
      1. The hole and a ring of known pixels around it.
      2. All places for this ring in the field, by how much it differs there; nearer ones are preferred a little.
      3. The piece, plus the smooth difference between both rings, so that no edge is seen.
    """
    h, w = hole.shape
    out = image.copy()
    smooth = smoothly(image, hole)
    depth = cv2.distanceTransform(np.pad(hole, 1), cv2.DIST_L2, 3)[1:-1, 1:-1]
    count, labels, stats, _ = cv2.connectedComponentsWithStats(hole)
    ring_size = max(3, round(0.09 * min(h, 60)))
    for i in range(1, count):
        # 1.
        x, y, a, b, _ = stats[i]
        x0, y0, x1, y1 = max(0, x - ring_size), max(0, y - ring_size), min(w, x + a + ring_size), min(h, y + b + ring_size)
        own = (labels[y0:y1, x0:x1] == i).astype(np.uint8)
        ring = (hole[y0:y1, x0:x1] == 0).astype(np.uint8)
        piece = smooth[y0:y1, x0:x1]
        out[y0:y1, x0:x1][own > 0] = piece[own > 0]
        if depth[labels == i].max() > THIN * u or ring.sum() < 20 or y1 - y0 >= h and x1 - x0 >= w:
            continue

        # 2.
        cost = cv2.matchTemplate(image, piece, cv2.TM_SQDIFF, mask=cv2.merge([ring] * 3)) / (3 * ring.sum())
        blocked = cv2.filter2D(hole.astype(np.float32), -1, np.ones(own.shape, np.float32), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)[:cost.shape[0], :cost.shape[1]]
        ys, xs = np.mgrid[:cost.shape[0], :cost.shape[1]]
        cost = np.sqrt(np.maximum(cost, 0)) + 6 * np.hypot((xs - x0) / w, (ys - y0) / h)
        cost[blocked > 0.5] = np.inf
        if not np.isfinite(cost).any():
            continue
        py, px = np.unravel_index(np.argmin(cost), cost.shape)
        source = image[py:py + y1 - y0, px:px + x1 - x0].astype(np.float32)

        # 3.
        weight = cv2.GaussianBlur(ring.astype(np.float32), (0, 0), ring_size)
        step = cv2.GaussianBlur((piece - source) * ring[..., None], (0, 0), ring_size) / np.maximum(weight, 1e-3)[..., None]
        out[y0:y1, x0:x1][own > 0] = (source + step).clip(0, 255)[own > 0].astype(np.uint8)
    return out


def stage_places(name: str, basic: bool) -> list[tuple[int, int, int, int]]:
    """Where an era prints what belongs to the stage (px of 600 x 825): the label and, on evolved Pokémon, the picture of the
    previous stage and the line "Evolves from"."""
    places = fields.PLACES[name, "Pokemon"]
    label = fields.icon_place(name, "stage", "Basic" if basic else "Stage 1") or places.get("stage")
    return [p for p in ([label] if basic else [label, fields.PREVIOUS.get(name), places.get("evolves")]) if p]


def around(place: tuple[int, int, int, int], shape: tuple[int, ...], band: int = BAND) -> tuple[slice, slice]:
    """The pixels of a place and its surroundings in an image of this shape."""
    (h, w), (x0, y0, x1, y1) = shape[:2], place
    return np.s_[max(0, round((y0 - band) * h / 825)):round((y1 + band) * h / 825), max(0, round((x0 - band) * w / 600)):round((x1 + band) * w / 600)]


def picture(agree: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """The alpha with a hole for the picture of the previous stage: the largest area on which the cards differ."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx((agree == 0).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))
    if count < 2:
        return alpha
    outline, _ = cv2.findContours((labels == 1 + stats[1:, 4].argmax()).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cv2.drawContours(alpha.copy(), [cv2.convexHull(max(outline, key=cv2.contourArea))], -1, 0, -1)


def stage_piece(basic: np.ndarray, evolved: np.ndarray, name: str) -> np.ndarray:
    """What an evolved Pokémon has on top of the Basic frame (both BGRA, of one era and energy type): transparent wherever
    both are the same. The hole for the picture of the previous stage has an alpha of 1.

    Flow:
      1. Lay the evolved frame on the Basic one.
      2. Near the places of the stage, take the pixels that differ, closed to whole shapes with a soft edge.
    """
    # 1.
    h, w = basic.shape[:2]
    evolved = cv2.resize(evolved, (w, h), interpolation=cv2.INTER_AREA)
    solid = [np.where(f[..., 3:] > 128, f[..., :3], 128).astype(np.uint8) for f in (basic, evolved)]
    moved = aligned(np.stack([solid[0], solid[0], evolved[..., :3]]))[2]

    # 2.
    near = np.zeros((h, w), np.uint8)
    for place in stage_places(name, basic=False) + stage_places(name, basic=True):
        near[around(place, near.shape)] = 1
    differs = np.abs(cv2.GaussianBlur(moved, (0, 0), w / 600).astype(np.int16) - cv2.GaussianBlur(solid[0], (0, 0), w / 600)).max(2) > CHANGED
    differs = (differs & (evolved[..., 3] > 128)) | ((evolved[..., 3] > 128) != (basic[..., 3] > 128))
    size = 2 * round(2 * w / 600) + 1
    mask = cv2.morphologyEx(differs.astype(np.uint8) & near, cv2.MORPH_CLOSE, np.ones((2 * size + 1, 2 * size + 1), np.uint8))
    mask = cv2.dilate(cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((size, size), np.uint8)), np.ones((size, size), np.uint8)) & near
    alpha = np.minimum(cv2.GaussianBlur(mask.astype(np.float32) * 255, (0, 0), w / 600), 255 * mask).astype(np.uint8)
    hole = (mask > 0) & (evolved[..., 3] <= 128)
    alpha[hole] = np.where(basic[..., 3][hole] > 128, 1, 0)
    return np.dstack([moved, alpha])


def pasted(basic: np.ndarray, piece: np.ndarray) -> np.ndarray:
    """The Basic frame with the piece of a stage on it."""
    a = piece[..., 3:].astype(np.float32) / 255
    base = basic[..., 3:].astype(np.float32) / 255
    alpha = a + base * (1 - a)
    color = (piece[..., :3] * a + basic[..., :3] * base * (1 - a)) / np.maximum(alpha, 1e-3)
    alpha[piece[..., 3] == 1] = 0
    return np.dstack([color, 255 * alpha]).round().clip(0, 255).astype(np.uint8)


def frame(found: list[tuple[Card, Path]], helpers: Sequence[tuple[Card, Path]] = ()) -> tuple[np.ndarray, tuple[float, float, float, float] | None, int]:
    """(BGRA frame with a transparent art, its window, cards used). `helpers`: other cards with the same background, such
    as other stages of the energy type, for the fields where the found ones have text everywhere.

    Flow:
      1. Load the cards, drop those that look different (another layout, a stamp), and lay them on each other.
      2. The median of each pixel; where texts are printed, the background behind them.
      3. The window from the most typical card; without one (full art) everything becomes transparent
         that differs from card to card.
    """
    # 1. The cards.
    design = Counter(era(c) for c, _ in found).most_common(1)[0][0]  # the first EX sets print the lower rows at other places
    found, helpers = ([f for f in group if era(f[0]) == design] for group in (found, helpers))

    def load(chosen: Sequence[tuple[Card, Path]], most: int) -> list[np.ndarray]:
        chosen = chosen[:: max(1, len(chosen) // most)][:most]
        with ThreadPoolExecutor(2) as pool:
            return [loosened(c, img) for (c, _), img in zip(chosen, pool.map(lambda f: cv2.imread(str(f[1]), cv2.IMREAD_COLOR), chosen)) if img is not None]

    cards = load(found, MOST)
    h, w = np.median([c.shape[:2] for c in cards], axis=0).astype(int)
    extra = load(helpers, MOST - len(cards)) if len(cards) < MOST else []
    cards, extra = ([c if c.shape[:2] == (h, w) else cv2.resize(c, (int(w), int(h)), interpolation=cv2.INTER_AREA) for c in group] for group in (cards, extra))
    vectors = np.stack([edge_vector(c) for c in cards])
    alike = vectors @ np.median(vectors, axis=0)
    keep = np.argsort(-alike)[:max(ENOUGH, round(0.8 * len(cards)))]
    stack = aligned(np.stack([cards[i] for i in keep] + extra))
    stack, more = stack[:len(keep)], stack[len(keep):]
    windows = [f.window for c in stack[:15] if (f := recognise(c)) and f.window]
    window = None
    if len(windows) > min(15, len(keep)) / 2:
        a = np.median(windows, axis=0)
        window = (float(a[0]), float(a[1]), float(a[2]), float(a[3]))

    # 2. The median, in strips for memory, and how far the cards differ from it.
    strips = [slice(y, y + 64) for y in range(0, h, 64)]
    image = np.concatenate([np.median(stack[:, r], axis=0) for r in strips]).astype(np.uint8)
    spread = np.concatenate([np.mean(np.abs(stack[:, r].astype(np.int16) - image[r]), axis=0) for r in strips]).max(2)
    if window:
        u, v = w / 600, h / 825
        everything = np.concatenate([stack, more]) if len(more) else stack
        for text, (x0, y0, x1, y1) in boxes(found[0][0], found[0][0].meta["category"] != "Pokemon"):
            part = np.s_[max(0, round(y0 * v)):round(y1 * v), max(0, round(x0 * u)):round(x1 * u)]
            image[part] = emptied((everything if text in HELPED else stack)[(slice(None), *part)], u, FIXED.get(text, 0),
                                  text == "species" or (text == "value" and era(found[0][0]) in PLAIN_BARS))

        if design in fields.PREVIOUS and found[0][0].meta.get("stage") not in (None, "Basic"):
            # The rim of the picture of the previous stage reaches into the place of the attacks.
            part = around(fields.PREVIOUS[design], image.shape, 0)
            image[part] = np.median(stack[(slice(None), *part)], axis=0).astype(np.uint8)

    # 3. The art.
    alpha = np.full((h, w), 255, np.uint8)
    if window:
        a = window
        alpha[round(a[1] * h):round(a[3] * h), round(a[0] * w):round(a[2] * w)] = 0
        stage = found[0][0].meta.get("stage")
        if stage and found[0][0].meta["category"] == "Pokemon":
            # Labels that reach into the window stay, and the picture of the previous stage is a window as well.
            agree = cv2.morphologyEx((cv2.GaussianBlur(spread.astype(np.float32), (0, 0), w / 600) < AGREE).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) * 255
            for place in stage_places(design, stage == "Basic"):
                part = around(place, alpha.shape, 4)
                # The bar behind "Evolves from" is one piece, also where the names differ.
                bar = place == fields.PLACES[design, "Pokemon"].get("evolves")
                size = round((WIDE if bar else LABEL) * w / 1200)
                solid = agree[part] if place == fields.PREVIOUS.get(design) else cv2.morphologyEx(
                    cv2.copyMakeBorder(agree[part], 0, 0, size, size, cv2.BORDER_CONSTANT), cv2.MORPH_CLOSE, np.ones((1, 2 * size + 1), np.uint8))[:, size:-size]
                alpha[part] = np.maximum(alpha[part], solid)
            if stage != "Basic" and design in fields.PREVIOUS:
                part = around(fields.PREVIOUS[design], alpha.shape, -10)  # without its rim
                alpha[part] = picture(agree[part], alpha[part])
    else:
        alpha = np.clip((40 - cv2.GaussianBlur(spread.astype(np.float32), (0, 0), 1)) * 20, 0, 255).astype(np.uint8)
    return np.dstack([image, alpha]), window, len(keep)


def repaired(image: np.ndarray, small: np.ndarray, card: Card) -> np.ndarray:
    """A frame from large images (BGRA) with the text areas of the one from all small images, where both differ: with few
    cards a patch stays where every card has a letter, and all the small ones together show what is behind.

    Flow:
      1. Lay the small frame on the large one.
      2. In the places of the texts, find where the blurred frames differ, and mix there with a soft edge.
    """
    # 1.
    h, w = image.shape[:2]
    small = cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
    solid = [np.where(f[..., 3:] > 128, f[..., :3], 128).astype(np.uint8) for f in (image, small)]
    moved = aligned(np.stack([solid[0], solid[0], solid[1]]))[2]

    # 2.
    u = w / 600
    places = np.zeros((h, w), np.uint8)
    for _, (x0, y0, x1, y1) in boxes(card, card.meta["category"] != "Pokemon"):
        places[max(0, round(y0 * u)):round(y1 * u), max(0, round(x0 * u)):round(x1 * u)] = 1
    places &= (image[..., 3] == 255) & (small[..., 3] > 250)
    differs = np.abs(cv2.GaussianBlur(solid[0], (0, 0), 2 * u).astype(np.int16) - cv2.GaussianBlur(moved, (0, 0), 2 * u)).max(2) > PATCH
    size = 2 * round(8 * u) + 1
    mask = cv2.morphologyEx(np.pad((differs & (places > 0)).astype(np.uint8), size), cv2.MORPH_CLOSE, np.ones((size, size), np.uint8))[size:-size, size:-size]
    mask = cv2.dilate(mask, np.ones((size // 2 | 1, size // 2 | 1), np.uint8)) & places
    weight = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 2 * u)[..., None]
    return np.dstack([(image[..., :3] * (1 - weight) + moved * weight).round().astype(np.uint8), image[..., 3]])


def unstamped(image: np.ndarray, card: Card) -> np.ndarray:
    """A frame of the first sets without the 1st edition stamp: its place from cards of the same energy type that have none.

    Flow:
      1. The cards without the black disc in the middle of the stamp, and their median, laid on the frame.
      2. Paste its place, plus the smooth difference of the colours around it, with a soft edge.
    """
    # 1.
    group = [c for k, v in kinds().items() if k[0] == "en" and k[2:4] == (card.meta["category"], card.type) for c in v
             if c.set["id"] in UNSTAMPED and c.low and (c.meta.get("rarity") or "") in ("Common", "Uncommon", "Rare")]

    def stamp(img: np.ndarray) -> bool:
        s = img.shape[1] / 600
        disc, all_ = (img[round(b * s):round(d * s), round(a * s):round(c * s)].mean(axis=2) for a, b, c, d in (DISC, EDITION))
        return float(np.median(all_) - np.median(disc)) > BLACK

    clean = [img for c in group if not stamp(img := loosened(c, cv2.imread(str(c.low))))][:MOST]
    if len(clean) < 5:  # enough for so small a place without text
        return image
    h, w = image.shape[:2]
    solid = np.where(image[..., 3:] > 128, image[..., :3], 128).astype(np.uint8)
    size = clean[0].shape[1::-1]
    middle = np.median(aligned(np.stack([cv2.resize(c, size) for c in clean])), axis=0).astype(np.uint8)
    middle = aligned(np.stack([solid, solid, cv2.resize(middle, (w, h), interpolation=cv2.INTER_CUBIC)]))[2]

    # 2.
    u = w / 600
    x0, y0, x1, y1 = (round(v * u) for v in EDITION)
    place = np.zeros((h, w), np.float32)
    place[y0:y1, x0:x1] = 1
    ring = (cv2.dilate(place, np.ones((round(12 * u) | 1,) * 2, np.uint8)) - place) * (image[..., 3] == 255)
    ring[:, :x0 + 1] = ring[:, x1 - 1:] = 0  # only above and below: at the sides are the border and the bar with the species
    near = np.maximum(cv2.GaussianBlur(ring, (0, 0), 12 * u), 1e-4)[..., None]
    step = np.clip(cv2.GaussianBlur((solid.astype(np.float32) - middle) * ring[..., None], (0, 0), 12 * u) / near, -25, 25)
    weight = cv2.GaussianBlur(place, (0, 0), 1.5 * u)[..., None] * (image[..., 3:] == 255)
    return np.dstack([(image[..., :3] * (1 - weight) + (middle + step) * weight).round().clip(0, 255).astype(np.uint8), image[..., 3]])


def of_kind(same: list[Card]) -> tuple[np.ndarray, tuple[float, float, float, float] | None, int]:
    """The frame of the cards of one kind, as `frame`, from the images that suit it best."""
    chosen = files(same)
    image, window, used = frame(chosen, helpers(chosen))
    card = chosen[0][0]
    if chosen[0][1] == card.high and era(card) in BUSY and window:
        small = [(c, c.low) for c in same if c.low]
        if len(small) >= ENOUGH:
            image = repaired(image, frame(small, helpers(small))[0], card)
    if window and era(card) in ("base", "gym", "neo") and card.meta["category"] == "Pokemon":
        image = unstamped(image, card)
    return image, window, used


def best(found: list[Card], count: int) -> list[tuple[float, Card]]:
    """The most typical cards by their small images, with the similarity to the average. These are the ones
    worth having in high resolution."""
    with ThreadPoolExecutor(6) as pool:
        vectors = np.stack(list(pool.map(lambda c: edge_vector(cv2.imread(str(c.low), cv2.IMREAD_COLOR)), found)))
    alike = vectors @ np.median(vectors, axis=0)
    return [(float(alike[i]), found[i]) for i in np.argsort(-alike)[:count]]


def with_art(framed: np.ndarray, window: tuple[float, float, float, float], art: np.ndarray) -> np.ndarray:
    """The artwork fills the window, cut at the longer sides, under the frame."""
    h, w = framed.shape[:2]
    x0, y0, x1, y1 = (round(v * s) for v, s in zip(window, (w, h, w, h)))
    s = max((x1 - x0) / art.shape[1], (y1 - y0) / art.shape[0])
    big = cv2.resize(art, (max(x1 - x0, round(art.shape[1] * s)), max(y1 - y0, round(art.shape[0] * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    left, top = (big.shape[1] - (x1 - x0)) // 2, (big.shape[0] - (y1 - y0)) // 2
    below = np.full((h, w, 3), 255, np.uint8)
    below[y0:y1, x0:x1] = big[top:top + y1 - y0, left:left + x1 - x0]
    a = framed[..., 3:] / 255
    return np.rint(framed[..., :3] * a + below * (1 - a)).astype(np.uint8)


def matches(wanted: Sequence[str | None], kind: Sequence[str]) -> bool:
    """Whether a kind of `kinds` is one of the wanted ones. None: any; `a/b`: one of the two."""
    return all(a is None or b.lower() in a.lower().split("/") for a, b in zip(wanted, kind))


def file_of(wanted: Sequence[str | None], folder: Path = OUT) -> Path:
    return folder / ("-".join(a.replace(" ", "_").replace("/", "+") for a in wanted if a) + ".png")


def made(wanted: Sequence[str | None], folder: Path = OUT) -> tuple[Path, np.ndarray, tuple[float, float, float, float] | None, str | None]:
    """The frame of one kind, `wanted` in the order of FIELDS: its file, the picture, its window and the era. Takes 4 to 9 s."""
    found = {k: v for k, v in kinds().items() if matches(wanted, k)}
    group = [c for v in found.values() for c in v]
    chosen = files(group)
    if len(chosen) < ENOUGH:
        raise SystemExit(f"only {len(chosen)} cards match, at least {ENOUGH} are needed; see --list")
    image, window, used = of_kind(group)
    file = file_of(wanted, folder)
    folder.mkdir(parents=True, exist_ok=True)
    design = era(chosen[0][0])
    if wanted[4] in ("Stage1", "Stage2") and window and design:
        # Evolved Pokémon are the Basic frame with a piece on it, so the rest comes from the cards of both.
        same = [c for k, v in kinds().items() if k[4] == "Basic" and k[5] in ("Common", "Uncommon") and matches(wanted[:4], k) for c in v]
        if len(files(same)) >= ENOUGH:
            below, window, more = of_kind(same)
            piece = stage_piece(below, image, design)
            cv2.imwrite(str(file.with_name(f"{file.stem}-piece.png")), piece)
            image = pasted(below, piece)
            print(f"wrote its piece {file.stem}-piece.png, for the Basic frame from {more} cards")
    cv2.imwrite(str(file), image)
    print(f"wrote {file.relative_to(ROOT)}  {image.shape[1]}x{image.shape[0]} px from {used} cards, {'art window' if window else 'full art'}")
    return file, image, window, design


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in FIELDS:
        p.add_argument(f"--{name}", default="en" if name == "lang" else None)
    p.add_argument("--list", action="store_true", help="show the kinds with enough cards; the other options narrow it down")
    p.add_argument("--art", type=Path, help="your own artwork")
    p.add_argument("--best", type=int, metavar="N", help="list the N most typical cards and whether their large image is there, instead of a frame")
    args = p.parse_args()
    wanted = [getattr(args, n) for n in FIELDS]
    found = {k: v for k, v in kinds().items() if matches(wanted, k)}
    if args.list:
        for k, v in sorted(found.items()):
            if len(f := files(v)) >= ENOUGH:
                print(f"{len(f):4} {'600' if f[0][1].suffix == '.png' else '245'} px  " + "  ".join(f"--{n} '{a}'" for n, a in zip(FIELDS, k)))
        return
    if args.best:
        ranked = best([c for v in found.values() for c in v], args.best)
        for similarity, c in ranked:
            print(f"{similarity:.2f}  {'have it' if c.high else 'missing'}  {c.uid}  {c.name}")
        print(f"{sum(not c.high for _, c in ranked)} of {len(ranked)} large images are missing")
        return
    file, image, window, _ = made(wanted)
    if args.art:
        art = cv2.imread(str(args.art), cv2.IMREAD_COLOR)
        if art is None:
            raise SystemExit(f"cannot read {args.art}")
        cv2.imwrite(str(file.with_name(f"{file.stem}-card.png")), with_art(image, window or FULL_ART, art))


if __name__ == "__main__":
    main()
