"""The parts of all cards that have icons, cached so that experiments take seconds.

  uv run lab/icons/regions.py   ->  out/icons/regions/*.npy (about 0.9 GB, 1 min)

Edge maps (`stamps.edge_map`, 0..60) of the small images, 245 x 337 px, and the colours of the top right corner.
"""

from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from card_straightener.stamps import edge_map

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import ROOT, Card, cards, load

OUT = ROOT / "out" / "icons"
FOLDER = OUT / "regions"
# name: x, y, width, height
REGIONS = {"top": (0, 0, 245, 44), "middle": (185, 128, 60, 66), "bottom": (0, 280, 245, 57)}  # contain icons.KINDS
CORNER = (185, 0, 60, 44)  # in colour (Lab)


def one(job: tuple[int, Path]) -> None:
    """Writes the row of one card into the files."""
    cv2.setNumThreads(1)
    i, path = job
    img = load(path)
    edges = edge_map(img).round().astype(np.uint8)
    for name, (x, y, w, h) in REGIONS.items():
        files[name][i] = edges[y:y + h, x:x + w]
    x, y, w, h = CORNER
    files["corner"][i] = cv2.cvtColor(img[y:y + h, x:x + w], cv2.COLOR_BGR2LAB)


def opened(mode: str) -> dict[str, np.ndarray]:
    return {name: np.load(FOLDER / f"{name}.npy", mmap_mode=mode) for name in (*REGIONS, "corner")}


def start() -> None:
    global files
    files = opened("r+")


def regions() -> tuple[list[Card], dict[str, np.ndarray]]:
    """All cards with an image, and per region the edge maps in the same order."""
    found = cards()
    uids = np.array([c.uid for c in found])
    if not (FOLDER / "uids.npy").exists() or not np.array_equal(np.load(FOLDER / "uids.npy"), uids):
        FOLDER.mkdir(parents=True, exist_ok=True)
        for name, (_, _, w, h) in REGIONS.items():
            np.lib.format.open_memmap(FOLDER / f"{name}.npy", "w+", np.uint8, (len(found), h, w)).flush()
        np.lib.format.open_memmap(FOLDER / "corner.npy", "w+", np.uint8, (len(found), CORNER[3], CORNER[2], 3)).flush()
        with ProcessPoolExecutor(3, initializer=start) as pool:
            for _ in pool.map(one, enumerate(c.low for c in found), chunksize=100):
                pass
        np.save(FOLDER / "uids.npy", uids)
    return found, opened("r")


def part(files: dict[str, np.ndarray], region: tuple[int, int, int, int]) -> np.ndarray:
    """The edge maps of a part of the card (x, y, width, height) for all cards."""
    x, y, w, h = region
    for name, (rx, ry, rw, rh) in REGIONS.items():
        if rx <= x and ry <= y and x + w <= rx + rw and y + h <= ry + rh:
            return files[name][:, y - ry:y - ry + h, x - rx:x - rx + w]
    raise ValueError(f"{region} is not cached")


if __name__ == "__main__":
    found, files = regions()
    print(len(found), "cards", {k: v.shape for k, v in files.items()})
