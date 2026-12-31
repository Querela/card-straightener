"""Trial for the step Shading (plan 49): ways to turn colours into greys, smooth and in 4 tones.
  uv run lab/lineart-eval/grey.py   ->  out/lineart-eval/grey.jpg
"""

from __future__ import annotations

import cv2
import numpy as np
from study_cards import load, sheet, tile

from card_straightener.lineart import shading

CARDS = ("SWSH9_EN_TG17", "ME02_EN_42", "EX6_EN_63", "SM8_EN_206")


WAYS = {
    "lightness (now)": lambda i: cv2.cvtColor(i, cv2.COLOR_BGR2LAB)[..., 0],
    "luma (photo software)": lambda i: cv2.cvtColor(i, cv2.COLOR_BGR2GRAY),
    "strong colours brighter": lambda i: shading.brightness(i, "strong"),
    "average": lambda i: i.mean(2).astype(np.uint8),
    "brightest channel": lambda i: i.max(2),
    "red filter": lambda i: i[..., 2],
    "green filter": lambda i: i[..., 1],
    "blue filter": lambda i: i[..., 0],
}

if __name__ == "__main__":
    rows = []
    for name in CARDS:
        img = load(name)["art"]
        calm = shading.calm(img)
        greys = {way: f(calm) for way, f in WAYS.items()}
        four = {way: shading.tones(g, 4, 1600)[1][..., 0] for way, g in greys.items()}
        base = four["lightness (now)"]
        print(name, {way: f"{(t != base).mean():.0%}" for way, t in four.items()})
        rows += [[tile(img, name), *(tile(f(img), way) for way, f in WAYS.items())], [tile(img, "4 tones:"), *(tile(t, way) for way, t in four.items())]]
    sheet("grey.jpg", rows)
