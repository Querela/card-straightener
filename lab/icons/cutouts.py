"""Cut-outs of the icons as transparent PNG, from the large images, for private use only.

  uv run lab/icons/cutouts.py [kind]   # -> out/icons/cutouts/<kind>/<name>-<series>.png, out/icons/cutouts-<kind>.png (about 1 min)

What an icon looks like is the median of many cards, of as many energy types as possible: what does not belong to the
icon differs between them. Its outline is known: a disc (energy types) or a drawn shape, moved to where the
edges are (labels, rule boxes), the badge and all that only this trainer has (portraits), or the letters themselves
where a text stands on the frame without a label of its own.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from build import FULL, OUT, mark, truth

from card_straightener.debug import titled

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card, cards, loosened

FOLDER = OUT / "cutouts"
MALIE = ROOT / "out" / "collection" / "malie"
SIZE = (600, 825)  # px in which all places below are given
MOST, FEWEST = 24, 3  # cards per cut-out
FINE = 8  # steps per px for smooth outlines
MOVE = 6  # px that a card's print may be off
ALIKE = 0.5  # correlation with the others below which a card has another frame

# Outlines of the labels and boxes, px of SIZE.
SHAPES = {
    "swsh": [(28, 34.5), (99, 34.5), (102.5, 37), (103.5, 43), (101.3, 50), (97, 56), (91, 60), (86, 60.7), (24, 60.7), (20, 58), (17.8, 53),
             (18.3, 47), (20, 42), (23.5, 37)],
    "sv": [(30, 22.8), (115, 22.8), (113.5, 28.5), (107.5, 34.7), (98, 39.8), (93.8, 45.4), (91.6, 50.2), (19, 50.2), (16, 48.5), (13.5, 44),
           (13.7, 38.5), (17, 32.2), (22.5, 26.6)],
    "sm": [(22.5, 35.3), (94, 35.3), (101, 41), (101, 58.4), (94.4, 64), (21.9, 64), (15.3, 58.4), (15.3, 41)],
    # Stage 1 and 2: the frame of the picture below covers a part of the label.
    "sm evolved": [(22.5, 35.3), (94, 35.3), (101, 41), (101, 58.4), (94.4, 64), (84, 64), (79, 59), (36, 59), (30, 64), (21.9, 64), (15.3, 58.4), (15.3, 41)],
    "V": [(240, 747.5), (556, 747.5), (575, 751), (584, 757), (584.5, 762), (577, 770), (560, 783), (541, 793.7), (222, 793.7), (210, 791), (204.5, 784),
          (206, 774), (214, 762), (226, 752)],
    "ex": [(238, 736.5), (560, 736.5), (572, 741), (580, 750), (582.5, 762), (580, 775), (577, 790), (571, 796.5), (225, 796.5), (213, 790), (206, 778),
           (205, 768), (208, 756), (218, 745)],
    "GX": [(236, 745), (575.5, 745), (575.5, 791.5), (196, 791.5)],
    "EX": [(300, 697.5), (561.5, 697.5), (546, 718), (540, 722), (533, 732), (520, 764), (512, 770.5), (278, 770.5), (272.5, 756), (275, 748), (291, 730),
           (294, 722), (290, 716), (290, 705), (294, 699)],
}
LABELS = {"swsh": "swsh", "S": "swsh", "sv": "sv", "SV": "sv", "me": "sv", "sm": "sm", "SM": "sm"}  # series -> shape
RULES = {"V": "V", "VMAX": "V", "VSTAR": "V", "ex": "ex", "Mega ex": "ex", "GX": "GX", "EX": "EX"}
# Where a stage is printed directly on the frame: left, top, right, bottom.
LETTERS = {
    ("base", "Basic"): (50, 30, 172, 50), ("base", "Stage"): (48, 37, 117, 56),
    ("neo", "Stage"): (22, 24, 90, 44), ("ecard", "Stage"): (62, 10, 134, 30),
    ("dp", "Basic"): (41, 75, 98, 97), ("dp", "Stage"): (118, 72, 194, 95),
    ("pl", "Basic"): (41, 75, 98, 97), ("pl", "Stage"): (118, 72, 194, 95),
    ("hgss", "Basic"): (35, 66, 125, 87), ("hgss", "Stage"): (75, 66, 174, 88),
    ("bw", "Basic"): (22, 27, 105, 50), ("bw", "Stage"): (22, 30, 116, 62),
    ("xy", "Basic"): (22, 27, 105, 50), ("xy", "Stage"): (22, 30, 116, 62),
}
# The disc of the energy type: middle and radius.
DISCS = {
    "base": (529.9, 63.8, 19.4), "neo": (529.4, 60.7, 19.7), "ecard": (548.7, 52.9, 18.9), "ex": (550.3, 40.4, 21.3), "dp": (549.7, 42, 21.5),
    "pl": (549.7, 42, 21.5), "hgss": (551.2, 38, 21.9), "col": (551, 37.6, 21.9), "bw": (547, 51.3, 21.3), "xy": (547, 51.3, 21.3),
    "sm": (546.8, 50, 18), "SM": (546.8, 50, 18), "swsh": (546.8, 50.1, 19.9), "S": (548.1, 50.3, 20.2), "sv": (548.3, 49.6, 21.4),
    "SV": (548.4, 49.3, 21.5), "me": (548.2, 49.3, 21.4),
}
BADGE = ((543.5, 392.5), (48.5, 38), [(543, 392), (592, 392), (592, 426), (586, 430.5), (543, 430.5)])  # of a portrait: middle, radii, foot
PORTRAIT = (420, 290, 600, 440)
ART_END = 549  # px where the art of such a card ends on the right
PALE = 14.0  # difference (0..255) up to which two pixels are the same


@dataclass
class Group:
    """Cards with the same print, from one source."""

    size: tuple[int, int] = SIZE  # of its images
    files: dict[str, list[tuple[Path, Card | None]]] = field(default_factory=lambda: defaultdict(list))  # by energy type

    def mixed(self, most: int = MOST) -> list[tuple[Path, Card | None]]:
        """Cards of all types in turn."""
        out: list[tuple[Path, Card | None]] = []
        for i in range(most):
            out += [v[i] for v in self.files.values() if len(v) > i]
        return out[:most]


def common(group: Group, box: tuple[float, float, float, float], typical: bool = False) -> tuple[np.ndarray, np.ndarray] | None:
    """The median of the box (px of SIZE) over the cards, each moved to where it fits, and how much they differ:
    on average, or (`typical`) at least half of them, so that a few other cards do not count.

    Flow:
      1. Cut the box with some room from each card.
      2. Move each piece to where it fits the median best, twice; leave out those that do not fit.
    """
    # 1. The pieces.
    fx, fy = group.size[0] / SIZE[0], group.size[1] / SIZE[1]
    x0, y0, x1, y1 = round(box[0] * fx), round(box[1] * fy), round(box[2] * fx), round(box[3] * fy)
    m = round(MOVE * fx)
    pieces = []
    for path, card in group.mixed():
        img = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if img is None:  # being loaded just now
            continue
        img = loosened(card, img) if card else img
        img = cv2.resize(img, group.size, interpolation=cv2.INTER_AREA) if img.shape[1::-1] != group.size else img
        pieces.append(cv2.copyMakeBorder(img, m, m, m, m, cv2.BORDER_REPLICATE)[y0:y1 + 2 * m, x0:x1 + 2 * m])
    if len(pieces) < FEWEST:
        return None

    # 2. Where each fits.
    cut = [p[m:-m, m:-m] for p in pieces]
    for _ in range(2):
        middle = np.median(np.stack(cut), axis=0).astype(np.uint8)
        fits = [cv2.minMaxLoc(cv2.matchTemplate(p, middle, cv2.TM_CCOEFF_NORMED)) for p in pieces]
        good = [(p, at) for p, (_, score, _, at) in zip(pieces, fits) if score > ALIKE]
        if len(good) < FEWEST:
            return None
        cut = [p[dy:dy + y1 - y0, dx:dx + x1 - x0] for p, (dx, dy) in good]
    stack = np.stack(cut).astype(np.float32)
    middle = np.median(stack, axis=0)
    away = np.abs(stack - middle).mean(axis=3)
    return middle, np.median(away, axis=0) if typical else away.mean(axis=0)


def edges(img: np.ndarray) -> np.ndarray:
    """Strength of the edges, the strongest channel, limited so that a letter does not outweigh an outline."""
    img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), 0.7)
    g = np.hypot(cv2.Sobel(img, cv2.CV_32F, 1, 0), cv2.Sobel(img, cv2.CV_32F, 0, 1)).max(axis=2)
    return np.minimum(g, 200)


def along(strength: np.ndarray, points: np.ndarray) -> float:
    """Mean edge strength at the points (n x 2, x and y)."""
    p = points.astype(np.float32).reshape(-1, 1, 2)
    return float(cv2.remap(strength, p, None, cv2.INTER_LINEAR).mean())


def filled(points: np.ndarray, shape: tuple[int, int], less: float = 0) -> np.ndarray:
    """Smooth alpha (0..255) of an outline, `less` px smaller on all sides."""
    big = np.zeros((shape[0] * FINE, shape[1] * FINE), np.uint8)
    cv2.fillPoly(big, [np.rint((points + 0.5) * FINE).astype(np.int32)], 255)
    if less:
        n = round(2 * less * FINE) | 1
        big = cv2.erode(big, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)), borderValue=0)
    return cv2.resize(big, shape[1::-1], interpolation=cv2.INTER_AREA)


def trimmed(img: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    x, y, w, h = cv2.boundingRect((alpha > 0).astype(np.uint8))
    return np.dstack([img.astype(np.uint8), alpha])[y:y + h, x:x + w]


def shaped(group: Group, name: str) -> np.ndarray | None:
    """A label or box: its drawn outline, moved to the strongest edges."""
    outline = np.array(SHAPES[name], np.float32)
    room = 14 if name == "EX" else 6  # Black & White printed the box at two heights
    box = np.clip([*(outline.min(0) - room - 2), *(outline.max(0) + room + 2)], 0, [*SIZE, *SIZE])
    if (got := common(group, tuple(box))) is None:
        return None
    img, _ = got
    scale = np.array(group.size) / SIZE
    points = (outline - box[:2]) * scale
    closed = np.vstack([points, points[:1]])
    dense = np.vstack([np.linspace(a, b, max(int(np.hypot(*(b - a))), 2), endpoint=False) for a, b in zip(closed, closed[1:])])
    strength = edges(img)
    moves = [(dx, dy) for dx in np.arange(-3, 3.1, 0.5) for dy in np.arange(-room + 2, room - 1.9, 0.5)]
    best = max(moves, key=lambda d: along(strength, dense + d))
    return trimmed(img, filled(points + best, img.shape[:2], 0.8 * scale[0]))


def lettering(group: Group, box: tuple[int, int, int, int]) -> np.ndarray | None:
    """Dark letters without what is behind them: alpha from how dark they are, in one colour."""
    if (got := common(group, box)) is None:
        return None
    img = cv2.resize(got[0], None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC).clip(0, 255)
    light = img.mean(axis=2)
    size = max(9, int(img.shape[0] * 0.45)) | 1
    behind = cv2.GaussianBlur(cv2.morphologyEx(light, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))), (0, 0), 2)
    dark = behind - light
    ink = dark > 0.6 * np.percentile(dark, 98)
    alpha = (dark / max(np.median(dark[ink]), 1)).clip(0, 1)
    alpha = np.where(alpha < 0.35, 0, (alpha - 0.35) / 0.65)
    # Without what reaches in from the edges of the box, and without specks.
    n, labels, stats, _ = cv2.connectedComponentsWithStats((alpha > 0.3).astype(np.uint8))
    h, w = alpha.shape
    keep = np.zeros_like(alpha, np.uint8)
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if area > 12 and ch > 0.1 * h and cw < 0.4 * w and x > 0 and x + cw < w and y > 0 and y + ch < h:
            keep[labels == i] = 1
    if not keep.any():
        return None
    alpha = alpha * cv2.dilate(keep, np.ones((3, 3), np.uint8))
    return trimmed(np.full_like(img, np.median(img[ink], axis=0)), (alpha * 255).astype(np.uint8))


def discs(series: str, groups: dict[str, Group]) -> dict[str, np.ndarray]:
    """The energy types of one series: a disc of a known size, moved a little to where its edge is."""
    series = series.removeprefix("sharp ")
    if series not in DISCS:
        return {}
    x, y, r = DISCS[series]
    left, top = x - r - 10, y - r - 10
    box = (left, top, x + r + 10, y + r + 10)
    turn = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    ring = np.stack([np.cos(turn), np.sin(turn)], axis=1) * r
    out = {}
    for name, group in groups.items():
        if (got := common(group, box)) is None:
            continue
        img, _ = got
        scale = np.array(group.size) / SIZE
        strength = np.minimum(edges(img), 80)
        moves = [((ring + (x - left, y - top)) * scale + (dx, dy), np.hypot(dx, dy)) for dx in np.arange(-3, 3.1, 0.5) for dy in np.arange(-3, 3.1, 0.5)]
        points = max(moves, key=lambda m: along(strength, m[0]) - 1.5 * m[1])[0]  # rather not moved, if the edge is faint
        out[name] = trimmed(img, filled(points, img.shape[:2], 0.5 * scale[0]))
    return out


def portraits(_: str, groups: dict[str, Group]) -> dict[str, np.ndarray]:
    """The badge, and around it what stays the same on one trainer's cards but is not on the others'."""
    got = {n: g for n, group in groups.items() if (g := common(group, PORTRAIT))}
    out = {}
    for n, (img, differs) in got.items():
        scale = np.array(groups[n].size) / SIZE
        others = [o for m, (o, _) in got.items() if m != n and o.shape == img.shape]
        plain = np.median(np.stack(others), axis=0) if len(others) > 1 else np.zeros_like(img)
        own = differs < PALE
        # In front of the art that is all. Below it, a point must also differ from the other trainers' cards and from the
        # colour of the frame (which few cards of one energy type share), as below the badge. To the right of the art the frame
        # has one colour from top to bottom, so it must differ from what is above the portrait.
        x, y = int((455 - PORTRAIT[0]) * scale[0]), int((434 - PORTRAIT[1]) * scale[1])
        below = np.median(img[y - 2:y + 3, x - 15:x + 16].reshape(-1, 3), axis=0)
        bottom, right = int((388 - PORTRAIT[1]) * scale[1]), int((ART_END - PORTRAIT[0]) * scale[0])
        own[bottom:] &= ((np.abs(img - plain).max(axis=2) > PALE) & (np.abs(img - below).max(axis=2) > 2.5 * PALE))[bottom:]
        above = np.median(img[:int(18 * scale[1])], axis=0)
        own[:, right:] = (np.abs(img - above).max(axis=2) > 2 * PALE)[:, right:]
        own[int((422 - PORTRAIT[1]) * scale[1]):] = False
        (cx, cy), (rx, ry), foot = BADGE
        turn = np.linspace(0, 2 * np.pi, 120, endpoint=False)
        ellipse = np.stack([cx + rx * np.cos(turn), cy + ry * np.sin(turn)], axis=1)
        badge = np.maximum(*(filled((np.array(p) - PORTRAIT[:2]) * scale, img.shape[:2]) for p in (ellipse, foot)))
        # What is connected with the badge, without holes.
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask = cv2.morphologyEx((own | (badge > 127)).astype(np.uint8), cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        _, labels = cv2.connectedComponents(mask)
        at = ((np.array(BADGE[0]) - PORTRAIT[:2]) * scale).astype(int)
        # Without thin lines that stick out, such as the edge of the art.
        whole = (labels == labels[at[1], at[0]]).astype(np.uint8)
        thick = cv2.dilate(cv2.morphologyEx(whole, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)), np.ones((9, 9), np.uint8))
        contour, _ = cv2.findContours(whole & thick, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        alpha = cv2.drawContours(np.zeros(img.shape[:2], np.uint8), contour, -1, 255, cv2.FILLED)
        out[n] = trimmed(img, np.maximum(cv2.GaussianBlur(alpha, (3, 3), 0), badge))
    return out


def collect() -> dict[str, dict[str, dict[str, Group]]]:
    """kind -> series -> name -> its cards. The sharper images of malie.io come first where there are enough."""
    out: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(Group)))
    for c in cards():
        if not c.high or not c.high.exists() or (c.meta.get("rarity") or "") in FULL or c.lang not in ("en", "ja"):
            continue
        if c.meta["category"] != "Pokemon":
            continue
        plain, series = not mark(c), "base" if c.series == "gym" else c.series
        stage = {"Basic": "Basic", "Stage1": "Stage 1", "Stage2": "Stage 2", "VMAX": "VMAX", "VSTAR": "VSTAR"}.get(c.meta.get("stage") or "")
        names = {"type": truth("type", c) if plain else None, "stage": stage if plain or stage in ("VMAX", "VSTAR") else None,
                 "rule": truth("rule", c), "trainer": truth("trainer", c) if plain else None}
        for kind, name in names.items():
            if name:
                out[kind]["sv" if kind == "trainer" else series][name].files[c.type].append((c.high, c))
    malie(out)
    # A portrait from the smaller images only where there is no sharper one.
    sharp = out["trainer"]["sharp sv"]
    out["trainer"]["sv"] = {n: g for n, g in out["trainer"]["sv"].items() if n not in sharp}
    return out


def malie(out: dict) -> None:
    """Adds the images of malie.io, whose lists say what is on a card."""
    for file in sorted((MALIE / "lists").glob("*.json")):
        for m in json.loads(file.read_text()):
            path = MALIE / m.get("images", {}).get("tcgl", {}).get("png", {}).get("front", "-").split("/tcgl/")[-1]
            rarity, tags = m.get("rarity", {}).get("designation"), set(m.get("tags") or ())
            if m["card_type"] != "POKEMON" or rarity not in ("COMMON", "UNCOMMON", "RARE", "DOUBLE_RARE", "PROMO") or len(m.get("types") or ()) != 1 or not path.exists():
                continue
            energy, series = m["types"][0].capitalize(), "sharp " + ("me" if file.name.startswith("me") else "sv")
            names = {"rule": "Mega ex" if "MEGA_EVOLUTION" in tags else "ex"} if "EX_LOWER" in tags else {"type": energy, "stage": {"BASIC": "Basic", "STAGE1": "Stage 1", "STAGE2": "Stage 2"}.get(m.get("stage", ""))}
            if "TRAINERS_POKEMON" in tags and "EX_LOWER" not in tags:
                names["trainer"] = m["name"].replace("’", "'").split("'s ")[0]
            for kind, name in names.items():
                if name:
                    group = out[kind]["sharp sv" if kind == "trainer" else series][name]
                    group.size = (733, 1024)
                    group.files[energy].append((path, None))


def save(kind: str, made: dict[str, np.ndarray], size: tuple[int, int, int]) -> None:
    """One file per cut-out, and an overview on green (`size`: width and height of a tile, columns)."""
    shutil.rmtree(FOLDER / kind, ignore_errors=True)
    (FOLDER / kind).mkdir(parents=True)
    tiles = []
    tw, th, columns = size
    for name, image in sorted(made.items()):
        cv2.imwrite(str(FOLDER / kind / (re.sub(r"[^\w.]+", "-", name) + ".png")), image)
        f = min((tw - 10) / image.shape[1], (th - 10) / image.shape[0])
        big = cv2.resize(image, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
        tile = np.full((th, tw, 3), (90, 160, 90), np.uint8)
        h, w = big.shape[:2]
        a = big[..., 3:] / 255
        tile[5:5 + h, 5:5 + w] = big[..., :3] * a + tile[5:5 + h, 5:5 + w] * (1 - a)
        tiles.append(titled(tile, name))
    print(f"{kind}: {len(made)} cut out", flush=True)
    if tiles:
        tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % columns)
        cv2.imwrite(str(OUT / f"cutouts-{kind}.png"), np.vstack([np.hstack(tiles[i:i + columns]) for i in range(0, len(tiles), columns)]))


def main() -> None:
    cv2.setNumThreads(1)
    kinds = sys.argv[1:] or ["type", "stage", "rule", "trainer"]
    found = collect()
    for kind in kinds:
        jobs = list(found[kind].items())
        if kind in ("type", "trainer"):
            with ThreadPoolExecutor(2) as pool:
                made = {(n, s): img for (s, _), got in zip(jobs, pool.map(discs if kind == "type" else portraits, *zip(*jobs))) for n, img in got.items()}
        else:
            singles = [(s, n, g) for s, names in jobs for n, g in names.items()]

            def one(job: tuple[str, str, Group], kind: str = kind) -> np.ndarray | None:
                series, name, group = job
                if kind == "rule":
                    return shaped(group, RULES[name]) if name in RULES else None
                base = series.removeprefix("sharp ")
                if shape := LABELS.get(base):
                    return shaped(group, "sm evolved" if shape == "sm" and name != "Basic" else shape)
                box = LETTERS.get((base, name.split()[0]))
                return lettering(group, box) if box else None

            with ThreadPoolExecutor(2) as pool:
                made = {(n, s): img for (s, n, _), img in zip(singles, pool.map(one, singles)) if img is not None}

        size = {"type": (150, 150, 12), "stage": (300, 110, 6), "rule": (600, 120, 3), "trainer": (300, 260, 6)}[kind]
        save(kind, {f"{name} {series}": image for (name, series), image in made.items()}, size)


if __name__ == "__main__":
    main()
