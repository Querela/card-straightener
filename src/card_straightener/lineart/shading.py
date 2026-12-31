"""Shading: the picture in a few greys, and where a thing is lighter or darker than its own colour (plan 49)."""

from __future__ import annotations

import cv2
import numpy as np

from . import planes as pl
from . import vector as vc
from .flatten import merge_small, smooth
from .lines import ellipse
from .render import SCALE

ROUNDS = 6  # of the smoothing: more than for the flat colours, as only large shapes count
CHANNELS = {"red": 2, "green": 1, "blue": 0}  # of BGR
STRONG = 0.143  # lightness that a colour gains per chroma: L** = L* + 0.143 C*, the short form of Fairchild and Pirrotta 1991 that papers on grey conversion use
DARKEST, LIGHTEST = 30, 240  # greys of the first and the last tone: lines stay visible on the one, white paper beside the other
SAME_TONE = 3  # of 255: levels closer than this are one, in a picture with fewer tones than asked for
JOIN = 55  # percent, how much the base areas join (`planes.follow`)
HARDLY_LIGHTNESS = 0.12  # weight of the lightness in it: nearly only the hue counts, so the shaded side joins the lit one
WEAKEST, PER_STRENGTH = 60, 0.45  # lightness difference (of 255) that counts at strength 0, and how much less per percent
NARROWEST = 7  # px, narrower light and shadow goes
SMALLEST = 250  # px², and smaller pieces
WHITEN, DARKEN = 0.55, 0.6  # light: this much white is mixed in; shadow: the colour times this

# The hints, in px of the working picture.
HATCH, HATCH_LINE = 12, 2
DOTS, DOT = 14, 3
EDGE = 1.5
LIGHT, SHADOW = (0, 150, 240), (150, 110, 90)  # BGR; coloured, so that they are not taken for lines of the drawing


def calm(img: np.ndarray) -> np.ndarray:
    """The picture without texture."""
    return smooth(img, ROUNDS)


def brightness(img: np.ndarray, way: str = "lightness") -> np.ndarray:
    """How bright each pixel is, 0..255, in one of the ways of `options.GREYS`.

    `lightness` is Lab L: the amounts of light in red, green and blue, weighed as the eye does. `strong`
    adds what it leaves out: strong colours look brighter than a grey of the same lightness (Helmholtz-Kohlrausch
    effect). `red`, `green`, `blue`: only that channel, as with a filter in front of black-and-white film."""
    if way in CHANNELS:
        return img[..., CHANNELS[way]].copy()
    if way == "lightness":
        return cv2.cvtColor(img, cv2.COLOR_BGR2LAB)[..., 0]
    lab = cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    return np.clip(np.rint((lab[..., 0] + STRONG * np.hypot(lab[..., 1], lab[..., 2])) * 2.55), 0, 255).astype(np.uint8)


def grey(img: np.ndarray, way: str = "lightness") -> np.ndarray:
    """The picture in black and white (BGR): greys as bright as `brightness` says."""
    value = brightness(img, way)
    if way in CHANNELS:
        return cv2.cvtColor(value, cv2.COLOR_GRAY2BGR)
    return cv2.cvtColor(cv2.merge([value, np.full_like(value, 128), np.full_like(value, 128)]), cv2.COLOR_LAB2BGR)


