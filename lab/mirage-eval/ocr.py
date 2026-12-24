"""Mirage's text reader against PP-OCR (RapidOCR, as in `card-straightener title`) on 21 official
card images (750 x 1048): is the card's name, HP and collector number in the text it reads?

  uv run --extra ocr lab/mirage-eval/ocr.py --shard 0/3   # PP-OCR, cached in out/mirage/ppocr/
  uv run --extra ocr lab/mirage-eval/ocr.py               # the table (reads what is missing)

Mirage read each full card (out/mirage/raw_cards/text) and its title strip, the top 150 px
(out/mirage/raw/text); PP-OCR the same two images. The truth was read from the images by eye.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import cv2
import onnxruntime as ort

from card_straightener.ocr import make_engine, read_words

M, GM = "Mimikyu", "Gengar&Mimikyu"
TRUTH = {  # name, HP, number
    "2M6P_Classic_EN_12-2x": ("Raikou", "110", "050/185"), "2M6P_Classic_EN_29-2x": ("Lugia", "80", "149/147"),
    "2M6P_Classic_EN_3-2x": ("Metagross", "100", "11/113"), "2M6P_Classic_EN_6-2x": ("Dark Tyranitar", "120", "19/109"),
    "2M6P_EN_151-2x": ("Mewtwo", "230", "151/128"), "EX6_EN_63": ("Gastly", "50", "63/112"),
    "HGSS4_EN_63": ("Gastly", "50", "63/102"), "ME02_EN_42": (M, "70", "042/094"), "SM8_EN_149": (M, "170", "149/214"),
    "SM8_EN_206": (M, "170", "206/214"), "SM8_EN_226": (M, "170", "226/214"), "SM9_EN_164": (GM, "240", "164/181"),
    "SM9_EN_186": (GM, "240", "186/181"), "SM9_EN_53": (GM, "240", "53/181"), "SMP_EN_SM29": (M, "70", "SM29"),
    "SVP_EN_4": (M, "190", "004"), "SVP_EN_75": (M, "70", "075"), "SWSH5_EN_62": (M, "160", "062/163"),
    "SWSH9_EN_68": (M, "160", "068/172"), "SWSH9_EN_69": (M, "300", "069/172"), "SWSH9_EN_TG17": (M, "300", "TG17/TG30"),
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9/&]", "", s.lower())


def mirage(path: Path) -> list[str]:
    r = json.loads(path.read_text())
    assert "error" not in r, (path, r)
    return [t["string"] for t in r.get("text", [])]


_engine = []


def ppocr(folder: str, stem: str) -> dict:
    dst = Path(f"out/mirage/ppocr/{folder}-{stem}.json")
    if not dst.exists():
        if not _engine:
            # 4 threads per process: by default every onnxruntime session takes all cores
            session = ort.SessionOptions.__init__

            def capped(self, *args, **kw):
                session(self, *args, **kw)
                self.intra_op_num_threads = 4
            ort.SessionOptions.__init__ = capped
            _engine.append(make_engine())
        img = cv2.imread(f"out/mirage/{folder}/{stem}.png")
        t = time.perf_counter()
        texts = [w.text for w in read_words(_engine[0], img)]
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps({"texts": texts, "seconds": time.perf_counter() - t}))
    return json.loads(dst.read_text())


if "--shard" in sys.argv:
    k, n = map(int, sys.argv[sys.argv.index("--shard") + 1].split("/"))
    for stem in list(TRUTH)[k::n]:
        ppocr("cards", stem)
        ppocr("tops", stem)
    sys.exit()

hits: dict[str, list[int]] = {}
misses = []
for stem, truth in TRUTH.items():
    read = {"Mirage, card": mirage(Path(f"out/mirage/raw_cards/text/{stem}.png.json")),
            "Mirage, title strip": mirage(Path(f"out/mirage/raw/text/{stem}.png.json"))}
    for kind, folder in (("card", "cards"), ("title strip", "tops")):
        r = ppocr(folder, stem)
        read[f"PP-OCR, {kind}"] = r["texts"]
    for who, texts in read.items():
        joined = [norm(t) for t in texts]
        name, hp, number = truth
        ok = [any(norm(name) in t for t in joined),
              any(re.search(rf"(?<!\d){hp}(?!\d)", t) for t in texts), any(norm(number) in t for t in joined)]
        hits.setdefault(who, [0, 0, 0])
        hits[who] = [a + b for a, b in zip(hits[who], ok)]
        if who == "Mirage, card":
            misses.append(f"  {stem}: name/HP/number {ok} {texts[:7]}")
n = len(TRUTH)
print(f"| reader ({n} cards) | name | HP | number |\n| --- | --- | --- | --- |")
for who, (a, b, c) in sorted(hits.items()):
    print(f"| {who} | {a} | {b} | {'-' if 'strip' in who else c} |")
print("\n".join(misses))
