"""Stamps printed onto the art of promo cards: the logo of a set, the anniversary Pikachu, Pokémon League, Pokémon Card Gym,
Play! Pokémon, World Championships, Battle Road, Winner, Prerelease, snowflakes, and shops (Pokémon Center, GameStop …).

`find(card)` compares the card with the shapes in `stamps.npz` (a mask and an edge map per stamp, no
pictures), made from a card collection by lab/stamps. The collection is not needed here. Stamps it does not
know are not found.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np

WIDTH = 245  # px, card width at which stamps are compared
HEIGHT = 337  # px, height of the pictures from which the shapes were made; a straightened card is 5 px taller at this width
STRONG = 60.0  # step (0..255) from which an edge counts fully
PLAIN = 30.0  # variance of the edges below which a place is too plain to compare
SURE = 0.72  # agreement (-1..1) from which it is the stamp, where `limits` says nothing else
CLOSE = 0.15  # agreement below the limit up to which a card is also compared in the other height
FIGURES = ("Pikachu",)  # also printed on cards whose art lies on its side


@dataclass(frozen=True)
class Stamp:
    name: str
    x: float  # left, top, width, height as shares of the card
    y: float
    w: float
    h: float
    mask: np.ndarray  # 0/1, finer than the picture, stretched over the box
    score: float


def edge_map(img: np.ndarray) -> np.ndarray:
    """Strength of the strongest edge of the three colours, 0..STRONG."""
    soft = cv2.GaussianBlur(img, (0, 0), 0.7).astype(np.float32)
    out = np.zeros(img.shape[:2], np.float32)
    for d in ((1, 0), (0, 1)):
        b, g, r = cv2.split(np.abs(cv2.Sobel(soft, cv2.CV_32F, *d, ksize=3, scale=1 / 4)))
        out = cv2.max(out, cv2.max(cv2.max(b, g), r))
    return np.minimum(out, STRONG)


@cache
def known() -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Name, edge map (0 = not compared) and mask of every stamp, the figures also turned to both sides."""
    data = np.load(Path(__file__).with_name("stamps.npz"))
    out = []
    for i, name in enumerate(data["names"]):
        edges, mask = data[f"edges{i}"].astype(np.float32), data[f"mask{i}"]
        for turn in (0, 1, 3) if name in FIGURES else (0,):
            out.append((str(name), np.rot90(edges, turn).copy(), np.rot90(mask, turn).copy()))
    return out


@cache
def limits() -> dict[str, float]:
    """From which agreement each stamp counts. Thin letters without a plate agree less than a badge, but so do all other cards."""
    data = np.load(Path(__file__).with_name("stamps.npz"))
    return {str(name): float(sure) for name, sure in zip(data["names"], data["sure"])}


def agreement(edges: np.ndarray, stamp: np.ndarray) -> np.ndarray:
    """Correlation (-1..1) of the stamp's edge map with every place, only where it is not 0."""
    m = (stamp > 0).astype(np.float32)
    n = float(m.sum())
    centred = (stamp - float((stamp * m).sum()) / n) * m

    def total(a: np.ndarray, kernel: np.ndarray) -> np.ndarray:
        return cv2.matchTemplate(a, kernel, cv2.TM_CCORR)
    variance = total(edges * edges, m) - total(edges, m) ** 2 / n
    return total(edges, centred) / np.sqrt(np.maximum(variance, n * PLAIN) * float((centred * centred).sum()))


def views(card: np.ndarray) -> list[np.ndarray]:
    """Edges of the card as it is, and at HEIGHT if it has another shape: the thin letters of some stamps agree clearly less if they are 1.5 % too tall."""
    heights = dict.fromkeys((round(card.shape[0] * WIDTH / card.shape[1]), HEIGHT))
    how = cv2.INTER_AREA if card.shape[1] > WIDTH else cv2.INTER_CUBIC
    return [edge_map(cv2.resize(card, (WIDTH, h), interpolation=how)) for h in heights]


def best(seen: list[np.ndarray], stamp: np.ndarray, sure: float) -> tuple[float, float, float, int]:
    """(agreement, left and top as shares of the card, height of the view) where the stamp agrees best. The second view only if the first is not far below `sure`."""
    out = (-1.0, 0.0, 0.0, HEIGHT)
    for edges in seen:
        height, width = edges.shape
        if stamp.shape[0] <= height and stamp.shape[1] <= width:
            _, score, _, (x, y) = cv2.minMaxLoc(agreement(edges, stamp))
            out = max(out, (float(score), x / width, y / height, height))
        if out[0] < sure - CLOSE:
            break
    return out


def find(card: np.ndarray, sure: float | None = None) -> list[Stamp]:
    """The known stamps on a flat card, the surest first, none on top of another. `sure`: one limit for all instead of `limits`."""
    seen = views(card)
    found = []
    for name, stamp, mask in known():
        limit = limits()[name] if sure is None else sure
        score, x, y, height = best(seen, stamp, limit)
        if score >= limit:
            found.append(Stamp(name, x, y, stamp.shape[1] / WIDTH, stamp.shape[0] / height, mask, score))
    out: list[Stamp] = []
    for s in sorted(found, key=lambda s: -s.score):
        if all(s.x >= o.x + o.w or o.x >= s.x + s.w or s.y >= o.y + o.h or o.y >= s.y + s.h for o in out):
            out.append(s)
    return out


def draw(stamps: list[Stamp], shape: tuple[int, int], window: tuple[float, float, float, float]) -> np.ndarray:
    """Mask (0/1) of the stamps in a picture of `shape` (height, width) that shows `window` of the card."""
    h, w = shape
    x0, y0, x1, y1 = window
    sx, sy = w / (x1 - x0), h / (y1 - y0)
    out = np.zeros(shape, np.uint8)
    for s in stamps:
        mh, mw = s.mask.shape
        m = np.array([[s.w * sx / mw, 0, (s.x - x0) * sx], [0, s.h * sy / mh, (s.y - y0) * sy]], np.float32)
        big = cv2.warpAffine(s.mask * 255, m, (w, h), flags=cv2.INTER_LINEAR)
        out |= (cv2.GaussianBlur(big, (0, 0), max(0.5, m[0, 0])) > 127).astype(np.uint8)  # rounds the pixel steps
    return out
