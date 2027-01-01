"""Cut-outs of badges, banners, set codes and the like as transparent PNG, from the large images, for private use only.

  uv run lab/icons/badges.py [kind]   # -> out/icons/cutouts/<kind>/<name>.png, out/icons/cutouts-<kind>.png (about 1 min)

Unlike the icons of cutouts.py most of these need no drawn outline: they are printed on cards with other art or another
colour behind them. What is the same on all of these cards belongs to the mark, and everything else does not. Only where
the border of the card, which is the same as well, touches a mark, or the scans of an era differ too much in colour, its outline is given (OUTLINES).
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from bars import design, printed
from build import FULL, mark
from cutouts import FEWEST, MALIE, MOST, SIZE, Group, common, filled, save, trimmed

from card_straightener import icons
from card_straightener.bars import DESIGNS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import Card, cards, loosened
from more import ACE_SPEC

SMALL = (245, 337)  # px of the small images
SAME = 12.0  # typical difference (0..255) between the cards up to which a pixel is the same on all of them
LIKE = 0.6  # correlation from which a place looks like the sample of a floating mark
ROOM = 8  # px of SIZE around a floating mark
STRIKES = ("Single Strike", "Rapid Strike", "Fusion Strike")
STRIKE_SETS = ("swsh5", "swsh6", "swsh8", "swsh9", "swsh10")
KINDS = {"badge": (420, 150, 4), "ability": (330, 90, 5), "set": (200, 110, 8), "regulation": (110, 110, 12), "row": (900, 70, 1), "bar": (600, 116, 3), "rarity": (110, 110, 4)}  # kind: tile width, height, columns

Box = tuple[int, int, int, int]


def pill(x0: float, y0: float, x1: float, y1: float, r: float | None = None) -> list[tuple[float, float]]:
    """A box with round corners; without `r` its ends are half circles."""
    r = (y1 - y0) / 2 if r is None else r
    corners = ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270))
    return [(x + r * np.cos(np.radians(a + t)), y + r * np.sin(np.radians(a + t))) for x, y, a in corners for t in range(0, 91, 10)]


def moved(points: list[tuple[float, float]], dx: float, dy: float) -> list[tuple[float, float]]:
    return [(x + dx, y + dy) for x, y in points]


# e-Card: the round end on the left stands out above and below.
ECARD = [*moved(pill(-15.3, -15.3, 15.3, 15.3)[10:30], 16, 14.8), (35, 0.9), *moved(pill(-13.6, -13.6, 13.6, 13.6)[30:], 129.5, 14.5),
         *moved(pill(-13.6, -13.6, 13.6, 13.6)[:10], 129.5, 14.5), (25, 28)]
# Measured on the median pictures, px of SIZE; of the floating marks from the upper left corner of the sample.
OUTLINES = {
    "Poké-POWER ecard": [ECARD], "Poké-BODY ecard": [moved(ECARD, 0.8, 0.6)],
    "Poké-POWER ex": [pill(3, 0, 137.5, 28.5)], "Poké-BODY ex": [pill(2.6, 1.3, 136.7, 30.3)],
    "Poké-POWER dp": [pill(3.5, 1.2, 138.4, 29.8)], "Poké-BODY dp": [pill(4, 1.2, 140, 30.4)],
    "Poké-POWER hgss": [pill(2, -1, 141.3, 31)], "Poké-BODY hgss": [pill(1.5, -1.4, 141.3, 31.7)],
    "Ability bw": [[(7.5, -1.5), (0.3, 3.5), (0, 15.6), (1.8, 23.7), (5.9, 28.3), (12.4, 30), (108, 30), (115.6, 27), (122, 20.5), (128, 10), (130.8, 2.6),
                    (130.2, -0.7), (129, -1.5)]],
    "Ability sm": [[(6.7, -1.5), (127, -1.5), (132, 3.4), (132, 21.3), (126.7, 26.5), (6.3, 26.5), (0.8, 21), (0.8, 3.7)]],
    "Ability swsh": [[(27, 0.8), (137.6, 0.8), (146.5, 3.7), (152.2, 7.8), (153.3, 11), (150.6, 15), (135, 25), (122, 29.5), (114, 29.8), (6.7, 29.8),
                      (-0.7, 26.5), (-4.4, 21.6), (-4.4, 18.4), (-0.7, 13.5), (10, 5.4), (19.7, 1.6)]],
    "Ability sv": [[(18.9, 4), (136.7, 4), (143, 7), (146, 12.7), (144, 20), (139, 26.5), (132.7, 31), (129.4, 31.7), (11.5, 31.7), (5, 28), (2.3, 21.6),
                    (2.3, 16.7), (6.7, 10.2), (13.2, 5.7)]],
    "Prism Star": [[(16, 1.1), (30.2, 20.8), (16, 40.6), (1.5, 20.8)]],
    "Pokémon League": [pill(463.5, 636, 557.6, 743, 8)],
    "regulation": [pill(36.6, 773.5, 51.3, 796.1, 2.5)],
    "TAG TEAM": [[(23, 78.3), (252, 78.3), (211, 115), (23, 115), (13.5, 104), (13.5, 88)]],
    "row sm": [[(22.5, 709.3), (351, 709.3), (358.5, 716), (358.5, 731), (351, 737.7), (22.5, 737.7), (13.5, 730), (13.5, 717)],
               [(382.5, 709.3), (574.5, 709.3), (582.5, 716), (582.5, 731), (574.5, 737.7), (382.5, 737.7), (375, 731), (375, 716)]],
    "row swsh": [[(42, 707.6), (349.5, 707.6), (342, 711), (336.5, 717), (335, 723.5), (337, 729), (343.5, 734.3), (22, 734.3), (16.5, 730), (14.3, 724),
                  (17, 718), (25, 712)],
                 [(372, 707.6), (582.5, 707.6), (574, 711.5), (569, 717), (567.5, 723.5), (569.5, 729), (575, 734.3), (352, 734.3), (347, 730), (345, 724),
                  (348, 718), (356, 712)]],
} | {name: [d.outline] for name, d in DESIGNS.items()}  # the bars of Trainer and Energy cards, as `info` finds them
# In a row: where the symbols and numbers of weakness and retreat are, from left to right; cards without a resistance are used.
CONTENT = {"row sm": [(98, 160), (443, 565)], "row swsh": [(92, 150), (425, 545)], "row sv": [(92, 150), (425, 560)]}
NAME = (367, 96.5, 520, 109.3)  # px of SIZE, where the Mega banner has the name of the Pokémon
DARK, RIM = 95, 2  # brightness up to which a pixel is black print; px of the image, white rim around it
AWAY = 45.0  # difference in colour (Lab) from what is behind, from which a pixel is part of a lettering
ON_ART = ("SVP EN", "MEP EN")  # with a white rim in front of artwork
INSIDE = (711, 735)  # px of SIZE, top and bottom of these


@dataclass(frozen=True)
class Mark:
    """A mark at one place."""

    kind: str
    name: str
    box: Box  # px of SIZE, with room around the mark
    group: Group = field(default_factory=Group)
    outline: str = ""  # in OUTLINES or CONTENT


@dataclass(frozen=True)
class Floating:
    """A mark whose place differs from card to card: one sample, and where to look on the others."""

    kind: str
    name: str
    sample: str  # end of the uid of the card
    box: Box  # of the mark on the sample
    region: Box
    fits: Callable[[Card], bool]


def ability(series: tuple[str, ...], kind: str) -> Callable[[Card], bool]:
    return lambda c: c.series in series and any(a.get("type") == kind for a in c.meta.get("abilities") or [])


TEXT = (25, 380, 260, 700)  # where the text of a card is, left part
FLOATING = [
    Floating("ability", "Poké-POWER ecard", "ecard2/11", (76, 440, 216, 468), TEXT, ability(("ecard",), "Poke-POWER")),
    Floating("ability", "Poké-BODY ecard", "ecard2/150", (78, 442, 217, 471), TEXT, ability(("ecard",), "Poke-BODY")),
    Floating("ability", "Poké-POWER ex", "ex14/100", (66, 458, 202, 487), TEXT, ability(("ex",), "Poke-POWER")),
    Floating("ability", "Poké-BODY ex", "ex14/1", (100, 422, 234, 452), TEXT, ability(("ex",), "Poke-BODY")),
    Floating("ability", "Poké-POWER dp", "DP09", (43, 458, 178, 488), TEXT, ability(("dp", "pl"), "Poke-POWER")),
    Floating("ability", "Poké-BODY dp", "DP19", (46, 457, 182, 487), TEXT, ability(("dp", "pl"), "Poke-BODY")),
    Floating("ability", "Poké-POWER hgss", "col1/11", (30, 480, 170, 511), TEXT, ability(("hgss", "col"), "Poke-POWER")),
    Floating("ability", "Poké-BODY hgss", "col1/36", (30, 480, 169, 511), TEXT, ability(("hgss", "col"), "Poke-BODY")),
    Floating("ability", "Ability bw", "BW20", (48, 460, 176, 493), TEXT, ability(("bw", "xy"), "Ability")),
    Floating("ability", "Ability sm", "sm3/105", (42, 445, 174, 474), TEXT, ability(("sm",), "Ability")),
    Floating("ability", "Ability swsh", "TG03", (34, 442, 180, 474), TEXT, ability(("swsh",), "Ability")),
    Floating("ability", "Ability sv", "me03/050", (43, 442, 186, 474), TEXT, ability(("sv", "me"), "Ability")),
    Floating("badge", "Prism Star", "sm7/97", (220, 28, 250, 67), (60, 20, 450, 110), lambda c: "◇" in c.name),
]


def sharp_marks() -> list[Mark]:
    """The marks on the images of malie.io, whose lists say what is on a card."""
    out: dict[tuple[str, str], Mark] = {}

    def add(kind: str, name: str, box: Box, key: str, path: Path, outline: str = "") -> None:
        out.setdefault((kind, name), Mark(kind, name, box, Group((733, 1024)), outline)).group.files[key].append((path, None))

    for file in sorted((MALIE / "lists").glob("*.json")):
        for m in json.loads(file.read_text()):
            path = MALIE / m.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "-").split("/tcgl/")[-1]
            if not path.exists():
                continue
            tags, icon, energy = set(m.get("tags") or ()), m.get("rarity", {}).get("icon"), (m.get("types") or [""])[0]
            for tag, name, box in (("ANCIENT", "Ancient", (395, 70, 600, 140)), ("FUTURE", "Future", (395, 72, 583, 138)),
                                   ("TERA", "Tera", (80, 74, 600, 135)), ("MEGA_EVOLUTION", "Mega", (325, 77, 575, 116))):
                if tag in tags and m["card_type"] == "POKEMON" and icon in ("SOLID_CIRCLE", "SOLID_DIAMOND", "SOLID_STAR", "TWO_BLACK_STARS", "BLACK_STAR_PROMO"):
                    add("badge", name, box, energy, path)
            if m["card_type"] == "POKEMON" and m.get("set_icon"):
                add("set", m["set_icon"].replace("_", " "), (53, 768, 98, 801), energy, path)
                if letter := m.get("regulation_mark"):
                    add("regulation", letter, (31, 768, 57, 801), m["set_icon"], path, "regulation")
                if icon == "BLACK_STAR_PROMO":
                    add("set", "promo star", (124, 766, 162, 803), energy, path)
            if m["card_type"] == "TRAINER" and icon in ("SOLID_CIRCLE", "SOLID_DIAMOND", "SOLID_STAR") and not tags & {"ANCIENT", "FUTURE", "ACE_SPEC"}:
                kind = m.get("subtype", "ITEM").capitalize()
                name = f"Trainer {'Pokémon Tool' if kind == 'Tool' else kind} sv"
                out.setdefault(("bar", name), Mark("bar", name, around("Trainer sv"), Group((733, 1024)), "Trainer sv")).group.files[file.name].append((path, None))
    return list(out.values())


def around(name: str) -> Box:
    """The place of a bar with room around it."""
    x0, y0, x1, y1 = (*np.min(DESIGNS[name].outline, axis=0), *np.max(DESIGNS[name].outline, axis=0))
    return max(0, int(x0) - ROOM), max(0, int(y0) - ROOM), min(SIZE[0], int(x1) + ROOM), int(y1) + ROOM


def bar_marks(found: list[Card]) -> list[Mark]:
    """The bars of Trainer and Energy cards, one per design and printed kind; from the small images where there are too few large ones."""
    by: dict[tuple[str, str], list[Card]] = defaultdict(list)
    for c in found:
        if (name := design(c)) and (c.meta.get("rarity") or "") not in FULL:
            by[name, printed(c, name)].append(c)
    out = []
    for (name, kind), all_ in by.items():
        large = [c for c in all_ if c.high and c.high.exists()]
        few = len(large) < 2 * FEWEST
        category, style = name.split()
        group = Group(SMALL) if few else Group()
        for c in all_ if few else large:
            group.files[c.set["id"]].append((c.low if few else c.high, c))
        out.append(Mark("bar", " ".join(filter(None, (category, kind, style))), around(name), group, name))
    return out


def old_marks(large: list[Card]) -> list[Mark]:
    """TAG TEAM, the strikes, which are looked for in the pictures as the metadata does not name them, and rows."""
    tag = Mark("badge", "TAG TEAM", (0, 65, 270, 125), outline="TAG TEAM")
    more = {f"row {s}": Mark("row", s, (0, 695, 600, 750), outline=f"row {s}") for s in ("sm", "swsh", "sv")}
    strikes = {n: Mark("badge", n, (385, 66, 576 if n == "Single Strike" else 583, 135)) for n in STRIKES}
    for c in large:
        if c.series == "sm" and "&" in c.name and c.meta["category"] == "Pokemon":
            tag.group.files[c.type].append((c.high, c))
        if c.set["id"] in STRIKE_SETS and c.meta["category"] == "Pokemon":
            badge = icons.find(loosened(c, cv2.imread(str(c.high))), "swsh").get("badge")
            if badge:
                strikes[badge.name].group.files[c.type].append((c.high, c))
        if (c.meta.get("rarity") or "") in FULL or "◇" in c.name:
            continue
        if c.meta["category"] == "Pokemon" and f"row {c.series}" in more and not mark(c) and not c.meta.get("resistances"):
            more[f"row {c.series}"].group.files[c.type].append((c.high, c))
    league = Mark("badge", "Pokémon League", (455, 630, 566, 750), outline="Pokémon League")  # some energy cards of Black & White are shown with the stamp
    for c in large:
        if c.set["id"] == "bw1" and c.meta["category"] == "Energy" and c.number in ("107", "108", "109", "110", "111"):
            league.group.files[c.number].append((c.high, c))
    ace = {"sv": Mark("badge", "ACE SPEC sv", (8, 340, 64, 735)), "bw": Mark("badge", "ACE SPEC bw", (6, 360, 58, 738))}
    for c in large:
        if c.meta.get("rarity") == "ACE SPEC Rare" or (c.series == "bw" and c.name in ACE_SPEC):
            ace["bw" if c.series == "bw" else "sv"].group.files[c.name].append((c.high, c))
    amazing = Mark("rarity", "Amazing Rare", (150, 768, 188, 806))  # behind the number, which is as long on all cards of this set
    for c in large:
        if c.meta.get("rarity") == "Amazing Rare" and c.set["id"] == "swsh4":
            amazing.group.files[c.type].append((c.high, c))
    return [tag, league, amazing, *strikes.values(), *more.values(), *ace.values()]


def gathered(mark: Floating, large: list[Card]) -> tuple[np.ndarray, np.ndarray] | None:
    """Like `common`: the median of the mark and how much the cards differ, each cut where it is most like the sample."""
    def read(c: Card) -> np.ndarray:
        return cv2.resize(loosened(c, cv2.imread(str(c.high))), SIZE, interpolation=cv2.INTER_AREA)

    x0, y0, x1, y1 = mark.box
    sample = read(next(c for c in large if c.uid.endswith("/" + mark.sample)))[y0:y1, x0:x1]
    left, top, right, bottom = mark.region
    pieces = []
    for c in [c for c in large if mark.fits(c)][:3 * MOST]:
        img = read(c)
        _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(img[top:bottom, left:right], sample, cv2.TM_CCOEFF_NORMED))
        if score > LIKE:
            x, y = x + left, y + top
            pieces.append(cv2.copyMakeBorder(img, ROOM, ROOM, ROOM, ROOM, cv2.BORDER_REPLICATE)[y:y + y1 - y0 + 2 * ROOM, x:x + x1 - x0 + 2 * ROOM])
    if len(pieces) < FEWEST:
        return None
    stack = np.stack(pieces).astype(np.float32)
    middle = np.median(stack, axis=0)
    return middle, np.median(np.abs(stack - middle).mean(axis=3), axis=0)


def rimmed(img: np.ndarray) -> np.ndarray:
    """A black mark with white letters and a white rim: its black parts, what they enclose, and the rim."""
    dark = cv2.morphologyEx((img.mean(axis=2) < DARK).astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    contours, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    alpha = cv2.drawContours(np.zeros_like(dark), [max(contours, key=cv2.contourArea)], -1, 255, cv2.FILLED)
    alpha = cv2.dilate(alpha, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * RIM + 1, 2 * RIM + 1)))
    return trimmed(img, cv2.GaussianBlur(alpha, (3, 3), 0))


def lettered(img: np.ndarray, rim: bool = False) -> np.ndarray | None:
    """Letters printed on the frame itself, with what their outlines enclose; the most common colour is what is
    behind them (`rim`: of the pixels at the edges, for a mark that fills most of the image)."""
    lab = cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    around = np.concatenate([lab[:2].reshape(-1, 3), lab[-2:].reshape(-1, 3), lab[:, :2].reshape(-1, 3), lab[:, -2:].reshape(-1, 3)]) if rim else lab.reshape(-1, 3)
    away = (np.linalg.norm(lab - np.median(around, axis=0), axis=2) > AWAY).astype(np.uint8)
    contours, _ = cv2.findContours(cv2.morphologyEx(away, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)

    def inside(c: np.ndarray) -> bool:
        x, y, w, h = cv2.boundingRect(c)
        return x > 0 and y > 0 and x + w < away.shape[1] and y + h < away.shape[0]

    alpha = cv2.drawContours(np.zeros_like(away), [c for c in contours if cv2.contourArea(c) > 100 and inside(c)], -1, 255, cv2.FILLED)
    return trimmed(img, cv2.GaussianBlur(alpha, (3, 3), 0)) if alpha.any() else None


def cut(img: np.ndarray, differs: np.ndarray, hull: bool = False) -> np.ndarray | None:
    """The largest piece that is the same on all cards, without thin lines that stick out and without holes. `hull`: with
    what is between its ends, such as a line of text that differs."""
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    same = (cv2.GaussianBlur(differs, (0, 0), 1) < SAME).astype(np.uint8)
    same = cv2.morphologyEx(cv2.morphologyEx(same, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)), cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(same, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    alpha = cv2.drawContours(np.zeros_like(same), [cv2.convexHull(contour) if hull else contour], -1, 255, cv2.FILLED)
    return trimmed(img, cv2.GaussianBlur(alpha, (3, 3), 0))


def outlined(m: Mark | Floating, img: np.ndarray, differs: np.ndarray) -> np.ndarray:
    """The mark within its given outlines; the symbols in a row are covered with what is beside them."""
    floating = isinstance(m, Floating)
    outline, scale = (m.name, np.ones(2)) if floating else (m.outline, np.array(m.group.size) / SIZE)
    left, top = (-ROOM, -ROOM) if floating else (m.box[0] * scale[0], m.box[1] * scale[1])
    alpha = np.zeros(img.shape[:2], np.uint8)
    for points in OUTLINES.get(outline, []):
        alpha = np.maximum(alpha, filled(np.array(points) * scale - (left, top), img.shape[:2], 0.5 * scale[0]))
    img = img.copy()
    if outline not in OUTLINES:  # lines and letters on the frame itself: only what is the same on all cards
        alpha = ((SAME - cv2.GaussianBlur(differs, (0, 0), 0.7)) / SAME * 2).clip(0, 1) * 255
        alpha = alpha.astype(np.uint8)
        alpha[:, [*range(round(30 * scale[0])), *range(round(571 * scale[0]), alpha.shape[1])]] = 0
        # Between the lines the letters, by how dark they are.
        light = img.mean(axis=2).astype(np.float32)
        dark = cv2.morphologyEx(light, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)) - light
        rows = np.s_[round(INSIDE[0] * scale[1] - top):round(INSIDE[1] * scale[1] - top)]
        letters = ((dark - 25) / 60).clip(0, 1) * 255 * (light < 110)
        alpha[rows] = np.maximum(alpha[rows], letters[rows].astype(np.uint8))
    for x0, x1 in CONTENT.get(outline, []):
        x0, x1 = round(x0 * scale[0] - left), round(x1 * scale[0] - left)
        if outline in OUTLINES:
            before, after = img[:, x0 - 4:x0].mean(axis=1), img[:, x1:x1 + 4].mean(axis=1)
            share = np.linspace(0, 1, x1 - x0)[None, :, None]
            img[:, x0:x1] = before[:, None] * (1 - share) + after[:, None] * share
        else:
            alpha[rows, x0:x1] = 0
    return trimmed(img, alpha)


def main() -> None:
    cv2.setNumThreads(1)
    kinds = sys.argv[1:] or list(KINDS)
    english = [c for c in cards() if c.lang == "en"]
    large = [c for c in english if c.high and c.high.exists()]
    marks: list[Mark | Floating] = [m for m in (*sharp_marks(), *(old_marks(large) if {"badge", "row", "rarity"} & set(kinds) else ()), *FLOATING) if m.kind in kinds]
    if "bar" in kinds:
        there = {m.name for m in marks if m.kind == "bar"}  # from the sharper images
        marks += [m for m in bar_marks(english) if m.name not in there]

    def one(m: Mark | Floating) -> np.ndarray | None:
        got = gathered(m, large) if isinstance(m, Floating) else common(m.group, m.box, typical=m.kind != "badge" or m.name in STRIKES or m.name.startswith("ACE SPEC"))
        if not got:
            return None
        if m.name.startswith("ACE SPEC"):
            flat = cv2.rotate(got[0], cv2.ROTATE_90_CLOCKWISE)  # printed from the bottom to the top
            return lettered(flat)
        if m.name == "promo star":
            return rimmed(got[0])
        if m.name in ON_ART:
            return lettered(got[0], rim=True)
        if m.name == "Mega":  # the name is covered with the colours below it
            x0, y0, x1, y1 = (np.array(NAME) - (*m.box[:2], *m.box[:2])) * (733 / SIZE[0])
            rows, columns = slice(round(y0), round(y1)), slice(round(x0), round(x1))
            got[0][rows, columns] = got[0][rows.stop, columns]
        return outlined(m, *got) if isinstance(m, Floating) or m.outline else cut(*got, hull=m.name == "Mega")

    with ThreadPoolExecutor(2) as pool:
        made = list(zip(marks, pool.map(one, marks)))
    for kind in kinds:
        save(kind, {m.name: img for m, img in made if m.kind == kind and img is not None}, KINDS[kind])
        print("  nothing for", [m.name for m, img in made if m.kind == kind and img is None])


if __name__ == "__main__":
    main()
