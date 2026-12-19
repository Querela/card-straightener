#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Download optional on-device models into the project's .models/ folder.

  uv run scripts/download_models.py            # list models and install state
  uv run scripts/download_models.py ocr depth  # download (checksums are verified)

Models:
  ocr    PP-OCRv4 text detection/recognition (~16 MB): title OCR + layout classification
  depth  Depth Anything V2 Small, int8 (~27 MB): depth map in the debug grid (--depth)
  edges  TEED edge detector (~0.25 MB): filters the occlusion's edge crossings (--edge-model)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.models import MODELS, download, is_installed  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", choices=[*MODELS, "all"], help="models to download")
    p.add_argument("--force", action="store_true", help="download again even if present")
    args = p.parse_args()
    if not args.names:
        for name, info in MODELS.items():
            state = "installed" if is_installed(name) else "missing"
            print(f"{name:6s} {state:9s} {info['description']}")
        return 0
    names = list(MODELS) if "all" in args.names else args.names
    for name in names:
        download(name, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
