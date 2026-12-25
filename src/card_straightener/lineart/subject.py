"""The subject of the art (Pokémon, person, item) as a mask, from two models that complement each other:
`subject` finds compact shapes, `figure` drawn figures with limbs, but nothing at all on some cards
(lab/lineart-eval). Whichever of the two is sure counts."""

from __future__ import annotations

import cv2
import numpy as np

from .. import models

NAMES = ("subject", "figure")
SURE = 0.43  # probability from which a pixel belongs to the subject
SMALLEST = 0.02  # share of the art; smaller finds are noise
LARGEST = 0.9  # share of the art; then nothing was told apart


def available() -> tuple[str, ...]:
    return tuple(n for n in NAMES if models.available(n))


def _compact(img: np.ndarray) -> np.ndarray:
    """U2-Net small: 320 x 320 px, RGB normalised as in ImageNet."""
    x = cv2.resize(img, (320, 320), interpolation=cv2.INTER_AREA)[..., ::-1] / 255.0
    x = (x / max(x.max(), 1e-6) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    y = models.run("subject", 0, x.transpose(2, 0, 1)[None].astype(np.float32))[0, 0]
    y = (y - y.min()) / max(float(y.max() - y.min()), 1e-6)
    return cv2.resize(y, img.shape[1::-1], interpolation=cv2.INTER_LINEAR)


def _figure(img: np.ndarray, side: int = 1024) -> np.ndarray:
    """ISNet: the picture centred on a black square, RGB 0..1."""
    h, w = img.shape[:2]
    s = side / max(h, w)
    small = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    hh, ww = small.shape[:2]
    y0, x0 = (side - hh) // 2, (side - ww) // 2
    x = np.zeros((side, side, 3), np.float32)
    x[y0:y0 + hh, x0:x0 + ww] = small[..., ::-1] / 255.0
    y = models.run("figure", 0, x.transpose(2, 0, 1)[None])[0, 0]
    return cv2.resize(y[y0:y0 + hh, x0:x0 + ww], (w, h), interpolation=cv2.INTER_LINEAR)


def find(img: np.ndarray, names: tuple[str, ...]) -> np.ndarray | None:
    """Mask (0/1) of the subject; None without a model or a clear find. Each model is judged by itself:
    one that marks nearly everything must not spoil the find of the other."""
    found = []
    for name in names:
        try:
            mask = clean(((_compact(img) if name == "subject" else _figure(img)) > SURE).astype(np.uint8))
        except models.ModelFailed:
            continue  # the other one may still run
        if mask is not None:
            found.append(mask)
    return clean(np.maximum.reduce(found)) if found else None


def clean(mask: np.ndarray) -> np.ndarray | None:
    """Without specks and without small holes; None if nothing useful is left."""
    for value in (0, 1):  # fill the holes, then drop the specks
        n, lab, stats, _ = cv2.connectedComponentsWithStats((mask == value).astype(np.uint8), connectivity=4)
        small = stats[:, cv2.CC_STAT_AREA] < (0.004 if value == 0 else SMALLEST) * mask.size
        small[0] = False
        mask = np.where(small[lab], 1 - value, mask).astype(np.uint8)
    return mask if SMALLEST <= mask.mean() <= LARGEST else None
