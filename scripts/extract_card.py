#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "beautifulsoup4>=4.12",
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "onnxruntime>=1.18",
#   "pillow>=10.4",
#   "requests>=2.32",
# ]
# ///

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from card_straightener.extract import (  # noqa: E402
    load_image_with_orientation,
    save_extraction,
)
from card_straightener.extract import extract_card  # noqa: E402
from card_straightener.sources import read_reference_jsonl  # noqa: E402
from card_straightener.masking import VisualCardSegmenter  # noqa: E402
from card_straightener.debug import build_debug_grid  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Detect and perspective-correct Pokemon cards from photographs."
    )
    parser.add_argument("input", type=Path, help="Input image or directory")
    parser.add_argument("-o", "--output", type=Path, default=Path("out/cards"))
    parser.add_argument("--width", type=int, default=750, help="Card content width in pixels")
    parser.add_argument("--margin", type=int, default=0, help="Transparent/filled pixels around the card")
    parser.add_argument("--transparent", action="store_true", help="Make exterior and rounded corners transparent")
    parser.add_argument(
        "--ratio-tolerance",
        type=float,
        default=0.05,
        help="Relative deviation allowed from the 63:88 card ratio",
    )
    parser.add_argument("--corner-radius", type=int, default=None, help="Rounded corner radius in pixels")
    parser.add_argument(
        "--curved-remap",
        action="store_true",
        help="Apply experimental edge-curve remapping for visibly bent cards",
    )
    parser.add_argument(
        "--border-expand",
        type=float,
        default=0.0,
        help="Override automatic border expansion with a scale factor, for example 1.10",
    )
    parser.add_argument(
        "--mask-model",
        type=Path,
        default=None,
        help="ONNX card segmentation model, normally under .models/",
    )
    parser.add_argument(
        "--mask-mode",
        choices=("fallback", "primary"),
        default="fallback",
        help="Use the visual mask when OpenCV is weak or for every extraction",
    )
    parser.add_argument(
        "--mask-threshold",
        type=float,
        default=0.5,
        help="Card probability threshold for the visual mask",
    )
    parser.add_argument(
        "--mask-class",
        type=int,
        default=1,
        help="Output channel/index for a multi-class segmentation model",
    )
    parser.add_argument(
        "--mask-input-size",
        type=int,
        default=512,
        help="Square input size for the ONNX segmentation model",
    )
    parser.add_argument("--json", action="store_true", help="Write one JSON result line to stdout")
    parser.add_argument("--debug", action="store_true", help="Write detected quad overlays")
    parser.add_argument(
        "--debug-grid",
        action="store_true",
        help="Write edge, Hough, hull, mask, lighting, and quality panels",
    )
    parser.add_argument(
        "--debug-dir",
        type=Path,
        default=PROJECT_ROOT / "out" / "debug",
        help="Directory for debug-grid and analysis.json outputs",
    )
    parser.add_argument(
        "--reference-jsonl",
        type=Path,
        default=PROJECT_ROOT / "examples" / "links.jsonl",
        help="JSONL file used to identify official flat-card reference images",
    )
    return parser.parse_args()


