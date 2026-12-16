#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "beautifulsoup4>=4.12",
#   "requests>=2.32",
# ]
# ///

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from card_straightener.sources import (  # noqa: E402
    download_image,
    ebay_asset_key,
    fetch_listing_images,
    read_listing_or_jsonl,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Discover and download eBay product images from listing URLs."
    )
    parser.add_argument("input", help="eBay listing URL or JSONL file")
    parser.add_argument("-o", "--output", type=Path, default=Path("out/images"))
    parser.add_argument("--download", action="store_true", help="Download discovered images")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--json", action="store_true", help="Print JSONL manifest records")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []

    try:
        listings = read_listing_or_jsonl(args.input)
    except Exception as exc:
        print(f"Could not read input: {exc}", file=sys.stderr)
        return 2

    for listing_url, requested_name in listings:
        try:
            image_urls = fetch_listing_images(listing_url, timeout=args.timeout)
        except Exception as exc:
            print(f"ERROR: {listing_url}: {exc}", file=sys.stderr)
            continue

        for index, image_url in enumerate(image_urls):
            asset_key = ebay_asset_key(image_url)
            direct_reference = bool(requested_name) and image_url == listing_url
            if direct_reference:
                filename = requested_name
            elif requested_name:
                stem = Path(requested_name).stem
                filename = f"{stem}-{index + 1}.jpg"
            else:
                stem = f"{asset_key or 'ebay'}"
                filename = f"{stem}-{index + 1}.jpg"
            target = args.output / filename
            downloaded = False

            if args.download:
                try:
                    download_image(image_url, target, timeout=args.timeout)
                    downloaded = True
                except Exception as exc:
                    print(f"ERROR: {image_url}: {exc}", file=sys.stderr)

            record = {
                "listing": listing_url,
                "name": requested_name,
                "image": image_url,
                "asset": asset_key,
                "output": str(target) if downloaded else None,
            }
            records.append(record)
            if args.json:
                print(json.dumps(record, ensure_ascii=False))
            else:
                print(image_url)

    manifest = args.output / "manifest.jsonl"
    with manifest.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
