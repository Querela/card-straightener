"""Cut the art out of flat card images (scans, output of card-straightener extract).

The art window comes from the layout of the card (Pokémon, Base Set to Mega Evolution). Full-art cards
and unknown layouts give the card without its border.

Examples:
  uv run card-straightener art examples/ME02_EN_42.png              # -> out/art/ME02_EN_42.png
  uv run card-straightener art examples --json > windows.jsonl      # also the windows, as shares of the card
  uv run card-straightener art examples --check                     # draw the window on the card instead
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

from card_straightener.art import FULL_ART, cut, recognise
from card_straightener.imageio import OutputNames, iter_images, load_image, save_image


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="image files or directories")
    p.add_argument("-o", "--output", type=Path, default=Path("out/art"), help="output directory (default out/art)")
    p.add_argument("--check", action="store_true", help="write the whole card with the window drawn on it")
    p.add_argument("--json", action="store_true", help="print one JSON record per image")
    args = p.parse_args()
    failures = 0
    names = OutputNames()  # a.jpg and a.png: a and a_png
    for path in iter_images(args.inputs):
        try:
            card = load_image(path).bgr
            found = recognise(card)
            window = (found and found.window) or FULL_ART
            image = cut(card, window)
            if args.check:
                h, w = card.shape[:2]
                x0, y0, x1, y1 = window
                a, b = (round(x0 * w), round(y0 * h)), (round(x1 * w) - 1, round(y1 * h) - 1)
                image = cv2.rectangle(card.copy(), a, b, (0, 255, 0), max(1, w // 400))
            out = save_image(args.output / f"{names(path)}.png", image)
        except (OSError, ValueError, cv2.error) as exc:  # the other images still run
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        kind = found.kind if found else "unknown"
        if args.json:
            print(json.dumps({"input": str(path), "output": str(out), "layout": kind, "window": [round(v, 4) for v in window],
                              "similarity": round(found.similarity, 3) if found else None}))
        else:
            print(f"wrote   {out}  {image.shape[1]}x{image.shape[0]} px, {kind}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
