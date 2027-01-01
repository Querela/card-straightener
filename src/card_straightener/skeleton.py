"""A flat card as a skeleton: where border, art, texts, icons and stamps are, as flat areas with one colour per kind.

    s = skeleton(inspect(card), card.shape[1] / card.shape[0])
    picture(s)            # BGR
    svg(s, names=False)

It shows what `info.inspect` recognises. On an unknown card that may be nothing but the card itself; `note` says so.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from html import escape

import cv2
import numpy as np

from .boxes import Box, boxes
from .debug import FONT, put_text
from .info import CardInfo

# RGB by kind, in the order in which they lie on each other. The page has the same list (`LAYOUT_KINDS` in src/web/lineart/analysis/studies.js).
KINDS = {"card": "#e4dfd3", "border": "#8d929b", "art": "#2a8049", "text": "#3b74d4", "small print": "#b3cbf2", "structure": "#4fb3bf", "icon": "#eda22e", "stamp": "#e0609a"}
SMALL = {"species", "lore", "illustrator", "copyright", "number", "set", "regulation", "evolves"}  # small print among the texts
STRUCTURE = {"bar", "kind", "rule", "text:rule"}  # parts of the frame
PICTURED = {"previous stage"}  # a place of `fields` that holds a picture, not text
WRITTEN = {"hp": "HP"}  # names that are written in another way than the key
HEIGHT = 1400  # px of the picture
WHOLE: Box = [0, 0, 1, 1]
HIDEABLE = tuple(k for k in KINDS if k != "card")

# Names, as shares of the card's height.
LARGEST, SMALLEST = 0.024, 0.0075  # height of the letters; an area too small for the latter stays without a name
FILL = 0.55  # share of the area's height that the letters may take
MARGIN = 0.84  # and of its width


@dataclass(frozen=True)
class Area:
    kind: str  # one of `KINDS`
    name: str
    box: Box  # x0, y0, x1, y1 as shares of the card
    label: tuple[float, float, float] | None = None  # middle and height of the letters, in px of the picture; None: no room


@dataclass(frozen=True)
class Skeleton:
    size: tuple[int, int]  # px of the picture, width and height
    areas: tuple[Area, ...]  # lower ones first; the first is the card
    note: str = ""  # what could not be recognised


def _kind(key: str) -> tuple[str, str]:
    """Kind and name of a box of `boxes.boxes`."""
    if key == "layout":
        return "art", "art"
    if key.startswith("stamp"):
        return "stamp", "stamp"
    if key in STRUCTURE:
        return "structure", key.removeprefix("text:")
    if not key.startswith("text:"):
        return "icon", key
    name = key.removeprefix("text:")
    kind = "icon" if name in PICTURED else "small print" if name in SMALL else "text"
    return kind, WRITTEN.get(name, name)


def _width(text: str) -> float:
    """Width of a text by the height of its capitals."""
    (w, h), _ = cv2.getTextSize(text, FONT, 1, 1)
    return w / h


def _pixels(box: Box, size: tuple[int, int]) -> tuple[slice, slice]:
    (w, h), (x0, y0, x1, y1) = size, box
    return slice(round(y0 * h), max(round(y0 * h) + 1, round(y1 * h))), slice(round(x0 * w), max(round(x0 * w) + 1, round(x1 * w)))


def _letters(text: str, width: float, height: float, card: int) -> float:
    """The largest letters, in px, for a text in an area of this size. `card`: height of the picture."""
    return min(LARGEST * card, FILL * height, MARGIN * width / _width(text))


def _around(x: float, y: float, letters: float, text: str) -> tuple[slice, slice]:
    """The pixels of a text with its middle at x, y."""
    w = letters * _width(text) / 2
    return slice(max(0, round(y - letters / 2)), round(y + letters / 2) + 1), slice(max(0, round(x - w)), round(x + w) + 1)


def _labels(areas: list[Area], size: tuple[int, int]) -> list[Area]:
    """The areas with the places of their names: in the middle, or where most room is left if something lies there."""
    top = np.zeros(size[::-1], np.uint8)  # number of the uppermost area per pixel
    for i, a in enumerate(areas):
        top[_pixels(a.box, size)] = i
    out = []
    for i, a in enumerate(areas):
        rows, columns = _pixels(a.box, size)
        seen = (top[rows, columns] == i).astype(np.uint8)
        height, width = seen.shape
        x, y = width / 2, height / 2

        if a.kind == "border":  # a frame: in the middle of its upper side
            height = int(np.argmin(seen[:, width // 2])) or height
            y = height / 2
        elif not seen[_around(x, y, _letters(a.name, width, height, size[1]), a.name)].all():
            room = cv2.distanceTransform(np.pad(seen, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
            _, most, _, (x, y) = cv2.minMaxLoc(room)
            height = width = 2 * most
        letters = _letters(a.name, width, height, size[1])
        fits = a.kind != "card" and letters >= SMALLEST * size[1]
        out.append(Area(a.kind, a.name, a.box, (columns.start + x, rows.start + y, letters) if fits else None))
    return out


def skeleton(info: CardInfo, ratio: float, window: Box | None = None, hidden: Collection[str] = ()) -> Skeleton:
    """The areas of a card. `ratio`: width by height of its picture; `window`: the place of the art, if it was set by hand;
    `hidden`: kinds to leave out.

    Flow:
      1. The boxes of what was recognised; the art of a full art card is the whole card.
      2. In the order of `KINDS`, so that small things lie on large ones. The border is the whole card, with the card's inside on it.
      3. The places of the names, and what could not be recognised.
    """
    # 1. The boxes.
    found = boxes(info.record(), ratio)
    if window:
        found["layout"] = list(window)
    elif info.layout and "layout" not in found:
        found["layout"] = found.get("border", WHOLE)
    inside = found.pop("border", None)

    # 2. The areas.
    order = list(KINDS)
    parts = [Area(*_kind(key), [min(1.0, max(0.0, v)) for v in box]) for key, box in found.items()]
    parts = [a for a in parts if a.kind not in hidden and a.box[0] < a.box[2] and a.box[1] < a.box[3]]
    ground = [Area("border", "border", WHOLE), Area("card", "card", inside)] if inside and "border" not in hidden else [Area("card", "card", WHOLE)]
    size = (round(HEIGHT * ratio), HEIGHT)
    areas = _labels(ground + sorted(parts, key=lambda a: order.index(a.kind)), size)

    # 3. The note.
    missing = [what for what, there in (("art", "layout" in found), ("texts", bool(info.fields))) if not there]
    return Skeleton(size, tuple(areas), f"not recognised: {' and '.join(missing)}" if missing else "")


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _ink(kind: str) -> str:
    """Black or white, which of them is easier to read on the colour of a kind."""
    r, g, b = _rgb(KINDS[kind])
    return "#000000" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "#ffffff"


def _texts(s: Skeleton, names: bool) -> list[tuple[str, float, float, float, str]]:
    """What is written: text, middle, height of the letters, colour. The note is there without the names, too."""
    out = [(a.name, *a.label, _ink(a.kind)) for a in s.areas if a.label] if names else []
    if s.note:
        w, h = s.size
        out.append((s.note, w / 2, 0.5 * h if len(s.areas) < 3 else 0.985 * h, min(0.016 * h, MARGIN * w / _width(s.note)), _ink(s.areas[0].kind)))
    return out


def picture(s: Skeleton, names: bool = True) -> np.ndarray:
    """The areas as BGR."""
    w, h = s.size
    out = np.zeros((h, w, 3), np.uint8)
    for a in s.areas:
        out[_pixels(a.box, s.size)] = _rgb(KINDS[a.kind])[::-1]
    for text, x, y, letters, ink in _texts(s, names):
        scale = letters / cv2.getTextSize("H", FONT, 1, 1)[0][1]
        (wide, high), _ = cv2.getTextSize(text, FONT, scale, 1)
        put_text(out, text, (round(x - wide / 2), round(y + high / 2)), _rgb(ink)[::-1], scale, max(1, round(letters / 9)), outline=0)
    return out


def svg(s: Skeleton, names: bool = True, dpi: float = 300) -> str:
    """The same as SVG, with one group per area and real text."""
    w, h = s.size
    body = []
    for a in s.areas:
        x0, y0, x1, y1 = a.box
        body.append(f'<rect id="{escape(a.name)}" x="{x0 * w:.1f}" y="{y0 * h:.1f}" width="{(x1 - x0) * w:.1f}" height="{(y1 - y0) * h:.1f}" fill="{KINDS[a.kind]}"/>')
    # Capitals are about 0.72 of the font size high; `textLength`: as wide as on the picture, whatever font the viewer has.
    body += [f'<text x="{x:.1f}" y="{y + letters / 2:.1f}" font-size="{letters / 0.72:.1f}" textLength="{letters * _width(text):.1f}" lengthAdjust="spacingAndGlyphs" fill="{ink}">{escape(text)}</text>' for text, x, y, letters, ink in _texts(s, names)]
    mm = 25.4 / dpi
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w * mm:.2f}mm" height="{h * mm:.2f}mm" font-family="sans-serif" text-anchor="middle">', *body, "</svg>", ""])
