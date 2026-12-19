#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
#   "onnxruntime>=1.18",  # only used with --depth and --edge-model
# ]
# ///
"""Detect a Pokemon card in photos and write a flat, perspective-corrected scan.

Examples:
  uv run scripts/extract_card.py examples/s-l1600.jpg
  uv run scripts/extract_card.py examples --margin 20 --transparent --debug
  uv run scripts/extract_card.py examples/image15.jpg --occlusion --depth --debug
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.imageio import iter_images, official_names, save_image, to_jsonable  # noqa: E402
from card_straightener.pipeline import DetectionError, Options, process  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="image files or directories")
    p.add_argument("-o", "--output", type=Path, default=Path("out/cards"), help="output directory")
    p.add_argument("--width", type=int, default=750, help="card width in px; height follows 63:88 (default 750)")
    p.add_argument("--margin", type=int, default=0, help="extra px around the card (photo surroundings)")
    p.add_argument("--transparent", action="store_true", help="PNG with transparent background/margin/corners")
    p.add_argument("--ratio-tolerance", type=float, default=0.04, help="warn above this ratio deviation (0.04 = 4%%)")
    p.add_argument("--dewarp", choices=["auto", "on", "off"], default="auto", help="correct bent card edges")
    p.add_argument("--align", choices=["auto", "edges", "content"], default="auto",
                   help="level the card outline, the printed layout (misprinted/metal cards), "
                        "or auto: the layout only when it is clearly and consistently skewed")
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0, help="rotate output content clockwise")
    p.add_argument("--flat", choices=["auto", "yes", "no"], default="auto",
                   help="treat input as an already-cropped scan (auto: card ratio + transparent or filled corners)")
    p.add_argument("--links", type=Path, help="links JSONL; entries with \"official\": true are treated as flat scans")
    p.add_argument("--skip-official", action="store_true", help="skip official entries from --links entirely")
    p.add_argument("--format", choices=["auto", "png", "jpg"], default="auto", help="auto: png if transparent")
    p.add_argument("--debug", action="store_true", help="write a debug grid + analysis.json per image")
    p.add_argument("--debug-dir", type=Path, default=Path("out/debug"))
    p.add_argument("--stress", action="store_true",
                   help="add a bend-stress heat map to the debug grid (implies --debug)")
    p.add_argument("--depth", action="store_true", help="use a depth map as extra outline evidence, shown in the debug grid (needs: download_models.py depth; ~0.7 s)")
    p.add_argument("--occlusion", action="store_true",
                   help="detect what covers the card (fingers, stands): writes <name>_occlusion.png if something is found (white = covered, "
                        "aligned with the card image), an 'occluded' note and, with --debug, a grid tile and the photo mask; "
                        "better with --depth")
    p.add_argument("--edge-model", action="store_true",
                   help="occlusion (implies --occlusion): filter the edge crossings with a learned edge detector, which "
                        "also keeps small edge shapes such as a clear stand's hooks (needs: download_models.py edges; ~0.3 s)")
    p.add_argument("--json", action="store_true", help="print one JSON record per image to stdout")
    args = p.parse_args()
    args.debug = args.debug or args.stress
    args.occlusion = args.occlusion or args.edge_model
    return args


def main() -> int:
    args = parse_args()
    official = official_names(args.links) if args.links else set()
    base = Options(width=args.width, margin=args.margin, transparent=args.transparent,
                   ratio_tolerance=args.ratio_tolerance, dewarp=args.dewarp, align=args.align,
                   rotate=args.rotate // 90,
                   flat=args.flat, depth=args.depth, occlusion=args.occlusion,
                   edge_model=args.edge_model)
    rows = []
    failures = 0
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = (args.output / "manifest.jsonl").open("a", encoding="utf-8")
    for path in iter_images(args.inputs):
        if path.name in official and args.skip_official:
            continue
        opts = Options(**{**base.__dict__, "flat": "yes" if path.name in official else base.flat})
        try:
            result = process(path, opts)
        except (DetectionError, OSError, ValueError) as exc:
            failures += 1
            print(f"error   {path}: {exc}", file=sys.stderr)
            continue
        ext = ".png" if (args.format == "png" or (args.format == "auto" and args.transparent)) else ".jpg"
        out_path = save_image(args.output / f"{path.stem}{ext}", result.output)
        record = result.to_json() | {"output": str(out_path)}
        if result.occlusion is not None:
            mask_file = args.output / f"{path.stem}_occlusion.png"
            if result.occlusion.regions:
                record["occlusion_mask"] = str(save_image(mask_file, result.occlusion.card_mask))
            else:
                mask_file.unlink(missing_ok=True)  # nothing covers the card: no mask (and none left from an earlier run)
        manifest.write(json.dumps(record, default=to_jsonable) + "\n")

        for w in result.analysis.warnings:
            print(f"{w['severity']:7s} {path.name}: [{w['code']}] {w['message']}", file=sys.stderr)
        if args.debug:
            from card_straightener.debug import build_row, edge_grid_image, outline_points_image

            ddir = args.debug_dir / path.stem
            ddir.mkdir(parents=True, exist_ok=True)
            row = build_row(result, stress=args.stress)
            save_image(ddir / "grid.jpg", row, 90)
            save_image(ddir / "outline_points.jpg", outline_points_image(result), 90)
            save_image(ddir / "edge_grid.jpg", edge_grid_image(result), 90)
            if result.occlusion is not None:
                save_image(ddir / "occlusion.png", result.occlusion.photo_mask)
            (ddir / "analysis.json").write_text(json.dumps(record, indent=2, default=to_jsonable))
            rows.append(row)
        if args.json:
            print(json.dumps(record, default=to_jsonable))
        else:
            print(f"wrote   {out_path}")
    manifest.close()
    if args.debug and len(rows) > 1:
        from card_straightener.debug import stack_rows

        overview = save_image(args.debug_dir / "overview.jpg", stack_rows(rows), 85)
        print(f"debug   {overview}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
