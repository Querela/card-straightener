"""The official card images as 750 x 1048 PNGs and their title strips (top 150 px), input of the OCR
comparison.  uv run lab/mirage-eval/cards.py  ->  out/mirage/cards/, out/mirage/tops/"""

from pathlib import Path

import cv2

from card_straightener.imageio import load_image, official_names

for folder in ("cards", "tops"):
    Path("out/mirage", folder).mkdir(parents=True, exist_ok=True)
for name in sorted(official_names("examples/links.jsonl")):
    path = Path("examples") / name
    if path.exists():
        img = cv2.resize(load_image(path).bgr, (750, 1048), interpolation=cv2.INTER_AREA)
        cv2.imwrite(f"out/mirage/cards/{path.stem}.png", img)
        cv2.imwrite(f"out/mirage/tops/{path.stem}.png", img[:150])
