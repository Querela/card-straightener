"""Run Mirage on images and cache its raw JSON, one file per image, in out/mirage/raw/<config>/.

  lab/mirage-eval/run.sh lab/mirage-eval/infer.py --config objects examples/*.jpg
  ... --shard 0/2 --threads 6   # split over processes

Configs: `full` (the defaults: every section), `objects` (objects only, low confidence, polygons:
as many region proposals as the model gives), `text` (the text section only).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cactus

CONFIGS = {
    "full": {},
    "objects": {"sections": ["objects"], "conf": 0.05, "max_objects": 60, "mask_format": "polygons"},
    "text": {"sections": ["text"]},
}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("images", nargs="+", type=Path)
p.add_argument("--config", choices=CONFIGS, default="objects")
p.add_argument("--out", type=Path, default=Path("out/mirage/raw"))
p.add_argument("--shard", default="0/1")
p.add_argument("--threads", type=int, default=0)
a = p.parse_args()
k, n = map(int, a.shard.split("/"))
cactus.set_threads(a.threads)
model = cactus.Mirage()
out = a.out / a.config
out.mkdir(parents=True, exist_ok=True)
for path in sorted(a.images)[k::n]:
    dst = out / f"{path.name}.json"
    if dst.exists():
        continue
    t = time.perf_counter()
    try:
        r = model.describe(path, **CONFIGS[a.config])
    except Exception as e:  # recorded, not hidden: the analysis reports it
        r = {"error": f"{type(e).__name__}: {e}"}
    r["_seconds"] = round(time.perf_counter() - t, 3)
    dst.write_text(json.dumps(r, ensure_ascii=False))
    print(path.name, r["_seconds"], r.get("error", len(r.get("objects", []))), flush=True)
