"""Download optional on-device models into the project's .models/ folder.

  uv run card-straightener models            # list models and install state
  uv run card-straightener models ocr depth  # download (checksums are verified)
  CS_DEVICE=cuda uv run card-straightener models  # also tells whether the GPU can be used (docs/online-demo.md)

Models:
  ocr    PP-OCRv4 text detection/recognition (~16 MB): title OCR + layout classification
  depth  Depth Anything V2 Small, int8 (~27 MB): depth map in the debug grid (--depth)
  finder QuadDet card finder (~5.5 MB): the cards in a photo and their corners (more outlines for the check of extract; --card-model)
  identity Which card it is (~5 MB): our own network and the list of known cards, for info --identity
  print    Number reader and language classifier (~12 MB): the exact printing, for info --identity
  edges  TEED edge detector (~0.25 MB): filters the occlusion's edge crossings (--edge-model), lines of the line art
  subject  U2-Net small (~5 MB): main object of the line art
  click    SlimSAM (~14 MB): the object at a marked point, for the line art (--mark)
  drawing  Informative Drawings, anime (~9 MB): optional line source of the line art (--drawing)
  upscale  Real-ESRGAN animevideov3 (~2.5 MB): smooth enlargement of small scans, for the line art
  figure   ISNet anime segmentation (~176 MB, 1.7 GB of memory): drawn figures, for the line art
"""

from __future__ import annotations

import argparse

from card_straightener.models import MODELS, cuda_ready, device, download, is_installed, onnxruntime_ok


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("names", nargs="*", choices=[*MODELS, "all"], help="models to download")
    p.add_argument("--force", action="store_true", help="download again even if present")
    args = p.parse_args()
    if not args.names:
        for name, info in MODELS.items():
            state = "installed" if is_installed(name) else "missing"
            print(f"{name:6s} {state:9s} {info['description']}")
        if not onnxruntime_ok():
            print("\nThey cannot run: onnxruntime is not installed")
            return 1
        print(f"\nThey run on: {'cuda, the 8-bit ones on the cpu' if device() == 'cuda' and cuda_ready() else 'cpu'}")
        return 0
    names = list(MODELS) if "all" in args.names else args.names
    for name in names:
        download(name, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
