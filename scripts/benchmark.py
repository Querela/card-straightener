#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
#   "pillow>=11.3",  # AVIF support
# ]
# ///
"""Measure corner accuracy and compare with the previous benchmark run.

Datasets: synthetic scenes (truth.jsonl from make_synthetic.py) and hand-checked real
photos (data/annotations.jsonl). The error of an image is the largest corner distance
divided by the true card diagonal. Each run is saved to data/benchmarks/ (tracked in git)
and compared image-by-image with the previous run.

  uv run scripts/make_synthetic.py -o out/synthetic
  uv run scripts/benchmark.py --synthetic out/synthetic --label "baseline"
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from card_straightener.feedback import git_commit  # noqa: E402
from card_straightener.imageio import read_jsonl  # noqa: E402
from card_straightener.pipeline import DetectionError, Options, corner_error, process  # noqa: E402

BENCH_DIR = ROOT / "data" / "benchmarks"


def items(args) -> list[tuple[str, Path, np.ndarray]]:
    out = []
    if args.synthetic:
        for row in read_jsonl(args.synthetic / "truth.jsonl"):
            out.append((f"synthetic/{row['name']}", args.synthetic / row["name"], np.array(row["quad"])))
    if args.annotations and args.annotations.exists():
        for row in read_jsonl(args.annotations):
            path = ROOT / row["path"]
            if path.exists():
                out.append((f"real/{path.name}", path, np.array(row["quad"])))
    return out


def summarize(errors: list[float]) -> dict[str, float]:
    e = np.array(errors)
    return {"n": int(len(e)), "mean": float(e.mean()), "median": float(np.median(e)),
            "ok@1%": float((e < 0.01).mean()), "ok@2%": float((e < 0.02).mean()), "ok@5%": float((e < 0.05).mean())}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--synthetic", type=Path, help="directory with truth.jsonl")
    p.add_argument("--annotations", type=Path, default=ROOT / "data" / "annotations.jsonl")
    p.add_argument("--label", default="", help="short description of the change being measured")
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--compare", type=Path, help="benchmark file to compare with (default: latest)")
    args = p.parse_args()

    todo = items(args)
    if not todo:
        print("nothing to benchmark", file=sys.stderr)
        return 1
    results = {}
    for key, path, truth in todo:
        try:
            r = process(path, Options(dewarp="off", align="edges", classify=False))
            err = corner_error(r.quad, truth)
            codes = r.analysis.codes
            t = r.timings.get("total", 0.0)
        except DetectionError:
            err, codes, t = 1.0, ["failed"], 0.0
        # Fingerprint of the ground truth: only identical test items are compared across runs.
        fp = hashlib.sha1(np.round(truth, 1).tobytes()).hexdigest()[:10]
        results[key] = {"error": round(err, 5), "warnings": codes, "time": round(t, 2), "truth": fp}
        flag = "" if err < 0.02 else "  <-- off" if err < 0.05 else "  <-- WRONG"
        print(f"{err:7.2%}  {key}{flag}")

    groups = {}
    for prefix in ("synthetic", "real"):
        errs = [v["error"] for k, v in results.items() if k.startswith(prefix)]
        if errs:
            groups[prefix] = summarize(errs)
    record = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(), "label": args.label,
              "summary": groups, "results": results}

    print()
    for name, s in groups.items():
        print(f"{name:10s} n={s['n']:3d} mean={s['mean']:.2%} median={s['median']:.2%} "
              f"ok@1%={s['ok@1%']:.0%} ok@2%={s['ok@2%']:.0%} ok@5%={s['ok@5%']:.0%}")

    previous = args.compare or (sorted(BENCH_DIR.glob("*.json"))[-1] if BENCH_DIR.exists() and any(BENCH_DIR.glob("*.json")) else None)
    if previous:
        old = json.loads(previous.read_text())
        print(f"\ncompared with {previous.name} ({old.get('label', '')}):")
        same = sum(1 for k, v in results.items() if old["results"].get(k, {}).get("truth") == v["truth"])
        print(f"  {same}/{len(results)} items have identical ground truth")
        for name, s in groups.items():
            o = old["summary"].get(name)
            if o:
                print(f"  {name:10s} mean {o['mean']:.2%} -> {s['mean']:.2%}   ok@2% {o['ok@2%']:.0%} -> {s['ok@2%']:.0%}")
        for k, v in results.items():
            ov = old["results"].get(k)
            if ov and ov.get("truth") == v["truth"] and abs(ov["error"] - v["error"]) > 0.005:
                tag = "better" if v["error"] < ov["error"] else "WORSE"
                print(f"  {tag:6s} {k}: {ov['error']:.2%} -> {v['error']:.2%}")
    if not args.no_save:
        BENCH_DIR.mkdir(parents=True, exist_ok=True)
        out = BENCH_DIR / f"{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        out.write_text(json.dumps(record, indent=1))
        print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
