"""image26 (black border on a dark background: the inner frame wins, `--depth` fixes it): do Mirage's
quads or its hint fix it too?  uv run lab/mirage-eval/image26.py   (reference: data/regression.jsonl)"""

from pathlib import Path

import numpy as np

from card_straightener import pipeline as P
from card_straightener.imageio import load_image, read_jsonl
from card_straightener.picks import iou
from outline import mask_iou, pick, regions, run

path = Path("examples/image26.webp")
ref = next(np.array(r["quad"], float) for r in read_jsonl("data/regression.jsonl") if r["source"] == str(path))
opts = P.Options(dewarp="off", align="edges", classify=False)
image = load_image(path)
regs = regions(path.name, image.size)
region = pick(regs, image.size)
print("region:", region["name"], f"IoU {mask_iou(region['poly'], ref, image.size):.2f}, quad error {P.corner_error(region['quad'], ref):.1%}")
for label, extra in (("base", None), ("with Mirage quads", [o["quad"] for o in regs])):
    r = run(path, [ref], opts, extra)
    print(f"{label}: error {r['primary']:.2%}, best candidate IoU {r['recall'][0]:.2f}, winner {r['source']}")
det = P.detect(image, opts)
quads = [image.to_original(np.asarray(c.quad, float)) for c in det.candidates[:400]]
sc = np.array([c.score for c in det.candidates[:400]])
sc[0] = sc.max() * 1.0001
h = np.array([mask_iou(region["poly"], q, image.size) for q in quads])
for s in (0, 0.25, 0.5, 0.75, 1):
    i = int(np.argmax(sc * (1 - s + s * h)))
    print(f"hint s={s}: candidate #{i + 1}, error {P.corner_error(quads[i], ref):.1%}, IoU {iou(quads[i], ref):.2f}, refined "
          f"{P.corner_error(P.finish(det, i, i + 1).quad, ref):.2%}")
