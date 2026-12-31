"""The set logos of TCGdex, compared with the stamps on the promo cards: where they are the same
drawing, their transparent background gives the exact outline. Used by stamps.py; the files
come from the card data project (`pkmn-cards images symbols`). Not every set has one."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

from card_straightener.stamps import edge_map

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION

SETS = dict(zip(("Scarlet & Violet", "Paldea Evolved", "Obsidian Flames", "Paradox Rift", "Temporal Forces", "Twilight Masquerade",
                 "Stellar Crown", "Surging Sparks", "Journey Together", "Sword & Shield", "Rebel Clash", "Darkness Ablaze", "Vivid Voltage",
                 "Battle Styles", "Chilling Reign", "Evolving Skies", "Fusion Strike", "Brilliant Stars", "Astral Radiance", "Lost Origin",
                 "Silver Tempest"), (*(f"sv/sv0{i}" for i in range(1, 10)), *(f"swsh/swsh{i}" for i in range(1, 13)))))
COVERS = 0.8  # overlap (intersection over union) from which the logo is the same shape
WIDTHS = np.arange(65, 105, 0.5)  # px of the 245 px picture


def fetch(name: str) -> np.ndarray | None:
    """The logo with its transparency (BGRA), cut to its drawing; None for a set without one."""
    path = SETS[name]
    # An empty file stands for a logo that TCGdex does not have.
    files = (COLLECTION / "cache/tcgdex/logos" / f"{path.split('/')[1]}.{kind}" for kind in ("png", "webp"))
    file = next((f for f in files if f.exists() and f.stat().st_size), None)
    img = cv2.imread(str(file), cv2.IMREAD_UNCHANGED) if file else None
    if img is None or img.ndim != 3 or img.shape[2] != 4:
        return None
    x, y, w, h = cv2.boundingRect((img[..., 3] > 100).astype(np.uint8))
    return img[y:y + h, x:x + w]


def fit(logo: np.ndarray, patch: np.ndarray) -> tuple[float, float, tuple[int, int]]:
    """Agreement (-1..1) of the logo with the patch at the best width, that width, and the place."""
    best = (-1.0, 0.0, (0, 0))
    edges = edge_map(patch)
    for width in WIDTHS:
        size = (round(width), round(logo.shape[0] * width / logo.shape[1]))
        if size[0] > patch.shape[1] or size[1] > patch.shape[0]:
            break
        small = cv2.resize(logo, size, interpolation=cv2.INTER_AREA)
        m = cv2.erode((small[..., 3] > 200).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
        e = edge_map(small[..., :3])
        n = max(float(m.sum()), 1.0)
        z = (e - float((e * m).sum()) / n) * m
        var = cv2.matchTemplate(edges * edges, m, cv2.TM_CCORR) - cv2.matchTemplate(edges, m, cv2.TM_CCORR) ** 2 / n
        r = cv2.matchTemplate(edges, z, cv2.TM_CCORR) / np.sqrt(np.maximum(var, n * 30) * float((z * z).sum()))
        _, v, _, p = cv2.minMaxLoc(r)
        if v > best[0]:
            best = (v, float(width), (p[0], p[1]))
    return best


def outline(name: str, color: np.ndarray, own: np.ndarray, fine: int) -> np.ndarray | None:
    """The stamp's shape (0/1, `fine` times as large as the patch `color`) from the logo; None without a
    logo, or if it does not cover the shape `own` that was found from the cards."""
    logo = fetch(name)
    if logo is None:
        return None
    score, width, (x, y) = fit(logo, color)
    alpha = cv2.resize(logo[..., 3], (round(width * fine), round(logo.shape[0] * width * fine / logo.shape[1])), interpolation=cv2.INTER_AREA)
    out = np.zeros(own.shape, np.uint8)
    h, w = min(alpha.shape[0], own.shape[0] - y * fine), min(alpha.shape[1], own.shape[1] - x * fine)
    out[y * fine:y * fine + h, x * fine:x * fine + w] = alpha[:h, :w] > 100
    cv2.drawContours(out, cv2.findContours(out, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], -1, 1, cv2.FILLED)
    overlap = float((out & own).sum() / (out | own).sum())
    print(f"  logo: agreement {score:.2f} at {width} px, overlap {overlap:.2f}")
    return out if overlap >= COVERS else None
