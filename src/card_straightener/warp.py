"""Rectification: homography to a flat 63:88 card, margins, rounded alpha and de-bending."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from . import CARD_RATIO, CORNER_RADIUS_RATIO
from .geometry import side_lengths


def card_size(width: int) -> tuple[int, int]:
    """Output card size (width, height) for a given width at the standard ratio."""
    return int(width), int(round(width / CARD_RATIO))


def card_rect(size: tuple[int, int], margin: float) -> np.ndarray:
    w, h = size
    m = float(margin)
    return np.array([[m, m], [m + w, m], [m + w, m + h], [m, m + h]], dtype=np.float64)


def homography(quad: np.ndarray, size: tuple[int, int], margin: float) -> np.ndarray:
    """Source -> output homography mapping the quad onto the card rectangle.

    A 3x3 matrix H on homogeneous points: (x', y', w') = H (x, y, 1), output pixel (x' / w', y' / w').
    Four point pairs determine it exactly (8 unknowns, H is only defined up to scale).
    """
    return cv2.getPerspectiveTransform(np.asarray(quad, np.float32), card_rect(size, margin).astype(np.float32))


SIDE_PARAM = "top TL->TR, right TR->BR, bottom BR->BL, left BL->TL"


@dataclass
class Bend:
    """Residual shape of each card side in rectified pixels, after the homography.

    profiles[i] are polynomial coefficients (highest power first, as np.polyval) of the
    side's outward displacement over its parameter t in [0, 1] (clockwise: top TL->TR,
    right TR->BR, bottom BR->BL, left BL->TL). A bulge is a profile that is zero at both
    ends; a curled corner is one that grows towards an end.
    """

    profiles: tuple = ((0.0,), (0.0,), (0.0,), (0.0,))  # top, right, bottom, left

    @property
    def active(self) -> bool:
        # Any non-zero coefficient (an all-zero polynomial means "no bend" on that side).
        return any(np.any(np.abs(np.asarray(c)) > 1e-6) for c in self.profiles)

    def side(self, i: int, t: np.ndarray) -> np.ndarray:
        return np.polyval(np.asarray(self.profiles[i], dtype=np.float64), t)

    def max_abs(self, i: int) -> float:
        # Largest displacement of side i in px, sampled at 41 points along t.
        return float(np.abs(self.side(i, np.linspace(0, 1, 41))).max())

    def to_json(self, size: tuple[int, int]) -> dict:
        """{"size": [w, h], "profiles": [[c3 .. c0] x 4]}: the coefficients (highest power first)
        in rectified px of a card of `size`, sides clockwise from the top. The picker exports
        this form (src/web/lib/bend.js)."""
        return {"size": [int(size[0]), int(size[1])],
                "profiles": [[float(c) for c in np.atleast_1d(p)] for p in self.profiles]}

    @classmethod
    def from_json(cls, d: dict, size: tuple[int, int] | None = None) -> "Bend":
        """Inverse of `to_json`, rescaled to a card of `size` (default: the recorded size). A
        profile moves its side along the normal: top/bottom in y (scale h'/h), left/right in x
        (scale w'/w)."""
        w0, h0 = d["size"]
        w, h = size or (w0, h0)
        scale = (h / h0, w / w0, h / h0, w / w0)
        return cls(tuple(tuple(float(c) * f for c in p) for p, f in zip(d["profiles"], scale)))

    def plus(self, other: "Bend") -> "Bend":
        # Sum of two corrections: add polynomials coefficient-wise, left-padding the shorter one
        # with zeros so equal powers line up (coefficients are highest power first).
        def add(a, b):
            a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
            n = max(len(a), len(b))
            return tuple(np.pad(a, (n - len(a), 0)) + np.pad(b, (n - len(b), 0)))
        return Bend(tuple(add(a, b) for a, b in zip(self.profiles, other.profiles)))


def checked_bend(value: Any, max_coefficients: int | None = None) -> dict | None:
    """A bend from a record or request in the form of `Bend.to_json`, with plain numbers; None if it is
    absent or malformed (or a profile has more than `max_coefficients`)."""
    try:
        size = [int(v) for v in value["size"]]
        profiles = [[float(c) for c in p] for p in value["profiles"]]
    except (TypeError, KeyError, ValueError, OverflowError):
        return None
    if len(size) != 2 or min(size) <= 0 or len(profiles) != 4 or not all(profiles):
        return None
    if max_coefficients is not None and max(map(len, profiles)) > max_coefficients:
        return None
    if not np.isfinite(np.concatenate(profiles)).all():
        return None
    return {"size": size, "profiles": profiles}


def bend_offset(size: tuple[int, int], bend: Bend, u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Bend displacement (dx, dy) in rectified pixels at card positions u = x / w, v = y / h
    (each clipped to [0, 1]).

    A Coons patch: the top and bottom profiles are blended linearly over v, the left and
    right ones over u. On a side this is exactly that side's profile (the opposite one has
    weight 0); inside the card the displacement fades between them. Each profile moves its
    side along the side's own normal (outward = -y on top, +x right, +y bottom, -x left), so
    x shifts only come from the left/right profiles and y shifts only from top/bottom.
    """
    u = np.clip(u, 0, 1)
    v = np.clip(v, 0, 1)
    # Profiles run clockwise (see Bend), so bottom and left are evaluated at 1 - u / 1 - v.
    p_top, p_right = bend.side(0, u), bend.side(1, v)
    p_bottom, p_left = bend.side(2, 1 - u), bend.side(3, 1 - v)
    # An output pixel on a side samples the real (displaced) edge: outward = -y top, +x right ...
    return (1 - u) * (-p_left) + u * p_right, (1 - v) * (-p_top) + v * p_bottom


def bend_displacement(size: tuple[int, int], margin: int, bend: Bend) -> tuple[np.ndarray, np.ndarray]:
    """Displacement (dx, dy) in rectified pixels of every output pixel, for a canvas of
    `size` plus `margin` (see `bend_offset`). This is the field de-bending removes.
    """
    w, h = size
    xs, ys = np.meshgrid(np.arange(w + 2 * margin, dtype=np.float64), np.arange(h + 2 * margin, dtype=np.float64))
    return bend_offset(size, bend, (xs - margin) / w, (ys - margin) / h)


def output_maps(hom: np.ndarray, size: tuple[int, int], margin: int, bend: Bend | None = None
                ) -> tuple[np.ndarray, np.ndarray]:
    """Per-output-pixel source coordinates (map_x, map_y) for cv2.remap.

    The bend is applied in rectified space (after the homography) as a Coons-style blend of
    four side displacements that vanish at the corners, so foreshortening is unaffected.
    """
    w, h = size
    out_w, out_h = w + 2 * margin, h + 2 * margin
    xs, ys = np.meshgrid(np.arange(out_w, dtype=np.float64), np.arange(out_h, dtype=np.float64))
    # Backward mapping: for every output pixel find where to sample in the source. The bend first
    # moves the sample point within the rectified card, then H^-1 maps it to the photo.
    if bend is not None and bend.active:
        dx, dy = bend_displacement(size, margin, bend)
        xs, ys = xs + dx, ys + dy
    inv = np.linalg.inv(hom)
    # H^-1 (x, y, 1) written out per row, then the perspective division by the third component.
    den = inv[2, 0] * xs + inv[2, 1] * ys + inv[2, 2]
    mx = (inv[0, 0] * xs + inv[0, 1] * ys + inv[0, 2]) / den
    my = (inv[1, 0] * xs + inv[1, 1] * ys + inv[1, 2]) / den
    return mx.astype(np.float32), my.astype(np.float32)


def rectify(bgr: np.ndarray, quad: np.ndarray, size: tuple[int, int], margin: int = 0,
            bend: Bend | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Warp the card to `size` (+ margin on every side).

    Returns (image, coverage) where coverage is 255 for pixels that came from inside the
    source image. The margin shows the real surroundings from the photo.
    """
    hom = homography(quad, size, margin)
    src = bgr
    # Anti-alias when shrinking a large card: blur roughly by the downscale factor.
    shrink = float(np.mean(side_lengths(quad))) / float(np.mean([size[0], size[1], size[0], size[1]]))
    if shrink > 1.5:
        src = cv2.GaussianBlur(bgr, (0, 0), 0.45 * shrink)
    mx, my = output_maps(hom, size, margin, bend)
    out = cv2.remap(src, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    h, w = bgr.shape[:2]
    coverage = ((mx >= 0) & (mx <= w - 1) & (my >= 0) & (my <= h - 1)).astype(np.uint8) * 255
    return out, coverage


def rounded_alpha(size: tuple[int, int], margin: int, radius_ratio: float = CORNER_RADIUS_RATIO,
                  supersample: int = 4) -> np.ndarray:
    """Anti-aliased alpha of the rounded card shape; the margin is transparent."""
    w, h = size
    s = supersample
    big = np.zeros(((h + 2 * margin) * s, (w + 2 * margin) * s), np.uint8)
    r = radius_ratio * w * s
    x0, y0, x1, y1 = margin * s, margin * s, (margin + w) * s - 1, (margin + h) * s - 1
    ri = int(round(r))
    cv2.rectangle(big, (x0 + ri, y0), (x1 - ri, y1), 255, -1)
    cv2.rectangle(big, (x0, y0 + ri), (x1, y1 - ri), 255, -1)
    for cx, cy in ((x0 + ri, y0 + ri), (x1 - ri, y0 + ri), (x1 - ri, y1 - ri), (x0 + ri, y1 - ri)):
        cv2.circle(big, (cx, cy), ri, 255, -1, lineType=cv2.LINE_AA)
    return cv2.resize(big, (w + 2 * margin, h + 2 * margin), interpolation=cv2.INTER_AREA)


def compose_output(image: np.ndarray, coverage: np.ndarray, size: tuple[int, int], margin: int,
                   transparent: bool, radius_ratio: float = CORNER_RADIUS_RATIO) -> np.ndarray:
    """BGR output, or BGRA where background, margin and rounded corners are transparent."""
    if not transparent:
        return image
    alpha = rounded_alpha(size, margin, radius_ratio)
    alpha = np.minimum(alpha, coverage)
    return np.dstack([image, alpha])


def rotate_quad(quad: np.ndarray, quarter_turns: int) -> np.ndarray:
    """Re-label corners so the card content turns clockwise by quarter_turns * 90 degrees.

    The output stays portrait, so 90/270 are for cards photographed sideways (where the
    automatic choice of the top side was wrong) and 180 fixes upside-down cards.
    """
    return np.roll(np.asarray(quad), int(quarter_turns) % 4, axis=0)
