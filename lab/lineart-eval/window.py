"""Art window of all flat example cards: long axis-parallel edges in the zones where windows end.

  uv run lab/lineart-eval/window.py   ->  out/lineart-eval/window.jpg (green: window found, grey: full art, with the scores)
"""

from __future__ import annotations

from itertools import product

import cv2
import numpy as np
from common import OUT, ROOT, sheet

from card_straightener.imageio import load_image

W, H = 500, 698
ZONES = {"top": (0.075, 0.175), "bottom": (0.40, 0.60), "left": (0.03, 0.13), "right": (0.87, 0.97)}  # shares of the card


PIECES = 12


def find_window(bgr: np.ndarray, strength: float = 10.0) -> tuple[tuple[int, int, int, int], dict[str, float]]:
    """The best rectangle and the support of its sides (0..1).

    A side is cut into 12 pieces. A piece counts if the mean *signed* step across it is strong: a frame
    line goes from dark to light (or back) all along, while the steps of text and texture cancel out.
    """
    img = cv2.GaussianBlur(cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA), (0, 0), 0.8).astype(np.float32)
    cum = {"y": np.cumsum(np.pad(cv2.Sobel(img, cv2.CV_32F, 0, 1) / 4, ((0, 0), (1, 0), (0, 0))), axis=1),
           "x": np.cumsum(np.pad(cv2.Sobel(img, cv2.CV_32F, 1, 0) / 4, ((1, 0), (0, 0), (0, 0))), axis=0)}

    def support(axis: str, at: np.ndarray, a: int, b: int) -> np.ndarray:
        """Support of the rows (axis y) or columns (axis x) `at` between a and b, allowing 1 px of drift."""
        cuts = np.linspace(a, b, PIECES + 1).round().astype(int)
        c = cum[axis] if axis == "y" else cum[axis].transpose(1, 0, 2)
        size = c.shape[0]
        steps = np.stack([np.diff(c[np.clip(at + d, 0, size - 1)][:, cuts], axis=1) / np.diff(cuts)[None, :, None] for d in (-1, 0, 1)])
        return (np.abs(steps).max(axis=(0, 3)) > strength).mean(1)

    def peaks(name: str, axis: str, a: int, b: int, n: int = 6) -> list[int]:
        size = H if axis == "y" else W
        at = np.arange(round(ZONES[name][0] * size), round(ZONES[name][1] * size))
        kept: list[int] = []
        for i in np.argsort(-support(axis, at, a, b), kind="stable"):
            if all(abs(at[i] - k) > 3 for k in kept):
                kept.append(int(at[i]))
        return kept[:n]

    ys = [peaks(k, "y", round(0.14 * W), round(0.86 * W)) for k in ("top", "bottom")]
    xs = [peaks(k, "x", round(0.2 * H), round(0.4 * H)) for k in ("left", "right")]
    best, score, parts = (0, 0, W, H), -1.0, {}
    for y0, y1, x0, x1 in product(*ys, *xs):
        s = {"top": support("y", np.array([y0]), x0 + 4, x1 - 4)[0], "bottom": support("y", np.array([y1]), x0 + 4, x1 - 4)[0],
             "left": support("x", np.array([x0]), y0 + 4, y1 - 4)[0], "right": support("x", np.array([x1]), y0 + 4, y1 - 4)[0]}
        v = sum(s.values()) / 4 + 0.5 * min(s.values()) + 0.15 * (1 - min(1.0, abs(x0 - (W - x1)) / (0.05 * W)))
        if v > score:
            best, score, parts = (x0, y0, x1, y1), v, s
    return best, parts


if __name__ == "__main__":
    tiles = []
    for f in sorted(ROOT.glob("examples/*EN_*.png")):
        if f.name.startswith("lineart"):
            continue
        bgr = load_image(f).bgr
        (x0, y0, x1, y1), s = find_window(bgr)
        ok = min(s.values()) >= 0.5 and sum(s.values()) / 4 >= 0.7
        img = cv2.resize(bgr, (W, H), interpolation=cv2.INTER_AREA)
        cv2.rectangle(img, (x0, y0), (x1, y1), (0, 220, 0) if ok else (150, 150, 150), 4)
        text = " ".join(f"{v:.2f}" for v in s.values())
        print(f"{f.stem:24} {'window' if ok else 'full  '} t/b/l/r {text}  {x0 / W:.3f} {y0 / H:.3f} {x1 / W:.3f} {y1 / H:.3f}")
        tiles.append((f"{f.stem} {text}", img))
    sheet([tiles[i:i + 9] for i in range(0, len(tiles), 9)], OUT / "window.jpg", 300)
