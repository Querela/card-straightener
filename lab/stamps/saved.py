"""Flat cards from the pictures that the user saved by hand (wanted.md): cut out of their background and straightened, for stamps.py.

  uv run lab/stamps/saved.py   ../card-data/extra-data/stamps/<stamp>/*.jpg -> out/stamps/saved/<stamp>_<card>.png (about 1 min, 3 processes)
"""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collection"))
from common import COLLECTION, ROOT

SAVED = COLLECTION / "extra-data" / "stamps"
OUT = ROOT / "out" / "stamps" / "saved"
CUT = ROOT / "out" / "stamps" / "saved-cut"  # without the empty sides of a viewer, as input for `extract`


def cut(path: Path) -> np.ndarray:
    """The picture, without transparent sides: some were saved from a viewer, with the card in the middle."""
    img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img.ndim == 3 and img.shape[2] == 4:
        columns = np.flatnonzero((img[..., 3] > 128).mean(0) > 0.5)
        img = img[:, columns[0]:columns[-1] + 1, :3]
    return img


def main() -> None:
    CUT.mkdir(parents=True, exist_ok=True)
    files = []
    for path in sorted(p for p in SAVED.glob("*/*") if p.suffix in (".jpg", ".png")):
        files.append(CUT / f"{path.parent.name}_{path.name.replace(' ', '-').replace('.', '-')}.png")
        cv2.imwrite(str(files[-1]), cut(path))

    def extract(part: list[Path]) -> None:
        command = [sys.executable, "-m", "card_straightener", "extract", *map(str, part), "-o", str(OUT), "--official", "--width", "735", "--format", "png"]
        subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(extract, [files[i::3] for i in range(3)]))
    print(f"{len(files)} pictures -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