def input_images(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        suffixes = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
        return sorted(item for item in path.iterdir() if item.suffix.lower() in suffixes)
    raise FileNotFoundError(f"Input does not exist: {path}")


def main() -> int:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, object]] = []
    failures: list[dict[str, str]] = []
    official_names: set[str] = set()
    if args.reference_jsonl.is_file():
        official_names = {
            str(item["name"])
            for item in read_reference_jsonl(args.reference_jsonl)
            if item.get("official") is True and item.get("name")
        }
    mask_segmenter = None
    if args.mask_model is not None:
        try:
            mask_segmenter = VisualCardSegmenter(
                args.mask_model,
                PROJECT_ROOT,
                threshold=args.mask_threshold,
                mask_class=args.mask_class,
                input_size=args.mask_input_size,
            )
        except (RuntimeError, ValueError, FileNotFoundError) as exc:
            if args.mask_mode == "primary":
                print(f"ERROR: visual mask model could not be loaded: {exc}", file=sys.stderr)
                return 2
            print(
                f"WARNING: visual mask model could not be loaded; "
                f"continuing with OpenCV: {exc}",
                file=sys.stderr,
            )

    for source in input_images(args.input):
        try:
            official = source.name in official_names
            if official and args.margin == 0 and not args.transparent:
                image = load_image_with_orientation(source)
                target = args.output / f"{source.stem}-card{source.suffix.lower()}"
                shutil.copy2(source, target)
                record: dict[str, object] = {
                    "source": str(source),
                    "output": str(target),
                    "official": True,
                    "preserved": True,
                    "source_size": [int(image.shape[1]), int(image.shape[0])],
                    "output_size": [int(image.shape[1]), int(image.shape[0])],
                    "card_size": [int(image.shape[1]), int(image.shape[0])],
                    "margin": 0,
                    "ratio": float(image.shape[1] / image.shape[0]),
                    "ratio_deviation": 0.0,
                    "ratio_warning": False,
                    "curved": False,
                    "confidence": 1.0,
                }
                manifest.append(record)
                print(str(target))
                continue

            image = load_image_with_orientation(source)
            extracted, result = extract_card(
                image,
                width=args.width,
                margin=args.margin,
                transparent=args.transparent,
                ratio_tolerance=args.ratio_tolerance,
                corner_radius=args.corner_radius,
                curved_remap=args.curved_remap,
                border_expand=args.border_expand,
                mask_segmenter=mask_segmenter,
                mask_mode=args.mask_mode,
            )
            suffix = (
                ".png"
                if args.transparent
                else source.suffix.lower()
                if source.suffix.lower() in {".png", ".webp", ".bmp", ".tif", ".tiff"}
                else ".jpg"
            )
            target = args.output / f"{source.stem}-card{suffix}"
            save_extraction(extracted, target)
            debug_result: dict[str, object] | None = None
            if args.debug_grid:
                try:
                    debug_result = build_debug_grid(
                        source,
                        image,
                        extracted,
                        result,
                        args.debug_dir / source.stem,
                        mask_segmenter=mask_segmenter,
                    )
                except Exception as exc:
                    print(
                        f"WARNING: debug grid failed for {source.name}: {exc}",
                        file=sys.stderr,
                    )

            record: dict[str, object] = {
                "source": str(source),
                "output": str(target),
                "official": official,
                **json.loads(result.to_json()),
            }
            if debug_result is not None:
                record["debug"] = {
                    "grid": str(debug_result["grid"]),
                    "analysis": str((args.debug_dir / source.stem / "analysis.json").resolve()),
                }
            manifest.append(record)
            print(str(target))

            if result.ratio_warning:
                print(
                    f"WARNING: {source.name} ratio {result.ratio:.4f} differs by "
                    f"{result.ratio_deviation:.1%} from 63:88",
                    file=sys.stderr,
                )
            if result.mask_error:
                print(
                    f"WARNING: visual mask fallback failed for {source.name}: {result.mask_error}",
                    file=sys.stderr,
                )

            if args.debug:
                import cv2

                overlay = image.copy()
                quad = [tuple(map(int, point)) for point in result.quad]
                cv2.polylines(
                    overlay,
                    [np.asarray(quad, dtype=np.int32)],
                    True,
                    (0, 255, 0),
                    4,
                )
                cv2.imwrite(str(args.output / f"{source.stem}-quad.jpg"), overlay)
        except Exception as exc:
            failure = {"source": str(source), "error": str(exc)}
            failures.append(failure)
            print(f"ERROR: {source.name}: {exc}", file=sys.stderr)

    manifest_path = args.output / "manifest.jsonl"
    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in manifest:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    if args.json:
        for record in manifest:
            print(json.dumps(record, ensure_ascii=False))
    if failures:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
