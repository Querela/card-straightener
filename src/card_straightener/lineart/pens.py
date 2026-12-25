"""Palettes of pens for colour by numbers (plan 31): the file format, and which pen is closest to a colour.

A palette is a JSON file: {"name", "brand", "series", "kind", "source", "url", "colors": [{"code", "hex", "name"}]};
only `name` and `colors` with `code` and `hex` are required. The tables of the makers are not part of the package.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import cv2
import numpy as np

MOST = 1000  # pens in a palette
LONGEST = 200  # characters of a text about the palette
LONGEST_LABEL = 24  # of a code or a colour's name, for the legend
ABOUT = ("brand", "series", "kind", "source", "url")


@dataclass(frozen=True)
class Pen:
    code: str
    hex: str  # rrggbb
    name: str = ""

    def __post_init__(self) -> None:
        if not self.code or len(self.code) > LONGEST_LABEL or len(self.name) > LONGEST_LABEL:
            raise ValueError(f"a pen needs a code; code and name have at most {LONGEST_LABEL} characters")
        if not re.fullmatch(r"[0-9a-f]{6}", self.hex):
            raise ValueError(f"{self.code}: the colour must be six hex digits")


@dataclass(frozen=True)
class Palette:
    id: str
    name: str
    pens: tuple[Pen, ...]
    about: tuple[tuple[str, str], ...] = ()  # of `ABOUT`, those that are given

    def to_json(self) -> dict[str, Any]:
        """The file's content and the id."""
        return {"id": self.id, "name": self.name, **dict(self.about),
                "colors": [{"code": p.code, "hex": p.hex, **({"name": p.name} if p.name else {})} for p in self.pens]}


def pens_from_json(data: Any) -> tuple[Pen, ...]:
    """ValueError for anything that is not a list of pens with different codes."""
    if not isinstance(data, (list, tuple)) or len(data) > MOST:
        raise ValueError(f"the colours must be a list of at most {MOST}")
    pens = []
    for c in data:
        if not isinstance(c, dict) or not isinstance(c.get("code"), str) or not isinstance(c.get("hex"), str) or not isinstance(c.get("name", ""), str):
            raise ValueError('every colour needs "code" and "hex" as text')
        pens.append(Pen(c["code"].strip(), c["hex"].strip().lstrip("#").lower(), c.get("name", "").strip()))
    if len({p.code for p in pens}) < len(pens):
        raise ValueError("two colours have the same code")
    return tuple(pens)


def palette_from_json(data: Any, id: str) -> Palette:
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError('a palette is an object with a "name" and "colors"')
    pens = pens_from_json(data.get("colors"))
    if not pens:
        raise ValueError("the palette has no colours")
    about = tuple((k, str(data[k])[:LONGEST]) for k in ABOUT if data.get(k))
    return Palette(id, data["name"].strip()[:LONGEST], pens, about)


def load(path: Path) -> Palette:
    """ValueError for a file that is not a palette (also for broken JSON), OSError if it cannot be read."""
    return palette_from_json(json.loads(path.read_text(encoding="utf-8")), path.stem)


def colors(pens: Sequence[Pen]) -> np.ndarray:
    """n x 3, BGR."""
    return np.array([[int(p.hex[i:i + 2], 16) for i in (4, 2, 0)] for p in pens], np.uint8).reshape(-1, 3)


def lab(bgr: np.ndarray) -> np.ndarray:
    """L* 0..100, a*, b* of n x 3 colours."""
    return cv2.cvtColor(bgr.reshape(1, -1, 3).astype(np.float32) / 255, cv2.COLOR_BGR2LAB)[0].astype(np.float64)


def difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """CIEDE2000 between Lab colours (last axis; the others broadcast). About 1 is just visible, from
    about 10 on two colours no longer pass for the same. Plain distances in Lab rate strong colours
    wrongly: a hot pink came closest to a dark red.

    Flow (Sharma, Wu, Dalal 2005, doi.org/10.1002/col.20070):
      1. Stretch a* of greyish colours; chroma and hue from that.
      2. Differences and means of lightness, chroma and hue.
      3. Weights: the eye is less sensitive to differences between strong colours.
      4. The term that turns the ellipses in the blues.
    """
    # 1. Chroma and hue.
    l1, a1, b1 = np.moveaxis(np.asarray(a, float), -1, 0)
    l2, a2, b2 = np.moveaxis(np.asarray(b, float), -1, 0)
    mean = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    stretch = 1.5 - 0.5 * np.sqrt(mean ** 7 / (mean ** 7 + 25.0 ** 7))
    c1, c2 = np.hypot(a1 * stretch, b1), np.hypot(a2 * stretch, b2)
    h1, h2 = (np.degrees(np.arctan2(y, x * stretch)) % 360 for y, x in ((b1, a1), (b2, a2)))

    # 2. Differences and means. A grey has no hue.
    grey = c1 * c2 == 0
    turn = np.where(grey, 0, (h2 - h1 + 180) % 360 - 180)
    turn = np.where((turn == -180) & (h2 > h1), 180, turn)
    dl, dc, dh = l2 - l1, c2 - c1, 2 * np.sqrt(c1 * c2) * np.sin(np.radians(turn / 2))
    light, chroma = (l1 + l2) / 2, (c1 + c2) / 2
    hue = np.where(grey, h1 + h2, np.where(np.abs(h1 - h2) <= 180, (h1 + h2) / 2, (h1 + h2 + 360) / 2 % 360))

    # 3. Weights.
    t = (1 - 0.17 * np.cos(np.radians(hue - 30)) + 0.24 * np.cos(np.radians(2 * hue))
         + 0.32 * np.cos(np.radians(3 * hue + 6)) - 0.2 * np.cos(np.radians(4 * hue - 63)))
    dl = dl / (1 + 0.015 * (light - 50) ** 2 / np.sqrt(20 + (light - 50) ** 2))
    dc, dh = dc / (1 + 0.045 * chroma), dh / (1 + 0.015 * chroma * t)

    # 4. Blues.
    turned = (-2 * np.sqrt(chroma ** 7 / (chroma ** 7 + 25.0 ** 7))
              * np.sin(np.radians(60 * np.exp(-((hue - 275) / 25) ** 2))))
    return np.sqrt(dl ** 2 + dc ** 2 + dh ** 2 + turned * dc * dh)


def match(bgr: np.ndarray, pens: Sequence[Pen]) -> tuple[np.ndarray, np.ndarray]:
    """Per colour (n x 3, BGR) the index of the closest pen and the difference to it."""
    apart = difference(lab(bgr)[:, None], lab(colors(pens))[None])
    return apart.argmin(1), apart.min(1)
