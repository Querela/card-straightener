"""Turns a scan into something like the output of `extract` on a photo: outline off, light, glare, sleeve, blur, stickers."""

from collections.abc import Callable

import cv2
import numpy as np

SIZE = (160, 224)  # width, height of the network's input


def warp(img: np.ndarray, off: np.ndarray, around: np.ndarray | None = None, size: tuple[int, int] = SIZE) -> np.ndarray:
    """The card cut out with corners that are off by `off` (4 x 2, share of the diagonal; + = right, down).
    What lies outside the card comes from `around` (any picture), else the border is repeated."""
    h, w = img.shape[:2]
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    out = np.float32([[0, 0], [size[0], 0], [size[0], size[1]], [0, size[1]]])
    m = cv2.getPerspectiveTransform(corners + np.float32(off * np.hypot(w, h)), out)
    small = cv2.warpPerspective(img, m, size, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    if around is not None:
        inside = cv2.warpPerspective(np.full((h, w), 255, np.uint8), m, size)
        small = np.where(inside[..., None] > 127, small, cv2.resize(around, size, interpolation=cv2.INTER_AREA))
    return small


def photo(img: np.ndarray, other: Callable[[], np.ndarray], rng: np.random.Generator) -> np.ndarray:
    """A random photo of the scan `img` (BGR); `other` gives another card, for the surroundings.

    Flow:
      1. Outline: each side and corner off, mostly a little, sometimes much.
      2. Things on the card: stickers, glare, the haze of a sleeve.
      3. Light and camera: white balance, brightness, contrast, blur, few pixels, noise, JPEG.
    """
    w, h = SIZE

    # 1.
    most = rng.choice([0.004, 0.012, 0.03, 0.055], p=[.2, .35, .3, .15])
    sides = rng.uniform(-most, most, 4) * 0.7  # left, top, right, bottom
    off = np.array([[sides[0], sides[1]], [sides[2], sides[1]], [sides[2], sides[3]], [sides[0], sides[3]]]) + rng.uniform(-most, most, (4, 2)) * 0.5
    kind = rng.random()
    around = None
    if kind < 0.6:
        around = np.empty((8, 8, 3), np.uint8)
        around[:] = rng.integers(0, 256, 3)
        around = np.clip(around + rng.normal(0, rng.uniform(0, 40), around.shape), 0, 255).astype(np.uint8)
    elif kind < 0.85:
        card = other()
        a = rng.integers(0, card.shape[0] // 2)
        around = card[a:a + card.shape[0] // 3]
    out = warp(img, off, around).astype(np.float32)

    # 2.
    if rng.random() < 0.15:
        x, y, r = rng.integers(0, w), rng.integers(0, h), int(rng.integers(5, 28))
        cv2.rectangle(out, (int(x), int(y)), (int(x) + 2 * r, int(y) + r), rng.uniform(0, 255, 3).tolist(), -1)
    if rng.random() < 0.45:
        glare = np.zeros((h // 4, w // 4), np.float32)
        centre = (int(rng.integers(0, w // 4)), int(rng.integers(0, h // 4)))
        cv2.ellipse(glare, centre, (int(rng.integers(2, 22)), int(rng.integers(2, 12))), float(rng.uniform(0, 180)), 0, 360, 1.0, -1)
        glare = cv2.resize(cv2.GaussianBlur(glare, (0, 0), float(rng.uniform(0.5, 6))), (w, h))[..., None]
        out += (255 - out) * glare * rng.uniform(0.2, 1.0)
    if rng.random() < 0.3:
        haze = rng.uniform(0.05, 0.3)
        out = out * (1 - haze) + 255 * haze * rng.uniform(0.5, 1)

    # 3. The change of the colours as a table per channel, as a power per pixel is slow.
    x = np.arange(256)[:, None] * rng.uniform(0.82, 1.18, 3)
    x = (x - 128) * rng.uniform(0.6, 1.25) + 128 + rng.uniform(-45, 35)
    x = 255 * np.clip(x / 255, 0, 1) ** rng.uniform(0.7, 1.5)
    out = cv2.LUT(np.clip(out, 0, 255).astype(np.uint8), x.astype(np.uint8)[:, None, :]).astype(np.float32)
    if rng.random() < 0.15:  # holo foil, faded prints: the colours are off, the drawing stays
        grey = out.mean(2, keepdims=True)
        out = grey + (out - grey) * rng.uniform(0, 1)
    if rng.random() < 0.5:
        out = cv2.GaussianBlur(out, (0, 0), float(rng.uniform(0.3, 1.6)))
    if rng.random() < 0.3:
        f = rng.uniform(0.35, 0.9)
        out = cv2.resize(cv2.resize(out, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_CUBIC)
    out = np.clip(out + rng.standard_normal(out.shape, np.float32) * rng.uniform(0, 8), 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        out = cv2.imdecode(cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(35, 95))])[1], cv2.IMREAD_COLOR)
    return out
