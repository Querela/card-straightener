# Line art from cards: comparison of methods and models

December 2026, phase 1 of [plan 30](../../docs/plans/30-lineart.md). Question: which steps and models turn a flat card image into a drawing to colour in, and do they run in the browser? Judged by eye on 10 cards (5 with 660 px, 5 with 245 px width; list in `common.py`), so the verdicts are impressions, not scores. The contact sheets go to `out/lineart-eval/` and are not in git, as they show card art.

## Result

| Part | Finding | Proposal |
| --- | --- | --- |
| Lines without a model | Good on cards with drawn outlines, too busy on painted ones | Fallback when no model is there |
| TEED (0.3 MB, already used) | Surprisingly complete, some noise in textures | Standard line source |
| Informative Drawings *anime* (9 MB) | Cleanest and most complete fine lines; misses some lines TEED has (teeth, belly) | Joined with TEED for the best result |
| Informative Drawings *contour* | Strong lines, but loses outlines between similar tones | Dropped |
| Manga line extraction (86 MB) | Only good where the card already has ink lines; filled the 6 GB of this computer | Dropped |
| Printed text | Removing lines afterwards leaves crumbs. Filling the letters first, then drawing, is clean | Fill first |
| Anime upscaler (2.5 MB) | Large gain on 245 px cards (smooth outlines instead of pixel noise), little on 660 px | Automatic for small cards |
| u2netp (5 MB) | Finds compact subjects: Gengar, Gastly, Mimikyu. Weak on figures with limbs | Together with ISNet |
| ISNet anime (176 MB) | Very good on figures with head and limbs, but finds nothing at all on 4 of the 10 cards, those u2netp solves | Optional |
| ISNet, 8-bit weights (44 MB) | Same subjects as the original, overlap 0.80 to 0.95 on the cards where that found one | Would fit the static site |
| SlimSAM (14 MB) | One click selects a cameo well (Mimikyu, Acerola, the tower). Three sizes of object per click; the best is not always the one with the highest score | Yes, with a way to switch the size |
| Art window | Position found on the framed cards, sometimes one frame line too far out. Window or full art is **not** decided reliably yet | Second criterion in phase 3; correction by hand |
| OpenCV `photo` | `inpaint` keeps shapes a little better than the simple fill from core functions, but takes 300–770 ms against about 50–70 ms, with more edges of its own | Not needed |
| OpenCV `ximgproc` | Not tested: thinning from core functions takes about 50 ms, nothing else was missing | Not needed |

## Time

Once per picture, one card of 1024 × 728 px. Browser: onnxruntime-web, one thread, in Node (`web-timing.mjs`); native: 12 threads.

| Model | Native | Browser | Peak memory, browser |
| --- | --- | --- | --- |
| TEED | 0.5 s | 1.5 s | 0.4 GB |
| anime at 1024 / 768 / 512 px | 5 s / – / – | 19 s / 11 s / 4.5 s | 1.1 / 0.6 / 0.4 GB |
| u2netp | 0.3 s | 1.8 s | 0.4 GB |
| ISNet 8 bit | – (original: 1.6 s) | 19 s | 1.2 GB |
| SlimSAM, picture (then 40–260 ms per click, native) | 3 s | 9 s | 0.5 GB |
| Upscaler, per tile of 256 px (a 245 px card: 4 tiles) | 0.6 s | 4 s | 0.2 GB |

What a slider recomputes, in Pyodide (`pyodide-timing.mjs`, synthetic picture):

| Size | Flat colours | Lines, all steps |
| --- | --- | --- |
| 700 px | 0.26 s | about 0.07 s |
| 1024 px | 0.56 s | about 0.12 s |
| 1400 px | 1.0 s | about 0.28 s |

So line settings can follow the slider directly, colours at preview size.

## Scripts

```bash
# the models, about 310 MB into .models/lineart/
uv run lab/lineart-eval/fetch.py
# classic steps, art windows
uv run lab/lineart-eval/classic.py
uv run lab/lineart-eval/window.py
# line models, one per process (memory), then the sheet
for m in teed anime contour manga; do uv run lab/lineart-eval/learned.py run $m; done; uv run lab/lineart-eval/learned.py sheet
# subject models; the 8-bit copy of ISNet
uv run lab/lineart-eval/subject.py run u2netp; uv run lab/lineart-eval/subject.py run isnet
uv run --with onnx --with sympy scripts/quantize.py; uv run lab/lineart-eval/subject.py run isnet8; uv run lab/lineart-eval/subject.py sheet
# clicks, complete drawings, text and upscaler, mockups of the page
uv run lab/lineart-eval/click.py
uv run lab/lineart-eval/mix.py
uv run lab/lineart-eval/text.py SM9_EN_53
uv run lab/lineart-eval/mockup.py
```

## Shading and composition (plan 49)

Trials for the tones, light and shadow, depth, planes, shapes and main lines on six cards, and a clickable mockup of the mode *Analysis*. Findings: [plan 49](../../docs/plans/49-shading-analysis.md#findings-of-the-trials). `study_cards.py` keeps the steps of `lineart` in `out/lineart-eval/cards/`, so the others take seconds.

```bash
# depth models side by side (Depth Anything 3 Small has to be in .models/lineart/da3-small/) -> out/lineart-eval/depth.jpg
uv run lab/lineart-eval/depth_models.py
# MoGe-2 Small as ONNX, also with 8 bits -> .models/lineart/moge2-small/ (needs Microsoft's code and weights, see the script)
PYTHONPATH=~/.cache/plan49-moge/code lab/training/.venv/bin/python lab/lineart-eval/export_moge.py
# all depth models with time and memory (the two larger ones have to be in .models/lineart/) -> depth2.jpg
uv run lab/lineart-eval/depth_compare.py
# -> tones.jpg, light.jpg
uv run lab/lineart-eval/shading.py
# eight ways to turn colours into greys, smooth and in 4 tones -> grey.jpg
uv run lab/lineart-eval/grey.py
# how the limits for fringes grow with the size of a scan: table, and a sheet per card in fringes/ (15 s, needs Node)
uv run lab/lineart-eval/fringes.py
# -> planes.jpg, shapes.jpg, shapes2.jpg
uv run lab/lineart-eval/composition.py
# three sets of icons for the undo list, among them the ones by topic that are kept for later -> undo-icons.html
node lab/lineart-eval/undo_icons.mjs
# -> mockup-analysis.html
uv run lab/lineart-eval/study_mockup.py
```
