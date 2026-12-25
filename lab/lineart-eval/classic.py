"""Contact sheet of the classic steps: flat colours, dark lines, colour borders, and both joined.

  uv run lab/lineart-eval/classic.py [card ...]   ->  out/lineart-eval/classic-<n>.jpg
"""

from __future__ import annotations

import sys
import time

from common import CARDS, OUT, art, borders, draw, drop_short, enlarge, flatten, hysteresis, ink_strength, join, sheet, thin

names = sys.argv[1:] or list(CARDS)
rows = []
for name in names:
    t = time.time()
    img = enlarge(art(name))
    ink = drop_short(thin(hysteresis(ink_strength(img), 0.18, 0.09)), 30)
    areas, flat = flatten(img)
    edge = borders(areas)
    both = join([ink, edge])
    print(f"{name}: {areas.max() + 1} areas, {time.time() - t:.1f} s", flush=True)
    rows.append([(name, img), ("flat colours", flat), ("dark lines", draw(ink)), ("colour borders", draw(edge)), ("joined", draw(both))])
wide = [r for r in rows if r[0][1].shape[1] > r[0][1].shape[0]]
tall = [r for r in rows if r[0][1].shape[1] <= r[0][1].shape[0]]
for tag, part, h in (("wide", wide, 330), ("tall", tall, 560)):
    for i in range(0, len(part), 3):
        sheet(part[i:i + 3], OUT / f"classic-{tag}-{i // 3 + 1}.jpg", h)
