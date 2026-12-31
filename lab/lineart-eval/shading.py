"""Trials for the step Shading (plan 49): tones, and light and shadow.
  uv run lab/lineart-eval/shading.py   ->  out/lineart-eval/{tones,light}.jpg
"""

from __future__ import annotations

import cv2
import numpy as np
from depth_models import NAMES
from study_cards import load, sheet, tile

from card_straightener.lineart import planes as pl
from card_straightener.lineart.flatten import merge_small, smooth
from card_straightener.lineart.lines import ellipse


def lightness(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0]


def tones(img: np.ndarray, count: int, adapted: bool, min_area: float = 1600) -> np.ndarray:
    """The lightness in `count` levels. Even: steps of the same size between the darkest and the lightest 1 %;
    adapted: k-means, so that levels lie where the picture has its tones."""
    light = lightness(smooth(img, 6))
    if adapted:
        cv2.setRNGSeed(1)
        _, _, c = cv2.kmeans(light[::4, ::4].reshape(-1, 1).astype(np.float32), count, None, (3, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
        levels = np.sort(c.ravel())
    else:
        lo, hi = np.percentile(light, [1, 99])
        levels = lo + (np.arange(count) + 0.5) * (hi - lo) / count
    label = np.abs(np.arange(256)[:, None] - levels[None]).argmin(1).astype(np.uint8)[light]
    centers = np.stack([levels, np.full(count, 128.0), np.full(count, 128.0)], 1)
    areas = merge_small(cv2.medianBlur(label, 9), min_area, centers, 0.5)
    size = np.bincount(areas.ravel())
    mean = np.bincount(areas.ravel(), label.ravel()) / size
    # The grey of the level, not of the area: a few greys only. Spread evenly, else dark cards are hardly readable.
    return np.linspace(30, 240, count).astype(np.uint8)[np.rint(mean).astype(int)][areas]


def light_shadow(d: dict[str, np.ndarray], base: str, strength: float) -> tuple[np.ndarray, np.ndarray]:
    """(1 light, -1 shadow, per pixel: how far the smoothed lightness is from the typical one of its base area; the base colours)."""
    img = d["art"]
    subject = d["subject"].astype(np.int32)
    plane = subject if base == "flat" else d["planes"]
    old = pl.LIGHTNESS
    pl.LIGHTNESS = 0.12  # nearly only the hue counts
    areas, colors = pl.follow(img, d["areas"], d["flat"], plane, 55)
    pl.LIGHTNESS = old
    light = lightness(smooth(img, 6)).astype(np.float32)
    n = int(areas.max()) + 1
    order = np.lexsort((light.ravel(), areas.ravel()))
    size = np.bincount(areas.ravel(), minlength=n)
    middle = light.ravel()[order][np.cumsum(size) - size + size // 2]
    apart = cv2.GaussianBlur(light - middle[areas], (0, 0), 2)
    limit = 60 - 0.45 * strength
    out = np.zeros(light.shape, np.int8)
    for sign in (1, -1):
        mask = cv2.morphologyEx((sign * apart > limit).astype(np.uint8), cv2.MORPH_OPEN, ellipse(7))
        _, lab, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
        big = stats[:, cv2.CC_STAT_AREA] >= 250
        big[0] = False
        out[big[lab]] = sign
    return out, colors


def show(d: dict[str, np.ndarray], ls: np.ndarray, onto: str | np.ndarray) -> np.ndarray:
    """On the flat colours (white / dark mixed in), or as hints on white paper."""
    lines = cv2.resize(d["image"], d["art"].shape[1::-1], interpolation=cv2.INTER_AREA)
    if isinstance(onto, str):
        out = np.full(d["art"].shape, 255, np.uint8)
        yy, xx = np.indices(ls.shape)
        hatch = ((xx + yy) % 12 < 2) & (ls < 0)
        out[hatch] = (150, 110, 90)
        dots = (xx % 14 < 3) & (yy % 14 < 3) & (ls > 0)
        out[dots] = (0, 150, 240)
        for sign, color in ((1, (0, 150, 240)), (-1, (150, 110, 90))):
            m = (ls == sign).astype(np.uint8)
            out[(m - cv2.erode(m, ellipse(3))) > 0] = color
    else:
        out = onto.astype(np.float32)
        out[ls > 0] = out[ls > 0] * 0.45 + 255 * 0.55
        out[ls < 0] *= 0.6
        out = out.astype(np.uint8)
    return cv2.multiply(out, cv2.cvtColor(lines, cv2.COLOR_GRAY2BGR), scale=1 / 255)


if __name__ == "__main__":
    rows, rows2 = [], []
    for name in NAMES:
        d = load(name)
        rows.append([tile(d["art"], name), tile(lightness(d["art"]), "lightness (no tones)")]
                    + [tile(tones(d["art"], n, a), f"{n} tones, {'adapted' if a else 'even'}") for n in (3, 4, 6) for a in (False, True)])
        (a, ca), (b, cb) = light_shadow(d, "flat", 60), light_shadow(d, "planes", 60)
        rows2.append([tile(d["art"], name), tile(show(d, a * 0, d["flat"]), "today: flat colours"), tile(show(d, a, d["flat"]), "A on today's flat colours"),
                      tile(show(d, a * 0, ca), "base colours, shading joined"), tile(show(d, a, ca), "A: light and shadow on these"),
                      tile(show(d, b, cb), "B: the same, base from the lines"), tile(show(d, a, "paper"), "A as hints: dots light, hatched shadow")])
    sheet("tones.jpg", rows)
    sheet("light.jpg", rows2)
