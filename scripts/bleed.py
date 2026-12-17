#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support, dpi in the output
# ]
# ///
"""Add a print bleed to flat card images (scans, extract_card.py output).

The bleed is generated from the card: the rounded corners are squared and the image is extended
beyond the cut line, so a slightly off cut shows card instead of white stock. See docs/bleed.md.

Lengths: px, mm, in, pt or % (of the card width); fractions work (1/8in). Give 1 to 4 values in
CSS order (top right bottom left), or a preset: mpc (1/8in), 3mm. Physical units use --dpi, or
else the resolution at which the card is its real 63 mm wide; the output records that dpi.

Methods: auto (colour for plain borders, else mirror), replicate (stretch the edge pixels),
mirror (reflect the border), color (border colour: --color-mode uniform, sides or along the edge),
smear (continue the edge, softening with distance), inpaint (OpenCV Telea).

Examples:
  uv run scripts/bleed.py examples/SM8_EN_149.png                 # 1/8in, auto -> out/bleed
  uv run scripts/bleed.py out/cards --bleed 3mm --dpi 300 --method mirror
  uv run scripts/bleed.py card.png --bleed "2mm 3mm" --inset 2 --guides
  uv run scripts/bleed.py examples --grid                         # compare all methods in out/bleed/grid.jpg
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener import CARD_W_MM  # noqa: E402
from card_straightener.bleed import (  # noqa: E402
    COLOR_MODES, CORNER_MODES, DEFAULT_BLEED, METHODS, MM_PER_INCH, BleedOptions, add_bleed, draw_guides, resize_card,
)
from card_straightener.imageio import iter_images, load_image, save_image  # noqa: E402

GRID_VARIANTS = [("replicate", "along"), ("mirror", "along"), ("color", "uniform"), ("color", "along"),
                 ("smear", "along"), ("inpaint", "along"), ("auto", "along")]


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="image files or directories")
    p.add_argument("-o", "--output", type=Path, default=Path("out/bleed"), help="output directory (default out/bleed)")
    p.add_argument("--bleed", default=DEFAULT_BLEED, help=f"1-4 lengths or a preset (default {DEFAULT_BLEED})")
    p.add_argument("--method", choices=METHODS, default="auto", help="how the bleed is generated (default auto)")
    p.add_argument("--color-mode", choices=COLOR_MODES, default="along",
                   help="for color: one colour, one per side, or following the edge (default along)")
    p.add_argument("--inset", type=int, default=0, help="px of the card edge to regenerate (white scan edge, cut line)")
    p.add_argument("--band", type=int, default=None, help="px of border sampled for colours (default 2%% of the width)")
    p.add_argument("--corners", choices=CORNER_MODES, default="auto",
                   help="what to square: transparent pixels (alpha), the standard rounded shape (round), "
                        "nothing (none); auto: alpha if the image has transparency, else round")
    size = p.add_mutually_exclusive_group()
    size.add_argument("--dpi", type=float, default=None, help="resample the card to its 63 mm width at this dpi")
    size.add_argument("--width", type=int, default=None, help="resample the card to this width in px first")
    p.add_argument("--smear-radius", type=int, default=2, help="smear: neighbourhood radius, larger is softer")
    p.add_argument("--inpaint-radius", type=int, default=5, help="inpaint: Telea neighbourhood radius")
    p.add_argument("--format", choices=["png", "jpg"], default="png", help="output format (default png)")
    p.add_argument("--guides", action="store_true", help="also write <name>.guides.png with cut line and safe area")
    p.add_argument("--grid", action="store_true", help="write grid.jpg: one row per image, one column per method")
    p.add_argument("--json", action="store_true", help="print one JSON record per image")
    return p.parse_args()


def label(img: np.ndarray, text: str) -> np.ndarray:
    bar = np.full((24, img.shape[1], 3), 30, np.uint8)
    cv2.putText(bar, text, (4, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return np.vstack([bar, img])


def grid_row(bgr, alpha, base: BleedOptions, height: int = 360) -> np.ndarray:
    tiles = []
    for method, mode in GRID_VARIANTS:
        r = add_bleed(bgr, alpha, BleedOptions(**{**base.__dict__, "method": method, "color_mode": mode}))
        img = draw_guides(r.image, r.pad)
        scale = height / img.shape[0]
        img = cv2.resize(img, (round(img.shape[1] * scale), height), interpolation=cv2.INTER_AREA)
        name = f"{method} ({mode})" if method == "color" else method if method != "auto" else f"auto: {r.method}"
        tiles.append(label(img, name))
        tiles.append(np.full((tiles[-1].shape[0], 6, 3), 30, np.uint8))
    return np.hstack(tiles[:-1])


def main() -> int:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows, failures = [], 0
    for path in iter_images(args.inputs):
        try:
            img = load_image(path)
            bgr, alpha = img.bgr, img.alpha
            width = args.width or (round(args.dpi * CARD_W_MM / MM_PER_INCH) if args.dpi else None)
            if width:
                bgr, alpha = resize_card(bgr, alpha, width)
            opts = BleedOptions(bleed=args.bleed, method=args.method, color_mode=args.color_mode, inset=args.inset,
                                band=args.band, corners=args.corners, dpi=args.dpi,
                                smear_radius=args.smear_radius, inpaint_radius=args.inpaint_radius)
            result = add_bleed(bgr, alpha, opts)
        except (OSError, ValueError) as exc:
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        out = save_image(args.output / f"{path.stem}.{args.format}", result.image, dpi=result.dpi)
        if args.guides:
            save_image(args.output / f"{path.stem}.guides.png", draw_guides(result.image, result.pad), dpi=result.dpi)
        if args.grid:
            rows.append(grid_row(bgr, alpha, opts))
        record = {"input": str(path), "output": str(out), **result.to_json()}
        if args.json:
            print(json.dumps(record))
        else:
            w, h = record["size"]
            print(f"wrote   {out}  {w}x{h} px, bleed {result.pad} px, {record['dpi']} dpi, {result.method}")
    if rows:
        width = max(r.shape[1] for r in rows)
        rows = [np.hstack([r, np.full((r.shape[0], width - r.shape[1], 3), 30, np.uint8)]) for r in rows]
        grid = save_image(args.output / "grid.jpg", np.vstack(rows), 88)
        print(f"grid    {grid}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
