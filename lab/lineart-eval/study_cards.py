"""The cards of plan 49 with the steps of `lineart` done, cached, so that the trials below take seconds.
  OMP_NUM_THREADS=2 uv run lab/lineart-eval/study_cards.py   ->  out/lineart-eval/cards/*.npz
"""

from __future__ import annotations

import cv2
import numpy as np
from common import OUT
from depth_models import NAMES, art

from card_straightener.debug import titled
from card_straightener.depth import estimate_depth

CARDS = OUT / "cards"
TILE = (400, 400)


def load(name: str) -> dict[str, np.ndarray]:
    path = CARDS / f"{name}.npz"
    if not path.exists():
        r = art(name)
        CARDS.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, art=r.art, lines=r.lines, areas=r.areas, flat=r.flat, image=r.image, depth=estimate_depth(r.art).astype(np.float32),
                            planes=r.planes(), subject=np.zeros(r.art.shape[:2], np.uint8) if r.subject is None else r.subject)
    with np.load(path) as d:
        return {k: d[k] for k in d.files}


def tile(img: np.ndarray, title: str, size: tuple[int, int] = TILE) -> np.ndarray:
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    s = min(size[0] / img.shape[1], size[1] / img.shape[0])
    img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return titled(cv2.copyMakeBorder(img, 0, 0, 0, size[0] - img.shape[1] + 8, cv2.BORDER_CONSTANT, value=(40, 40, 40)), title)


def sheet(path: str, rows: list[list[np.ndarray]]) -> None:
    cv2.imwrite(str(OUT / path), np.vstack([np.hstack(r) for r in rows]), [cv2.IMWRITE_JPEG_QUALITY, 88])
    print("wrote", OUT / path)


if __name__ == "__main__":
    for n in NAMES:
        load(n)
        print(n, flush=True)
