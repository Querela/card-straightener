"""How the limits for fringes and specks should grow with the size of a scan (plan 49, phase 4).

Each card at two or more sizes, so the same shapes are compared; the rules are no growth, growth with the square root of the
width, and in full proportion. The page's own code makes the masks (fringes.mjs). Needs Node, the example pictures, and
examples_miror/straight (cards straightened from photos).

    uv run python lab/lineart-eval/fringes.py            # table, and contact sheets in out/lineart-eval/fringes/
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import put_text
from card_straightener.imageio import load_image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "out" / "lineart-eval" / "fringes"
SMALL = 245
SPECK = 0.00014
LARGE = ["examples/2M6P_Classic_EN_6-2x.png", "examples/2M6P_Classic_EN_21-2x.png", "examples/2M6P_EN_151-2x.png", "examples_miror/straight/gym2-97-official.png", "examples_miror/straight/sv2-250-official.png"]  # the last two from photos, 750 px
SCANS = ["examples/SM9_EN_53.png", "examples/SM8_EN_206.png"]
RULES = {"none": lambda w: 2, "root": lambda w: max(2, round(2 * (w / SMALL) ** 0.5)), "full": lambda w: max(2, round(2 * w / SMALL))}
SHOWN = 4  # main colours per card on a contact sheet


def versions() -> dict[str, np.ndarray]:
    """BGRA. Large scans also reduced; small ones also enlarged, and with strong compression."""
    def sized(img: np.ndarray, w: int) -> np.ndarray:
        return cv2.resize(img, (w, round(img.shape[0] * w / img.shape[1])), interpolation=cv2.INTER_AREA if w < img.shape[1] else cv2.INTER_CUBIC)
    out = {}
    for file in LARGE + SCANS:
        img, name = load_image(ROOT / file).bgr, Path(file).stem
        out[f"{name}@{img.shape[1]}"] = img
        if file in LARGE:
            out[f"{name}@{SMALL}"] = sized(img, SMALL)
            if file == LARGE[-1]:
                out[f"{name}@1500"] = sized(img, 1500)
        else:
            out[f"{name}@734"] = sized(img, 734)
            out[f"{name}@{img.shape[1]}jpg"] = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 35])[1], cv2.IMREAD_COLOR)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cards = versions()
    with tempfile.TemporaryDirectory() as tmp:
        items = []
        for name, img in cards.items():
            h, w = img.shape[:2]
            Path(tmp, f"{name}.rgba").write_bytes(cv2.cvtColor(img, cv2.COLOR_BGR2RGBA).tobytes())
            items.append({"name": name, "width": w, "height": h, "rules": [{"thick": r(w), "least": round(SPECK * w * h)} for r in RULES.values()]})
        Path(tmp, "list.json").write_text(json.dumps(items))
        subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), tmp], check=True)
        found = json.loads(Path(tmp, "found.json").read_text())

        print(f"{'picture':34} thick (none root full)   left out of the card, all main colours: none  root  full     ms: count, mask")
        for item, f in zip(items, found):
            left = [sum(m["share"] - m["kept"][r] for m in f["main"]) for r in range(len(RULES))]
            print(f"{item['name']:34} {' '.join(str(r['thick']) for r in item['rules']):10} {'  '.join(f'{100 * v:5.1f} %' for v in left)}   {f['ms'][0]:.0f}, {f['ms'][1]:.0f}")

            # card | per main colour a row: all of its pixels are what the three rules kept
            img, wide = cards[item["name"]], 380
            tall = round(wide * item["height"] / item["width"])
            rows = []
            for k, m in list(enumerate(f["main"]))[:SHOWN]:
                cells = []
                for r, rule in enumerate(RULES):
                    mask = np.frombuffer(Path(tmp, f"{item['name']}-{k}-{r}.mask").read_bytes(), np.uint8).reshape(item["height"], item["width"])
                    cell = np.where(mask[..., None] > 0, img, (img * 0.12).astype(np.uint8))
                    cell = cv2.resize(cell, (wide, tall), interpolation=cv2.INTER_NEAREST if item["width"] < wide else cv2.INTER_AREA)
                    put_text(cell, f"{rule}: {item['rules'][r]['thick']} px, {100 * m['kept'][r]:.1f} of {100 * m['share']:.1f} %", (8, 24), scale=0.6)
                    cells.append(cell)
                rows.append(np.hstack(cells))
            cv2.imwrite(str(OUT / f"{item['name']}.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    main()
