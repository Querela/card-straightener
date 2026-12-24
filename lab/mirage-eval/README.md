# Mirage (Cactus Compute) for card detection: an evaluation

December 2026. Question: does [Mirage](https://cactuscompute.com/blog/mirage), a 22 MB on-device vision model (objects with masks, text, scene description; Apache-2.0), help the card detection? Tested: `cactus-compute` 4.4.1, engine 4.2.2, the published `mirage.cact`, on CPU.

## Result

**Not worth adding.** Its masks outline a clear card on a plain background well, but the pipeline already solves those photos to within a pixel or so. On the hard photos (frames, screenshots, several cards) Mirage follows other objects.

| Use | Measured | Verdict |
| --- | --- | --- |
| Outline on its own | 30 annotated cards on 22 photos: best region has a median IoU of 0.84 (17 cards ≥ 0.8, 7 below 0.5). Quad fitted to it: median corner error 8.1 %. Choosing the region without knowing the answer, on the 19 single-card photos: median 18.1 %, 6 within 5 %. Pipeline: median 0.2 %. | no |
| Its quads as extra candidates | The primary card changed on 0 of 22 photos (mean 3.01 % with and without). Mean candidate recall 0.962 → 0.965; the only clear gain is foto01's 4th card (0.81 → 0.91), whose result stayed the same. | no |
| Region as a ranking hint | Strength 0.25 to 0.75: no photo better, 2–3 worse. Region alone (1.0): foto03 better (24.0 → 18.8 %), 9 worse. | no |
| image26 without `--depth` | The mask is good (IoU 0.95), but the outline stays on the inner frame with quads and with the hint (3.36 %). Its quad alone is 4.3 % off. | no, `--depth` fixes it |
| Fingers and stands | 5 photos with painted occluders: one hand partly found (image15, recall 38 %, precision 93 %), no stand. False areas on other photos: image25 "hand" over 52 % of the card, foto02 "person" over 83 %. | no |
| Card text | 21 official scans, full card: name 20, HP 18, number 4. PP-OCR (the model we have): 20, 20, 5. | no gain |

Other observations:

- **Names are unreliable**: the card is a "box", "poster", "book", "game case", "wooden shelf" or "cartoon character", rarely a "card". Filtering by name is not possible.
- **image09 gives no objects at all**, twice, although the card is plainly visible.
- **Speed**: 2.4 s per photo with 8 threads, 5 s with 2 (WSL2, 12 cores). The published 107 ms is a phone CPU figure and was not reproduced on this machine. The depth model takes about 0.7 s.
- **Fine-tuning does not help the outline**: it trains the text decoder only; the encoder and the box and mask heads stay frozen (`llms.txt` of the package).
- **Browser**: an official WASM engine is published. Not tried. It would be one more runtime beside onnxruntime-web.
- **Privacy**: the package sends usage counts by default. `run.sh` turns that off and runs it without network.

What would fit better is the learned card segmenter in [todo.md](../../docs/plans/todo.md): a small network for this one task, trained on the synthetic scenes and exported to ONNX.

## How far to trust the numbers

- 22 photos are few, and several annotations came from checked pipeline results, so the pipeline's own error looks better than it is. The comparisons with and without Mirage are not affected by that.
- "Best region" knows the answer; it is an upper limit, not something a detector could reach.
- The hint test scores the winning candidate before refinement, and only one simple formula was tried.
- The OCR check asks whether the string occurs in the text that was read, on clean scans. Mirage was not tested on photos of cards.

## Run it again

From the repository root. Everything generated goes to `out/mirage/` (not committed). The photos in `examples/` are needed.

```bash
# setup: an environment of its own; engine (2 MB) and weights (22 MB) are pinned and checksummed
uv venv -p 3.12 out/mirage/venv
uv pip install -p out/mirage/venv/bin/python cactus-compute==4.4.1 numpy
CACTUS_TELEMETRY=0 XDG_CACHE_HOME=$PWD/out/mirage/cache out/mirage/venv/bin/python -c "
from cactus.agent import fetch
fetch.fetch_library(); fetch.fetch_weights(fetch.MIRAGE)"

# regions of the photos (2-3 s each; --shard k/n splits, more than 2-3 processes gain nothing)
lab/mirage-eval/run.sh lab/mirage-eval/infer.py $(ls examples/* | grep -vE 'occlusion|cards\.png|jsonl')

# outline and candidates; also --shard k/n
uv run lab/mirage-eval/outline.py
uv run lab/mirage-eval/outline.py --report

# ranking hint, occluders, image26, picture of the masks
uv run lab/mirage-eval/hint.py
uv run lab/mirage-eval/hint.py --report
uv run lab/mirage-eval/hint.py --occluders
uv run lab/mirage-eval/image26.py
uv run lab/mirage-eval/sheet.py

# text
uv run lab/mirage-eval/cards.py
lab/mirage-eval/run.sh lab/mirage-eval/infer.py --config text out/mirage/tops/*.png
lab/mirage-eval/run.sh lab/mirage-eval/infer.py --config text --out out/mirage/raw_cards out/mirage/cards/*.png
uv run --extra ocr lab/mirage-eval/ocr.py
```
