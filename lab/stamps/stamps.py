"""Stamp shapes from the local card collection: cards of a group share the stamp but not the art, so
what stays the same after their stamps are aligned is the stamp. The outline of a set logo comes from
TCGdex's logo file where it is the same shape (logos.py).

  uv run lab/stamps/stamps.py   ->  src/card_straightener/stamps.npz, out/stamps/stamps.jpg (about 35 s)
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import put_text
from card_straightener.stamps import edge_map

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, ROOT, H, W, load
from logos import outline

OUT = ROOT / "out" / "stamps"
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
FINE = 3  # the masks are this much finer than the 245 px picture
SHARP = ("2M6P_Classic_EN_21-2x.png", (193, 177))  # scan for the shape of the Pikachu, and its face there
FACES = {"25th celebration": (194, 215), "30th celebration": (193, 139)}
FOUND = 0.6  # agreement from which a card counts as having the same stamp
SAME = 26  # largest spread (0..255) of a colour that counts as the same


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


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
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

        big = [cv2.resize(p, fine.shape[::-1], interpolation=cv2.INTER_CUBIC) for p in (*np.nan_to_num(stack[:4]).astype(np.uint8), color)]
        row = np.hstack([*big[:-1], cv2.merge([fine * 255] * 3), big[-1] * fine[..., None]])
        canvas = np.zeros((FINE * (FACE[1] + 2 * FACE_ROOM[1]) + 4, 6 * FINE * (LOGO[0][0] + 2 * LOGO[1][0]) + 8, 3), np.uint8)
        canvas[:row.shape[0], :row.shape[1]] = row
        put_text(canvas, name, (4, 16), scale=0.5)
        rows.append(canvas)
    np.savez_compressed(ROOT / "src" / "card_straightener" / "stamps.npz", names=np.array(names), **saved)
    rows += [np.zeros_like(rows[0])] * (len(rows) % 2)
    half = len(rows) // 2
    cv2.imwrite(str(OUT / "stamps.jpg"), np.hstack([np.vstack(rows[:half]), np.vstack(rows[half:])]))


if __name__ == "__main__":
    assert (W, H) == (245, 337)
    main()
