"""Stamp shapes from the local card collection: cards of a group share the stamp but not the art, so
what stays the same after their stamps are aligned is the stamp. The outline of a set logo comes from
TCGdex's logo file where it is the same shape (logos.py). Other stamps (PLACED) start from their place on one card, given
by hand; the edges are averaged over all listed cards, on which they are found with that first card.

  uv run lab/stamps/stamps.py   ->  src/card_straightener/stamps.npz, out/stamps/stamps.jpg, out/icons/cutouts/stamp/ (about 40 s)
"""

from __future__ import annotations

import itertools
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import put_text
from card_straightener.stamps import SURE, agreement, edge_map

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, ROOT, H, W, load
from logos import outline

OUT = ROOT / "out" / "stamps"
CUTOUTS = ROOT / "out" / "icons" / "cutouts" / "stamp"  # shown by lab/icons/catalogue.py
SV, SWSH = "cache/images/en/sv/svp/{:03d}.low.webp", "cache/images/en/swsh/swshp/SWSH{:03d}.low.webp"
# The prerelease promos come in fours per set, with the logo of the set (metadata: stamp set-logo).
GROUPS = {name: [kind.format(i) for i in range(first, first + 4)] for name, kind, first in (
    ("Scarlet & Violet", SV, 5), ("Paldea Evolved", SV, 19), ("Obsidian Flames", SV, 36), ("Paradox Rift", SV, 57),
    ("Temporal Forces", SV, 89), ("Twilight Masquerade", SV, 115), ("Stellar Crown", SV, 133), ("Surging Sparks", SV, 151),
    ("Journey Together", SV, 181), ("Sword & Shield", SWSH, 6), ("Rebel Clash", SWSH, 22), ("Darkness Ablaze", SWSH, 35),
    ("Vivid Voltage", SWSH, 66), ("Battle Styles", SWSH, 88), ("Chilling Reign", SWSH, 112), ("Evolving Skies", SWSH, 122),
    ("Fusion Strike", SWSH, 168), ("Brilliant Stars", SWSH, 185), ("Astral Radiance", SWSH, 205), ("Lost Origin", SWSH, 240),
    ("Silver Tempest", SWSH, 269))}
# The two Pikachu differ only in the digits, so they are one stamp.
PIKACHU = {"25th celebration": [SWSH.format(i) for i in (133, 134, 135, 136, 137, 140)],
           "30th celebration": [str(ROOT / f"examples/2M6P_Classic_EN_{i}-2x.png") for i in (12, 21, 29, 3, 5, 6, 9)]}
GROUPS |= PIKACHU
# In px of the 245 px picture: patch to search with, room added around it, places to take it from.
LOGO = ((78, 40), (30, 14), (12, 155), range(115, 143, 5))
# The Pikachu moves around and a patch of it is mostly plain, so its face is given by hand: x, y on the first card.
FACE, FACE_ROOM = (42, 26), (12, 30)
SPECK = 9  # px of the fine picture, smaller pieces are no letters
FINE = 3  # the masks are this much finer than the 245 px picture
SHARP = ("2M6P_Classic_EN_21-2x.png", (193, 177))  # scan for the shape of the Pikachu, and its face there
FACES = {"25th celebration": (194, 215), "30th celebration": (193, 139)}
FOUND = 0.6  # agreement from which a card counts as having the same stamp
SAME = 26  # largest spread (0..255) of a colour that counts as the same


def yellow(stack: np.ndarray) -> np.ndarray:
    """The golden letters, on all cards of a stack of patches (BGR)."""
    return (stack[..., 1:].min(-1) - stack[..., 0] > 50).all(0)