def tones(light: np.ndarray, count: int, min_area: float, px: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """(area number per pixel, picture with one grey per area) in `count` tones from the `brightness` of the picture `calm`.

    Flow:
      1. Find the levels with k-means, so they lie where the picture has its tones: even steps make dark cards nearly black.
      2. Give each pixel its nearest level, smooth the borders and merge the small areas.
      3. Greys spread evenly: they show the order of the tones, as dark cards are hardly readable in their own.
    """
    # 1. The levels; the fixed seed makes the result repeatable.
    sample = light[::4, ::4].reshape(-1, 1).astype(np.float32)
    cv2.setRNGSeed(1)
    _, _, centers = cv2.kmeans(sample, min(count, len(np.unique(sample))), None, (3, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)  # type: ignore[call-overload]
    levels = np.sort(centers.ravel())
    levels = levels[np.diff(levels, prepend=-255) >= SAME_TONE]

    # 2. Areas.
    label = np.abs(np.arange(256)[:, None] - levels[None]).argmin(1).astype(np.uint8)[light]
    lab = np.stack([levels, np.full(len(levels), 128.0), np.full(len(levels), 128.0)], 1)
    areas = merge_small(cv2.medianBlur(label, 2 * round(4 * px) + 1), min_area, lab, 0.5)

    # 3. The tone that an area has on average. A picture of a single tone keeps its own.
    if len(levels) == 1:
        greys = np.rint(levels).astype(np.uint8)
    else:
        greys = np.linspace(DARKEST, LIGHTEST, len(levels)).astype(np.uint8)
    mean = np.bincount(areas.ravel(), label.ravel()) / np.bincount(areas.ravel())
    return areas, cv2.cvtColor(greys[np.rint(mean).astype(int)][areas], cv2.COLOR_GRAY2BGR)


def base(img: np.ndarray, areas: np.ndarray, flat: np.ndarray, plane: np.ndarray, px: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """The flat colours (`areas`, `flat`) with their shading joined away within the enclosed areas: what a thing is
    coloured with before light and shadow. Without the lines, tree trunks became white and eyes grey (plan 49)."""
    return pl.follow(img, areas, flat, plane, JOIN, px, HARDLY_LIGHTNESS)


def light_shadow(light: np.ndarray, areas: np.ndarray, strength: float, px: float = 1.0) -> np.ndarray:
    """Per pixel 1 for light, -1 for shadow, 0 for neither: how far the lightness of the picture `calm` is from the typical one
    of its base area. It cannot tell a pattern from shading: dark stripes count as shadow.

    Flow:
      1. The typical lightness of an area is the median: a few highlights do not change it.
      2. What differs by more than `strength` allows, without narrow parts and small pieces.
    """
    # 1. The median per area, from its pixels sorted by lightness.
    n = int(areas.max()) + 1
    order = np.lexsort((light.ravel(), areas.ravel()))
    size = np.bincount(areas.ravel(), minlength=n)
    middle = light.ravel()[order][np.minimum(np.cumsum(size) - size + size // 2, light.size - 1)].astype(np.float32)

    # 2. Light, then shadow.
    apart = cv2.GaussianBlur(light - middle[areas], (0, 0), 2 * px)
    limit = WEAKEST - PER_STRENGTH * strength
    out = np.zeros(light.shape, np.int8)
    for sign in (1, -1):
        mask = cv2.morphologyEx((sign * apart > limit).astype(np.uint8), cv2.MORPH_OPEN, ellipse(NARROWEST * px))
        _, lab, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=4)
        large = stats[:, cv2.CC_STAT_AREA] >= SMALLEST * px * px
        large[0] = False
        out[large[lab]] = sign
    return out


def lit(areas: np.ndarray, flat: np.ndarray, shade: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Areas and colours with light and shadow as lighter and darker areas of their own."""
    out = flat.astype(np.float32)
    out[shade > 0] = out[shade > 0] * (1 - WHITEN) + 255 * WHITEN
    out[shade < 0] *= DARKEN
    code = areas.astype(np.int64) * 3 + shade + 1
    return np.unique(code, return_inverse=True)[1].reshape(areas.shape).astype(np.int32), out.astype(np.uint8)


def hints(shade: np.ndarray, px: float = 1.0) -> np.ndarray:
    """Light as dots, shadow as hatching, each with an outline: BGRA, `SCALE` times the working size, opaque or clear."""
    big = cv2.medianBlur(cv2.resize((shade + 1).astype(np.uint8), None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_NEAREST), 5)
    out = np.zeros((*big.shape, 4), np.uint8)
    ys, xs = np.indices(big.shape, np.int32)
    unit = SCALE * px
    line = max(1, round(HATCH_LINE * unit))
    hatched = (xs + ys) % max(4, round(HATCH * unit)) < line
    step = max(4, round(DOTS * unit))
    dotted = np.hypot(xs % step - step / 2, ys % step - step / 2) <= DOT / 2 * unit
    for value, pattern, color in ((2, dotted, LIGHT), (0, hatched, SHADOW)):
        mask = (big == value).astype(np.uint8)
        rim = mask - cv2.erode(mask, np.ones((3, 3), np.uint8), iterations=max(1, round(EDGE * unit / 2)))
        out[((mask > 0) & pattern) | (rim > 0)] = (*color, 255)
    return out


def hints_svg(shade: np.ndarray, px: float = 1.0) -> list[str]:
    """The same as parts of an SVG file, in px of the working picture."""
    paths = vc.area_paths(vc.trace_borders((shade + 1).astype(np.int32)))
    light, shadow = vc.hex_color(np.array(LIGHT)), vc.hex_color(np.array(SHADOW))
    dots, hatch = DOTS * px, HATCH * px / 2 ** 0.5  # the hatching is measured along the axes
    out = [f'<defs><pattern id="dots" patternUnits="userSpaceOnUse" width="{dots:.2f}" height="{dots:.2f}">'
           f'<circle cx="{dots / 2:.2f}" cy="{dots / 2:.2f}" r="{DOT / 2 * px:.2f}" fill="{light}"/></pattern>'
           f'<pattern id="hatching" patternUnits="userSpaceOnUse" width="{hatch:.2f}" height="{hatch:.2f}" patternTransform="rotate(45)">'
           f'<rect width="{HATCH_LINE * px / 2 ** 0.5:.2f}" height="{hatch:.2f}" fill="{shadow}"/></pattern></defs>']
    for name, value, fill, color in (("light", 2, "dots", light), ("shadow", 0, "hatching", shadow)):
        if value in paths:
            out.append(f'<path id="{name}" d="{paths[value]}" fill="url(#{fill})" fill-rule="evenodd" stroke="{color}" stroke-width="{EDGE * px:.2f}"/>')
    return out
