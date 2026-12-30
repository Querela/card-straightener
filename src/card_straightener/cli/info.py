"""Tell what flat card images show (scans, output of card-straightener extract).

Art window, printed border, energy type, stage, rule mark (V, ex, GX …), portrait of the trainer, badges, stamps, the era
of the design, and where name, HP, attacks and the other texts are printed (their places, they are not read). What is
not recognised is left out. Needs no model and no connection. With --identity also which card it is (set, number and
language) and whether it may be a custom one; that needs `card-straightener models identity print` once.

Examples:
  uv run card-straightener info examples/ME02_EN_42.png        # one line per image
  uv run card-straightener info examples --json > cards.jsonl  # one JSON record per image, with places and similarities
  uv run card-straightener info scans --identity               # also which card it is
  uv run card-straightener info examples --check               # also draw what was found -> out/info/
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

from card_straightener import identity, models
from card_straightener.imageio import OutputNames, iter_images, load_image, save_image
from card_straightener.info import draw, inspect


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="image files or directories")
    p.add_argument("--json", action="store_true", help="print one JSON record per image")
    p.add_argument("--check", action="store_true", help="write the card with the found places drawn on it")
    p.add_argument("-o", "--output", type=Path, default=Path("out/info"), help="directory for --check (default out/info)")
    p.add_argument("--identity", action="store_true", help="also tell which card it is (needs the models identity and print)")
    args = p.parse_args()
    if args.identity and not identity.available():
        p.error("--identity needs its models once: uv run card-straightener models identity print")
    failures = 0
    names = OutputNames()  # a.jpg and a.png: a and a_png
    for path in iter_images(args.inputs):
        try:
            card = load_image(path).bgr
            info, which = inspect(card), identity.identify(card) if args.identity else None
            if args.check:
                save_image(args.output / f"{names(path)}.png", draw(card, info))
        except (OSError, ValueError, cv2.error, models.ModelFailed) as exc:  # the other images still run
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        for text in info.warnings:
            print(f"warning {path}: {text}", file=sys.stderr)
        if args.json:
            print(json.dumps({"input": str(path), **info.record(), **({"identity": which.record()} if which else {})}))
        else:
            print(f"{path}: {f'{which.summary()}; ' if which else ''}{info.summary()}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