def badge(stack: np.ndarray) -> np.ndarray:
    """What a closed black border surrounds, with the border."""
    dark = (stack[0].max(-1) < 125).astype(np.uint8)
    _, lab, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    dark = (lab == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = cv2.drawContours(dark, contours, -1, 1, cv2.FILLED)
    return cv2.morphologyEx(filled, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0


def flake(stack: np.ndarray) -> np.ndarray:
    """White on the first card, and also where the patch is turned over: the frame below the snowflake has no counterpart above it. Others are less white."""
    white = stack[0].min(-1) > 155
    return white & white[::-1] & white[:, ::-1]


@dataclass(frozen=True)
class Placed:
    """A stamp whose place on the first of its cards is known."""

    files: tuple[str, ...]
    box: tuple[float, float, float, float]  # left, top, right, bottom in px of the 245 px picture
    shape: float | Callable[[np.ndarray], np.ndarray]  # radius of the corners, or what tells its pixels in a stack of patches
    corners: dict[int, tuple[float, float]] = field(default_factory=dict)  # number of a card -> its left and top there, roughly, where a search on the whole card fails
    sure: float = SURE  # agreement from which it counts: at least 0.05 above the best of all 29,000 other pictures of the collection (January 2027)
    differs: float = 1.0  # share of the height from which it differs from card to card, such as a year: covered, but not compared


@dataclass(frozen=True)
class Lettered:
    """A stamp of letters, perhaps with a symbol, without a plate behind them: only they belong to it. Cut out of the first card, which shows them most
    clearly; all places in px of the 245 px picture."""

    files: tuple[str, ...]
    box: tuple[float, float, float, float]  # on the first card
    parts: tuple[tuple[tuple[float, float, float, float], Callable[[np.ndarray], np.ndarray]], ...]  # where letters are, and what tells their pixels (BGR, float)
    corners: tuple[tuple[float, float], ...]  # left and top of the box on the other cards, roughly
    circle: tuple[float, float, float] | None = None  # middle and radius of a symbol, as a whole
    outline: int = FINE  # px of the fine picture that belong to a letter around it
    sure: float = SURE


def golden(c: np.ndarray) -> np.ndarray:
    return (c[..., 2] - c[..., 0] > 60) & (c[..., 2] > 165) & (c[..., 1] > 135)


def red(c: np.ndarray) -> np.ndarray:
    return (c[..., 2] > 110) & (c[..., 2] - c[..., 1] > 22) & (c[..., 2] - c[..., 0] > 30)


def strong_red(c: np.ndarray) -> np.ndarray:
    return (c[..., 2] > 150) & (c[..., 1] < 85) & (c[..., 0] < 90)


def black(c: np.ndarray) -> np.ndarray:
    return c.max(-1) < 85


XYP, EN = "cache/images/en/xy/xyp/XY{}.low.webp", "cache/images/en/{}.low.webp"
SAVED = str(ROOT / "out/stamps/saved/{}.png")  # pictures that the user saved by hand (saved.py)
# Found by comparing one sample of each with all 26,674 small images of the collection (plan 54), then looked at. Of the 57 cards with
# the League stamp and the 27 with that of the Gym some are left for check.py (MORE).
PLACED = {
    "Pokémon League": Placed((EN.format("bw/bw1/107"), *(EN.format(f"bw/bw1/{i}") for i in (108, 109, 110, 111)), *(XYP.format(i) for i in (203, 204, 205, 206)),
                              *(EN.format(f) for f in ("xy/xy9/2", "xy/xy10/12", "xy/xy0/22", "bw/bw9/17", "bw/bw7/28", "swsh/swsh4/111", "swsh/swsh2/107"))), (189.3, 259.8, 227.7, 303.5), 3.3),
    "Pokémon Card Gym": Placed((str(ROOT / "examples/m-p-168_gastly.webp"), *(f"cache/images/zh-tw/S/S-P/{i:03d}.low.webp" for i in (67, 68, 69)),
                                *(f"cache/images/th/S/S-P/{i:03d}.low.webp" for i in (2, 5, 7))), (201.5, 139, 238, 176), 2),
    "World Championships": Placed((EN.format("sv/svp/045"), EN.format("swsh/swshp/SWSH296"), EN.format("sv/svp/150"), EN.format("sm/smp/SM148")), (128, 141, 222, 172), yellow, differs=0.7, sure=0.6),
    "Play! Pokémon": Placed((EN.format("sv/svp/101"),), (195, 131, 238, 162.6), 2, sure=0.6),
    "Snowflake": Placed((EN.format("swsh/swshp/SWSH153"), SAVED.format("white-snowflake_Delibird-46-jpg"), SAVED.format("white-snowflake_Eiscue-ex-42-jpg")), (180, 106, 241, 166), flake, {1: (180, 107), 2: (180.5, 104.5)}, sure=0.35),
    "Golden snowflake": Placed(tuple(SAVED.format(f"golden-snowflake_{n}-jpg") for n in ("Riolu-61", "Shinx-98")), (196, 139.5, 225, 168), yellow, sure=0.45),
    "Battle Road": Placed(tuple(EN.format(f"bw/bwp/BW{i}") for i in (29, 30, 31)), (165.5, 250, 222.5, 308), badge, sure=0.55),
}
LETTERED = {
    "Winner": Lettered((SAVED.format("winner_Oran-Berry-85-jpg"), EN.format("pop/np/11"), EN.format("pop/np/4"), SAVED.format("winner_Flygon-25-jpg")), (141, 136, 221, 161),
                       (((167, 142, 217.5, 155), golden),), ((136, 132), (144, 133), (145, 135)), (153.7, 148.4, 11.3), sure=0.43),
    "Prerelease": Lettered(tuple(SAVED.format(f"pokeball-prerelease_{n}") for n in ("Dragonair-28-jpg", "Raichu-27-jpg", "Armaldo-1-3-jpg")), (126, 132, 220, 156),
                           (((151, 138, 220, 150), golden),), ((130, 145), (123.5, 129.5)), (138.3, 144, 11.5), sure=0.42),
    "Pokémon Center": Lettered(tuple(SAVED.format(f"pokemon-center_{n}-jpg") for n in ("Nidorina-101", "Noctowl-141", "Lechonk-155")), (161, 265, 243, 280),
                               (((177, 265.5, 243, 279), black),), ((160, 267.5), (161, 146)), (169, 272.5, 7.5), sure=0.52),
    "GameStop": Lettered(tuple(SAVED.format(f"gamestop_{n}-jpg") for n in ("Iron-Moth-28", "Flapple-22", "Ogerpon-24")), (162.5, 148.5, 236, 165.5),
                         (((162.5, 148.5, 236, 165.5), strong_red),), ((162, 150), (164, 146.5)), sure=0.68),
    "EB Games": Lettered(tuple(SAVED.format(n) for n in ("eb-games_Jangmo-o-75-jpg", "pokeball-prerelease_Iron-Moth-28-2-jpg")), (142, 145, 222, 159.5),
                         (((142, 145, 165, 159.5), red), ((163.5, 145, 222, 159.5), black)), ((163, 149.5),), sure=0.58),
    "McDonald's": Lettered(tuple(SAVED.format(f"m-mcdonalds_{n}-png") for n in ("Servine-1-2", "Weedle-1")), (200, 147, 221.5, 166),
                           (((200, 147, 221.5, 166), golden),), ((198, 147),), sure=0.65),
}
MORE = {
    "EB Games": [SAVED.format(f"eb-games_{n}-jpg") for n in ("Gengar-50", "Iron-Moth-28")],  # photos at a slight angle
    "McDonald's": [SAVED.format("m-mcdonalds_Furfrou-12-2-png")],  # hardly visible
    "Winner": [EN.format("pop/np/9")],
    "World Championships": [f"cache/images/{f}.low.webp" for f in ("it/sv/svp/150", "de/sv/svp/045", "pt/sv/svp/045", "fr/sv/svp/045", "es/sv/svp/045", "fr/swsh/swshp/SWSH296", "it/swsh/swshp/SWSH296")],
    "Pokémon League": [*(XYP.format(i) for i in (202, 207, 208, 209, 210)), *(EN.format(f) for f in (
        "bw/bwp/BW100", "bw/bw2/95", "bw/bw3/2", "bw/bw3/92", "bw/bw5/36", "bw/bw6/11", "bw/bw6/24", "bw/bw7/72", "bw/bw7/99", "bw/bw7/120", "bw/bw11/29", "bw/bw11/52",
        "xy/xy0/17", "xy/xy0/19", "xy/xy0/34", "xy/xy0/36", "xy/xy1/20", "xy/xy1/21", "xy/xy1/45", "xy/xy1/102", "xy/xy1/123", "xy/xy2/91", "xy/xy3/15", "xy/xy3/44", "xy/xy3/81",
        "xy/xy4/61", "xy/xy4/82", "xy/xy4/93", "xy/xy8/102", "xy/xy10/10", "xy/xy10/13", "xy/xy11/25", "xy/xy11/81", "swsh/swsh2/174", "swsh/swsh4/46", "swsh/swsh4/76"))],
    "Pokémon Card Gym": [*(f"cache/images/zh-tw/S/S-P/{i:03d}.low.webp" for i in (70, 71, 72, 73)), *(f"cache/images/th/S/S-P/{i:03d}.low.webp" for i in range(1, 21) if i not in (2, 5, 7))],
}
REACH = 2  # px around `Placed.corners`
NEAR = 3  # px of the 245 px picture around a stamp of PLACED


def outline_of(p: Placed, stack: np.ndarray) -> np.ndarray:
    """The shape of a stamp (0/1, FINE times as large) on its patches: a plate with round corners, or the pixels that `Placed.shape` tells."""
    h, w = stack.shape[1:3]
    x0, y0 = (int(v) - NEAR for v in p.box[:2])
    if callable(p.shape):
        fine = np.stack([cv2.resize(c, (FINE * w, FINE * h), interpolation=cv2.INTER_CUBIC) for c in stack.astype(np.float32)])
        m = p.shape(fine).astype(np.uint8)
        _, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        m = np.isin(lab, 1 + np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= 4 * FINE * FINE)).astype(np.uint8)
        if p.differs < 1:  # the lower part as a whole: from the leftmost to the rightmost pixel that any card has there
            low = round(p.differs * FINE * h)
            some = np.max([p.shape(c[None]) for c in fine], axis=0)[low:, FINE * w // 4:FINE * w * 3 // 4]
            a, b = np.flatnonzero(some.mean(1) > 0.1), np.flatnonzero(some.mean(0) > 0.2)
            m[low:] = 0
            m[low + a[0]:low + a[-1] + 1, FINE * w // 4 + b[0]:FINE * w // 4 + b[-1] + 1] = 1
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (FINE, FINE)))
    else:
        yy, xx = (np.mgrid[:FINE * h, :FINE * w] + 0.5) / FINE
        a, b, c, d = np.array(p.box) - (x0, y0, x0, y0)
        dx, dy = (np.maximum(np.maximum(low + p.shape - at, at - high + p.shape), 0) for at, low, high in ((xx, a, c), (yy, b, d)))
        m = (np.hypot(dx, dy) <= p.shape).astype(np.uint8)
    return m


def placed(p: Placed) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The patches (BGR) of a stamp on its cards, its shape (0/1, FINE times as large) and where it is compared (0/1).

    Flow:
      1. The same patch on every card, found by the edges of the first one.
      2. The shape: a plate with round corners, or the pixels of its colour with what they enclose.
      3. Compared are the shape and the pixels beside it, without what differs from card to card.
    """
    # 1. The patches.
    x0, y0 = (int(v) - NEAR for v in p.box[:2])
    x1, y1 = (int(np.ceil(v)) + NEAR for v in p.box[2:])
    cards = [load(COLLECTION / f) for f in p.files]
    h, w = y1 - y0, x1 - x0
    stack = [cards[0][y0:y1, x0:x1]]
    inside = (cv2.resize(outline_of(p, np.stack(stack)).astype(np.uint8) * 255, (w, h), interpolation=cv2.INTER_AREA) > 100)[NEAR:-NEAR, NEAR:-NEAR]
    seed = np.maximum(edge_map(stack[0])[NEAR:-NEAR, NEAR:-NEAR], 1) * inside
    for i, (f, card) in enumerate(zip(p.files[1:], cards[1:]), 1):
        scores = agreement(edge_map(card), seed)
        if i in p.corners:
            rows, columns = np.ogrid[:scores.shape[0], :scores.shape[1]]
            scores = np.where(np.maximum(abs(columns - p.corners[i][0]), abs(rows - p.corners[i][1])) <= REACH, scores, -1)
        _, score, _, (x, y) = cv2.minMaxLoc(scores.astype(np.float32))
        print(f"  {f}: {score:.2f} at {x, y}")
        big = cv2.copyMakeBorder(card, NEAR, NEAR, NEAR, NEAR, cv2.BORDER_REPLICATE)
        stack.append(big[y:y + h, x:x + w])
    out = np.stack(stack).astype(np.float32)

    # 2. The shape.
    m = outline_of(p, out)

    # 3. What is compared.
    small = (cv2.resize(m * 255, (w, h), interpolation=cv2.INTER_AREA) > 100).astype(np.uint8)
    compared = cv2.dilate(small, np.ones((3, 3), np.uint8)) if callable(p.shape) else small
    compared[round(p.differs * h):] = 0
    return out, m, compared


def sharp(file: str) -> np.ndarray:
    """A card, FINE times as large as the 245 px picture."""
    return cv2.resize(cv2.imread(str(COLLECTION / file)), (FINE * W, FINE * H), interpolation=cv2.INTER_CUBIC)


def lettered(p: Lettered) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """As `placed`, for a stamp of letters.

    Flow:
      1. The shape: the letters of the first card by their colour, without specks, with a narrow outline.
      2. The patches of the other cards, where the edges of the letters agree best, to a third of a px.
      3. Compared are the shape and the pixels beside it.
    """
    # 1.
    x0, y0 = (int(v) - NEAR for v in p.box[:2])
    w, h = int(np.ceil(p.box[2])) + NEAR - x0, int(np.ceil(p.box[3])) + NEAR - y0
    cards = [cv2.copyMakeBorder(sharp(f), *[FINE * NEAR * 2] * 4, cv2.BORDER_REPLICATE) for f in p.files]

    def cut(card: np.ndarray, x: int, y: int) -> np.ndarray:
        """The patch at a place in px of the fine picture."""
        x, y = x + FINE * NEAR * 2, y + FINE * NEAR * 2
        return card[y:y + FINE * h, x:x + FINE * w]

    first = cut(cards[0], FINE * x0, FINE * y0).astype(np.float32)
    m = np.zeros(first.shape[:2], np.uint8)
    for (a, b, c, d), tells in p.parts:
        area = np.s_[round(FINE * (b - y0)):round(FINE * (d - y0)), round(FINE * (a - x0)):round(FINE * (c - x0))]
        m[area] |= tells(first[area]).astype(np.uint8)
    _, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    m = np.isin(lab, 1 + np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] >= SPECK)).astype(np.uint8)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * p.outline - 1,) * 2))
    if p.circle:
        cv2.circle(m, (round(FINE * (p.circle[0] - x0)), round(FINE * (p.circle[1] - y0))), round(FINE * p.circle[2]), 1, -1)
    compared = cv2.dilate((cv2.resize(m * 255, (w, h), interpolation=cv2.INTER_AREA) > 100).astype(np.uint8), np.ones((3, 3), np.uint8))

    # 2.
    small = [cv2.resize(first, (w, h), interpolation=cv2.INTER_AREA)]
    seed = np.maximum(edge_map(small[0].astype(np.uint8)), 1) * compared
    for f, card, corner in zip(p.files[1:], cards[1:], p.corners):
        best = (-1.0, small[0], (0.0, 0.0))
        x, y = (round(FINE * (v - NEAR)) for v in corner)
        for dx, dy in itertools.product(range(-FINE * REACH, FINE * REACH + 1), repeat=2):
            patch = cut(card, x + dx, y + dy)
            if patch.shape[:2] == (FINE * h, FINE * w):
                patch = cv2.resize(patch, (w, h), interpolation=cv2.INTER_AREA)
                score = float(agreement(edge_map(patch), seed)[0, 0])
                if score > best[0]:
                    best = score, patch.astype(np.float32), ((x + dx) / FINE + NEAR, (y + dy) / FINE + NEAR)
        print(f"  {Path(f).name}: {best[0]:.2f} at {best[2][0]:.1f}, {best[2][1]:.1f}")
        small.append(best[1])
    return np.stack(small), m, compared


def align(cards: list[np.ndarray], size: tuple[int, int], lefts, tops, reach: int = 8) -> tuple[list[tuple[int, int] | None], float]:
    """Where each card has the patch that the cards agree on best (None: not found): tries places on
    every card as the seed. In grey, as this is only for the position."""
    (w, h), best = size, ([], -1.0)
    grey = [cv2.cvtColor(c, cv2.COLOR_BGR2GRAY) for c in cards]
    first, last = max(0, tops[0] - reach), tops[-1] + h + reach
    for c, x, y in itertools.product(grey if len(tops) > 1 else grey[:1], lefts, tops):
        seed = c[y:y + h, x:x + w]
        if seed.std() < 25:  # nearly plain, agrees with anything
            continue
        found = [cv2.minMaxLoc(cv2.matchTemplate(o[first:last], seed, cv2.TM_CCOEFF_NORMED)) for o in grey]
        value = float(np.mean([v if v >= FOUND else 0 for _, v, _, _ in found]))
        if value > best[1]:
            best = ([(p[0], p[1] + first) if v >= FOUND else None for _, v, _, p in found], value)
    return best


def patches(cards: list[np.ndarray], at: list[tuple[int, int] | None], size: tuple[int, int], room: tuple[int, int]) -> np.ndarray:
    """The found patches with room around them; outside the card NaN."""
    out = []
    for c, p in zip(cards, at):
        if p:
            big = cv2.copyMakeBorder(c.astype(np.float32), room[1], room[1], room[0], room[0], cv2.BORDER_CONSTANT, value=(np.nan,) * 3)
            out.append(big[p[1]:p[1] + size[1] + 2 * room[1], p[0]:p[0] + size[0] + 2 * room[0]])
    return np.stack(out)


def shape(stack: np.ndarray, others: np.ndarray | None) -> np.ndarray:
    """Where the aligned patches agree (0/1), as one piece without holes.

    Flow:
      1. Agreement of nearly all cards.
      2. Without the card's frame: `others` (cards of other groups, same place) have it as well.
      3. Without crumbs; the largest piece, holes filled.
    """
    # 1. Agreement; pixels outside of some cards do not count against it.
    stack = np.where(np.isnan(stack).all(0), 0, stack)
    middle = np.nanmedian(stack, axis=0)
    off = np.sort(np.nan_to_num(np.abs(stack - middle).max(3)), axis=0)
    spread = off[-1] if len(stack) <= 4 else off[-1 - len(stack) // 4]
    m = (cv2.GaussianBlur(np.where(np.isnan(middle).any(2), 255, spread).astype(np.float32), (3, 3), 0) < SAME).astype(np.uint8)

    # 2. The frame.
    if others is not None:
        m[np.mean(np.nan_to_num(np.abs(others - middle).max(3), nan=0) < SAME, axis=0) > 0.5] = 0

    # 3. One piece.
    m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    _, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    if len(stats) < 2:
        return m
    m = (lab == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    m = cv2.copyMakeBorder(cv2.drawContours(m, contours, -1, 1, cv2.FILLED), 12, 12, 12, 12, cv2.BORDER_CONSTANT)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 9)))  # bites that the frame line left
    return (cv2.GaussianBlur(m * 255, (0, 0), 1.5) > 110).astype(np.uint8)[12:-12, 12:-12]


def trim(m: np.ndarray, color: np.ndarray) -> np.ndarray:
    """The shape without the light bar of the card's frame at its lower edge: light grey pixels that
    are connected to the outside below the shape."""
    light = ((color.min(2) > 150) & (np.ptp(color, axis=2) < 40)).astype(np.uint8)
    light[:np.flatnonzero(m.any(1)).mean().astype(int)] = 0  # only the lower half
    _, lab = cv2.connectedComponents(light, connectivity=4)
    outside = np.unique(lab[(m == 0) & (light > 0)])
    m = np.where(np.isin(lab, outside[outside > 0]), 0, m).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    return (cv2.GaussianBlur(m * 255, (0, 0), FINE) > 127).astype(np.uint8)


def pikachu(file: str, place: tuple[int, int]) -> np.ndarray:
    """The Pikachu's shape (0/1, FINE times as large as the patch) by its colours, from a sharp scan
    with neither its yellow nor black around it. What stays the same over the cards is no help here:
    the digits differ, and the anniversary cards share a golden border right behind the ear."""
    card = cv2.resize(cv2.imread(file), (FINE * W, FINE * H), interpolation=cv2.INTER_CUBIC)
    x, y = (FINE * (p - r) for p, r in zip(place, FACE_ROOM))
    w, h = (FINE * (s + 2 * r) for s, r in zip(FACE, FACE_ROOM))
    part = card[y:y + h, x:x + w].astype(int)
    near = [np.abs(part - color).max(2) < 45 for color in ((0, 221, 255), (10, 10, 10), (30, 30, 235))]  # face, ear tips, digits
    m = np.pad(np.any(near, axis=0).astype(np.uint8), ((0, h - part.shape[0]), (0, w - part.shape[1])))
    _, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
    m = (lab == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    m = cv2.drawContours(m, contours, -1, 1, cv2.FILLED)
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))  # its white outline
    return (cv2.GaussianBlur(m * 255, (0, 0), 1.5) > 127).astype(np.uint8)


def row_of(name: str, stack: np.ndarray, fine: np.ndarray, color: np.ndarray) -> np.ndarray:
    """For the contact sheet: four patches, the shape, and the median within it."""
    big = [cv2.resize(np.nan_to_num(p).astype(np.uint8), fine.shape[::-1], interpolation=cv2.INTER_CUBIC) for p in (*stack[:4], color)]
    row = np.hstack([*big[:-1], cv2.merge([fine * 255] * 3), big[-1] * fine[..., None]])
    canvas = np.zeros((FINE * (FACE[1] + 2 * FACE_ROOM[1]) + 4, 6 * FINE * (LOGO[0][0] + 2 * LOGO[1][0]) + 8, 3), np.uint8)
    canvas[:row.shape[0], :row.shape[1]] = row
    put_text(canvas, name, (4, 16), scale=0.5)
    return canvas


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    CUTOUTS.mkdir(parents=True, exist_ok=True)
    everything = {name: [load(COLLECTION / f) for f in files] for name, files in GROUPS.items()}
    names, rows, saved = [], [], {}
    figures = []
    for name, cards in everything.items():
        if name in PIKACHU:
            at, score = align(cards, FACE, FACES[name][:1], FACES[name][1:], reach=H)
            at = [p if p and p[0] > 180 else None for p in at]  # further left are only wrong finds
            figures.append(patches(cards, at, FACE, FACE_ROOM))
            print(f"{name}: agreement {score:.2f}, at {at}")
            if len(figures) < len(PIKACHU):
                continue
            name, stack = "Pikachu", np.concatenate(figures)
            fine = pikachu(str(ROOT / "examples" / SHARP[0]), SHARP[1])
            m = cv2.resize(fine, stack.shape[2:0:-1], interpolation=cv2.INTER_AREA)
        else:
            size, room, lefts, tops = LOGO
            at, score = align(cards, size, lefts, tops)
            found = [p for p in at if p]
            stack = patches(cards, at, size, room)
            place, kind = max(set(found), key=found.count), GROUPS[name][0].split("/")[-2]
            pool = [c for n, cs in everything.items() if n != name and n not in PIKACHU and GROUPS[n][0].split("/")[-2] == kind for c in cs]
            m = shape(stack, patches(pool, [place] * len(pool), size, room))
            fine = cv2.resize(m * 255, None, fx=FINE, fy=FINE, interpolation=cv2.INTER_CUBIC)
            fine = (cv2.GaussianBlur(fine, (0, 0), FINE) > 127).astype(np.uint8)
            print(f"{name}: agreement {score:.2f}, at {at}, {int(m.sum())} px")
            middle = np.nan_to_num(np.nanmedian(np.where(np.isnan(stack).all(0), 0, stack), axis=0)).astype(np.uint8)
            exact = outline(name, middle, fine, FINE)
            fine = exact if exact is not None else trim(fine, cv2.resize(middle, fine.shape[::-1], interpolation=cv2.INTER_CUBIC))
            m = cv2.resize(fine, m.shape[::-1], interpolation=cv2.INTER_AREA)
        color = np.nan_to_num(np.nanmedian(np.where(np.isnan(stack).all(0), 0, stack), axis=0)).astype(np.uint8)
        # Compared with its outline, but not much of what is around it; 0 = not compared.
        compared = cv2.dilate(m, np.ones((3, 3), np.uint8)) if name == "Pikachu" else cv2.erode(np.pad(m, 1), np.ones((3, 3), np.uint8))[1:-1, 1:-1]
        x, y, w, h = cv2.boundingRect(m | compared)
        i = len(names)
        names.append(name)
        # Average edges, so what is behind the stamp fades and its own lines stay. No picture is saved.
        edges = np.maximum(np.mean([edge_map(np.nan_to_num(p).astype(np.uint8)) for p in stack], axis=0), 1) * compared
        saved |= {f"mask{i}": fine[FINE * y:FINE * (y + h), FINE * x:FINE * (x + w)], f"edges{i}": np.rint(edges[y:y + h, x:x + w]).astype(np.uint8)}

        rows.append(row_of(name, stack, fine, color))
    for name, p in (PLACED | LETTERED).items():
        print(name)
        stack, fine, compared = placed(p) if isinstance(p, Placed) else lettered(p)
        i = len(names)
        names.append(name)
        edges = np.maximum(np.mean([edge_map(c) for c in stack], axis=0), 1) * compared
        x, y, w, h = cv2.boundingRect(cv2.resize(fine, compared.shape[::-1], interpolation=cv2.INTER_AREA) | compared)
        saved |= {f"mask{i}": fine[FINE * y:FINE * (y + h), FINE * x:FINE * (x + w)], f"edges{i}": np.rint(edges[y:y + h, x:x + w]).astype(np.uint8)}
        color = np.median(stack, axis=0).astype(np.uint8)
        rows.append(row_of(name, stack, fine, color))
        if name != "Pokémon League":  # badges.py has a sharper one, from large images
            cut = np.dstack([cv2.resize(color, fine.shape[::-1], interpolation=cv2.INTER_CUBIC), fine * 255])
            cv2.imwrite(str(CUTOUTS / f"{name.replace(' ', '-').replace('!', '')}.png"), cut[FINE * y:FINE * (y + h), FINE * x:FINE * (x + w)])
    np.savez_compressed(ROOT / "src" / "card_straightener" / "stamps.npz", names=np.array(names), sure=np.array([getattr((PLACED | LETTERED).get(n), "sure", SURE) for n in names]), **saved)
    rows += [np.zeros_like(rows[0])] * (len(rows) % 2)
    half = len(rows) // 2
    cv2.imwrite(str(OUT / "stamps.jpg"), np.hstack([np.vstack(rows[:half]), np.vstack(rows[half:])]))


if __name__ == "__main__":
    assert (W, H) == (245, 337)
    main()
