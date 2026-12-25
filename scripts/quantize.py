#!/usr/bin/env python3
"""Make the copies with 8-bit weights that the browser gets of large models (`ModelFile.quantized`).

  uv run --with onnx==1.24.0 --with sympy==1.14.0 scripts/quantize.py     # -> .models/lineart/isnet-anime-int8.onnx

Dynamic quantization of the convolutions, without calibration pictures, so the result depends on the
original file only. `scripts/build_offline.py` runs this when a copy is missing. Needs about 1 GB of
memory and the original (`card-straightener models figure`).
"""

from __future__ import annotations

import time

from onnxruntime.quantization import QuantType, quantize_dynamic

from card_straightener import MODELS_DIR
from card_straightener.models import MODELS


def main() -> int:
    for m in MODELS.values():
        for f in m["files"]:
            if not f.quantized or (MODELS_DIR / f.quantized).exists():
                continue
            t, dst = time.time(), MODELS_DIR / f.quantized
            tmp = dst.with_suffix(".part")
            quantize_dynamic(MODELS_DIR / f.path, tmp, weight_type=QuantType.QUInt8, per_channel=False, op_types_to_quantize=["Conv"])
            tmp.replace(dst)
            print(f"{f.quantized}: {f.size_mb:.0f} -> {dst.stat().st_size / 1e6:.0f} MB in {time.time() - t:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
