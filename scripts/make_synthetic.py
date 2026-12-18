#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
# ]
# ///
"""Render synthetic photos from flat card images, with ground-truth corners.

Writes <out>/<name>.jpg plus <out>/truth.jsonl ({"name", "card", "quad", "params"}). Scenes
with a card stand or finger also get <out>/<name>_occluder.png (the covered card pixels) and
an "occluder" entry naming it, the ground truth for `benchmark.py --occlusion`.

  uv run scripts/make_synthetic.py --links examples/links.jsonl -n 3 -o out/synthetic
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.imageio import iter_images, official_names  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cards", nargs="*", type=Path, help="flat card images (default: official entries of --links)")
    p.add_argument("--links", type=Path, default=Path("examples/links.jsonl"))
    p.add_argument("-n", "--per-card", type=int, default=3, help="scenes per card")
    p.add_argument("-o", "--output", type=Path, default=Path("out/synthetic"))
    p.add_argument("--seed", type=int, default=1234)
    p.add_argument("--difficulty", type=float, default=1.0, help="0 = easy, 1 = default, >1 = harder")
    p.add_argument("--size", default="1200x1600", help="scene size WxH")
    args = p.parse_args()

    if args.cards:
        cards = list(iter_images(args.cards))
    else:
        names = official_names(args.links)
        cards = sorted(args.links.parent / n for n in names if (args.links.parent / n).exists())
    if not cards:
        print("no card images found", file=sys.stderr)
        return 1
    w, h = (int(v) for v in args.size.lower().split("x"))
    rng = np.random.default_rng(args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "truth.jsonl").open("w", encoding="utf-8") as fh:
        for card_path in cards:
            card = cv2.imread(str(card_path), cv2.IMREAD_UNCHANGED)
            for i in range(args.per_card):
                scene = make_scene(card, rng, (w, h), args.difficulty)
                name = f"{card_path.stem}_{i:02d}.jpg"
                cv2.imwrite(str(args.output / name), scene.image, [cv2.IMWRITE_JPEG_QUALITY, 97])
                row = {"name": name, "card": card_path.name, "quad": np.round(scene.quad, 2).tolist(),
                       "params": scene.params}
                if scene.occluder is not None:  # ground truth of the occlusion mask (benchmark.py --occlusion)
                    row["occluder"] = f"{card_path.stem}_{i:02d}_occluder.png"
                    cv2.imwrite(str(args.output / row["occluder"]), scene.occluder)
                fh.write(json.dumps(row) + "\n")
    print(f"wrote {len(cards) * args.per_card} scenes to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
