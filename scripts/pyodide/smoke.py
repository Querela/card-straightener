#!/usr/bin/env python3
"""Parity of the browser's detection (Pyodide, src/web/detect/engine.js in Node) with CPython.

Needs dist/offline/ (scripts/build_offline.py) and Node. The pictures are synthetic scenes, and
with --photos also real photos (e.g. the regression set). The reference is the bridge's hint
(hints.detect_json) from CPython with the same models (onnxruntime there, onnxruntime-web here).

  uv run scripts/pyodide/smoke.py                       # 3 synthetic scenes, no models
  uv run scripts/pyodide/smoke.py --models depth,ocr    # with models
  uv run scripts/pyodide/smoke.py --regression          # the photos of data/regression.jsonl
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "python"))

from card_straightener import models  # noqa: E402
from card_straightener.hints import detect_json  # noqa: E402
from card_straightener.imageio import from_pixels, load_image, read_jsonl  # noqa: E402
from card_straightener.pipeline import Options, process_image  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402


def scenes(n: int) -> list[tuple[str, np.ndarray]]:
    from test_card_straightener import fake_card

    out = []
    for i in range(n):
        s = make_scene(fake_card(), np.random.default_rng(100 + i), (900, 1200), difficulty=0.2 + 0.2 * i)
        out.append((f"synthetic{i}", cv2.cvtColor(s.image, cv2.COLOR_BGR2RGBA)))
    return out


def photos(paths: list[Path]) -> list[tuple[str, np.ndarray]]:
    out = []
    for p in paths:
        im = load_image(p)  # EXIF orientation applied, as the browser decodes it
        rgba = cv2.cvtColor(im.bgr, cv2.COLOR_BGR2RGBA)
        if im.alpha is not None:
            rgba[..., 3] = im.alpha
        out.append((p.name, rgba))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--models", default="", help="comma-separated: depth, ocr, edges")
    ap.add_argument("--occlusion", action="store_true")
    ap.add_argument("--scenes", type=int, default=3)
    ap.add_argument("--photos", nargs="*", type=Path, default=[])
    ap.add_argument("--regression", action="store_true", help="add the photos of data/regression.jsonl")
    ap.add_argument("--tolerance", type=float, default=0.5, help="max corner difference in px")
    args = ap.parse_args()
    wanted = [m for m in args.models.split(",") if m]
    paths = list(args.photos)
    if args.regression:
        paths += [ROOT / r["source"] for r in read_jsonl(ROOT / "data" / "regression.jsonl")]
    pics = scenes(args.scenes) + photos(paths)
    with tempfile.TemporaryDirectory() as tmp:
        cases = []
        for name, rgba in pics:
            f = Path(tmp) / f"{name}.rgba"
            f.write_bytes(np.ascontiguousarray(rgba).tobytes())
            cases.append({"name": name, "file": str(f), "width": rgba.shape[1], "height": rgba.shape[0]})
        (Path(tmp) / "cases.json").write_text(json.dumps(cases))
        cmd = ["node", str(ROOT / "scripts" / "pyodide" / "smoke.mjs"), str(Path(tmp) / "cases.json"), str(Path(tmp) / "out.json"),
               "--models", ",".join(wanted)] + (["--occlusion"] if args.occlusion else [])
        subprocess.run(cmd, check=True)
        out = json.loads((Path(tmp) / "out.json").read_text())
    print(f"Pyodide start {out['init']:.2f} s, JSPI {out['jspi']}")
    # CPython reference: the same models (onnxruntime), edges only with JSPI (as in the browser)
    use_models({m for m in wanted if m != "edges" or out["jspi"]})
    bad = 0
    for (name, rgba), res in zip(pics, out["results"]):
        r = process_image(from_pixels(rgba, name=name), Options(depth="depth" in wanted, occlusion=args.occlusion,
                                                                 edge_model=args.occlusion and "edges" in wanted))
        ref = detect_json(r, None)
        hint = res["hint"]
        if "error" in hint or "error" in ref:
            ok = ("error" in hint) == ("error" in ref)
            print(f"{'ok ' if ok else 'BAD'} {name}: error {hint.get('error')} / {ref.get('error')}")
            bad += not ok
            continue
        d = float(np.abs(np.asarray(hint["quad"]) - np.asarray(ref["quad"])).max())
        codes, ref_codes = sorted(w["code"] for w in hint["warnings"]), sorted(w["code"] for w in ref["warnings"])
        ok = d <= args.tolerance and codes == ref_codes
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {name}: corners {d:.3f} px, {res['seconds']:.2f} s, layers {len(res['layers'])}, "
              f"models {hint.get('models')}" + ("" if codes == ref_codes else f", warnings {codes} vs {ref_codes}"))
    print(f"{len(pics) - bad}/{len(pics)} match CPython")
    return 1 if bad else 0


def use_models(names: set[str]) -> None:
    """CPython with exactly these models (onnxruntime), the others off."""
    import onnxruntime as ort

    sessions: dict = {}

    def run(name: str, index: int, x: np.ndarray) -> np.ndarray:
        if (name, index) not in sessions:
            sessions[(name, index)] = ort.InferenceSession(str(models.model_path(name, index)), providers=["CPUExecutionProvider"])
        s = sessions[(name, index)]
        return s.run(None, {s.get_inputs()[0].name: x})[0]

    models.set_runner(run, lambda name: name in names and models.is_installed(name))


if __name__ == "__main__":
    raise SystemExit(main())
