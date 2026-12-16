#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "easyocr>=1.7",
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
# ]
# ///

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from card_straightener.ocr import extract_title_metadata  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract a Pokemon card title from a corrected card image."
    )
    parser.add_argument("input", type=Path, help="Corrected card image or directory")
    parser.add_argument("-o", "--output", type=Path, default=Path("out/metadata"))
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=PROJECT_ROOT / ".models" / "ocr",
        help="EasyOCR model directory",
    )
    parser.add_argument("--gpu", action="store_true", help="Allow EasyOCR GPU use")
    parser.add_argument("--json", action="store_true", help="Print JSON results")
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
    args.models_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, object]] = []

    try:
        from easyocr import Reader
    except ImportError as exc:
        print(
            f"EasyOCR is unavailable: {exc}. Run this script with uv; it has inline dependencies.",
            file=sys.stderr,
        )
        return 2

    reader = Reader(
        ["en"],
        gpu=args.gpu,
        model_storage_directory=str(args.models_dir),
        download_enabled=True,
    )

    failures = 0
    for source in input_images(args.input):
        try:
            record = extract_title_metadata(source, reader)
            results.append(record)
            target = args.output / f"{source.stem}.json"
            target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
            if args.json:
                print(json.dumps(record, ensure_ascii=False))
            else:
                print(f"{source.name}: {record['title']} (confidence {record['confidence']:.2f})")
        except Exception as exc:
            failures += 1
            print(f"ERROR: {source.name}: {exc}", file=sys.stderr)

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
