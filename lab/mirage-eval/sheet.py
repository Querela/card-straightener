"""Contact sheet: Mirage's best region for the card (yellow), its picked region (red) and the
reference outline (green).  uv run lab/mirage-eval/sheet.py  ->  out/mirage/masks.jpg"""

import json
from pathlib import Path

import cv2
import numpy as np

from card_straightener.debug import put_text
from card_straightener.imageio import load_image, read_jsonl
from outline import mask_iou, pick, regions

refs: dict[str, list] = {}
for r in read_jsonl("data/annotations.jsonl"):
    refs.setdefault(r["path"], []).append(np.array(r["quad"], float))
extra = []
for r in read_jsonl("data/regression.jsonl"):  # confirmed outlines of photos without annotation
    if r["source"] not in refs:
        refs[r["source"]] = [np.array(r["quad"], float)]
        extra.append(r["source"])
tiles, stats = [], {}
for rel, quads in refs.items():
    im = load_image(rel)
    regs = regions(Path(rel).name, im.size)
    best = [max(regs, key=lambda o, q=q: mask_iou(o["poly"], q, im.size), default=None) for q in quads]
    p = pick(regs, im.size)
    if rel in extra:
        stats[Path(rel).name] = (round(mask_iou(best[0]["poly"], quads[0], im.size), 2), best[0]["name"],
                                 round(mask_iou(p["poly"], quads[0], im.size), 2) if p else None)
    if Path(rel).stem not in ("foto01", "foto03", "foto10", "image07", "image14", "image15", "image04", "image26"):
        continue
    s = 460 / max(im.size)
    img = cv2.resize(im.bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    draw = lambda q, c, t: cv2.polylines(img, [np.round(q * s).astype(np.int32)], True, c, t, cv2.LINE_AA)  # noqa: E731,B023
    if p:
        draw(p["poly"], (0, 0, 255), 3)
    for q, b in zip(quads, best):
        draw(q, (0, 200, 0), 2)
        if b:
            draw(b["poly"], (0, 230, 255), 1)
    put_text(img, f"{Path(rel).stem}: {', '.join(b['name'] for b in best if b)}"[:44], (6, 16), (255, 255, 255), 0.45)
    tiles.append(cv2.copyMakeBorder(img, 0, 460 - img.shape[0], 0, 460 - img.shape[1], cv2.BORDER_CONSTANT))
cv2.imwrite("out/mirage/masks.jpg", np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:8])]))
print("photos with a confirmed outline but no annotation (best IoU, name, IoU of the picked region):")
print(json.dumps(stats, indent=0))
