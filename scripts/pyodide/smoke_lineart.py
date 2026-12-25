#!/usr/bin/env python3
"""Parity of the line art in the browser (Pyodide and onnxruntime-web, in Node) with CPython, and its time.

Needs dist/offline/ (scripts/build_offline.py) and Node. One picture per call:

  uv run scripts/pyodide/smoke_lineart.py                                      # a synthetic card, small models
  uv run scripts/pyodide/smoke_lineart.py examples/card.png --models edges,ocr,subject,click
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

from card_straightener import MODELS_DIR, models
from card_straightener.imageio import load_image
from card_straightener.lineart import Lineart
from card_straightener.lineart.options import from_json

ROOT = Path(__file__).resolve().parents[2]

# SlimSAM has 8-bit weights, whose rounding depends on the build of onnxruntime: the same mask changed as much
# (overlap 0.92) between two optimisation levels of the native one.
LEAST_CLICK = 0.9
sys.path.insert(0, str(ROOT / "tests" / "python"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", nargs="?", type=Path)
    ap.add_argument("--models", default="edges,ocr,subject,upscale", help="comma-separated names of models.py")
    ap.add_argument("--least", type=float, default=0.97, help="share of the ink that has to agree within 2 px")
    args = ap.parse_args()
    names = [n for n in args.models.split(",") if n]
    if args.card:
        card = load_image(args.card).bgr
    else:
        from test_lineart import make_card

        card = make_card()
    options: list[dict] = [{}, {"detail_subject": 80, "colors": 10}]
    if "click" in names:
        options.append({"marks": [{"kind": "subject", "x": 0.5, "y": 0.3}]})
    if "drawing" in names:
        options.append({"drawing": 100})

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "card.rgba").write_bytes(cv2.cvtColor(card, cv2.COLOR_BGR2RGBA).tobytes())
        (d / "case.json").write_text(json.dumps({"file": str(d / "card.rgba"), "width": card.shape[1], "height": card.shape[0], "models": names, "options": options}))
        subprocess.run(["node", str(ROOT / "scripts" / "pyodide" / "smoke_lineart.mjs"), str(d / "case.json"), tmp], check=True)
        out = json.loads((d / "out.json").read_text())
        ink: list[np.ndarray] = []
        masks: list[np.ndarray | None] = []
        for i, r in enumerate(out["runs"]):
            if "error" in r["info"]:
                sys.exit(f"run {i}: {r['info']['error']}")
            w, h = r["info"]["size"]
            ink.append(np.fromfile(d / f"{i}.rgba", np.uint8).reshape(h, w, 4)[..., 3] > 127)
            f = d / f"{i}.subject.rgba"
            masks.append(np.fromfile(f, np.uint8).reshape(h // 2, w // 2, 4)[..., 3] == 0 if f.exists() else None)

    # The reference: onnxruntime with the same models, the 8-bit copies included.
    models.set_runner(native, lambda name: name in names)
    ref_card, near, bad = Lineart(card), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), 0
    for i, (r, got) in enumerate(zip(out["runs"], ink)):
        result = ref_card.run(from_json(options[i]), colors=i > 0)
        ref, mask, mine = result.image < 128, masks[i], result.subject
        overlap = "" if mask is None or mine is None else f", subject overlap {(mask & (mine > 0)).sum() / (mask | (mine > 0)).sum():.3f}"
        share = min(1.0 if not a.any() else (cv2.dilate(b.astype(np.uint8), near)[a] > 0).mean() for a, b in ((got, ref), (ref, got)))
        ok = share >= (LEAST_CLICK if "marks" in options[i] else args.least) and not r["info"]["failed"]
        bad += not ok
        ran = ", ".join(f"{m['model']} {m['seconds']:.1f} s" for m in r["ran"])
        print(f"{'ok ' if ok else 'BAD'} run {i}: {100 * share:.1f} % of the ink agrees{overlap}, {r['info']['seconds']:.1f} s ({ran or 'no model'}){r['info']['failed'] or ''}")
    if out["superseded"] != [True, False]:
        bad += 1
        print("BAD a newer call did not replace the older one")
    print(f"peak memory {out['gb']:.1f} GB")
    return 1 if bad else 0


def native(name: str, index: int, x: np.ndarray | dict[str, np.ndarray]) -> list[np.ndarray]:
    import onnxruntime as ort

    f = models.MODELS[name]["files"][index]
    s = ort.InferenceSession(str(MODELS_DIR / (f.quantized or f.path)), providers=["CPUExecutionProvider"])
    return s.run(None, x if isinstance(x, dict) else {s.get_inputs()[0].name: x})


if __name__ == "__main__":
    raise SystemExit(main())
