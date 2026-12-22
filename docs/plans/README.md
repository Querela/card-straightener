# Plans

The plans in the order they were made, each next to the prompt it came from. A plan is the approved design; its closing notes record where the build differs from it. How the pipeline works today: [../approach.md](../approach.md).

| # | Plan | Prompt | What it covers |
| --- | --- | --- | --- |
| 01 | [01-pipeline.md](01-pipeline.md) | [01-prompt.md](01-prompt.md), [01-prompt-2.md](01-prompt-2.md) | The detection pipeline: card outline from lines and edge evidence, refinement, rectification, analysis, debug grid, benchmark and feedback. |
| 02 | [02-picker.md](02-picker.md) | [02-ideas.md](02-ideas.md) | The manual corner picker (web app) and its optional Python bridge. |
| 03 | [03-bleed.md](03-bleed.md) | [02-ideas.md](02-ideas.md) | Print bleed for flat card images (CLI and page). |
| 04 | [04-outline.md](04-outline.md) | [04-prompt.md](04-prompt.md) | Card outline representations (key points, thinned measured outline, Bézier, mesh), the picker's outline guides, explainer docs and code comments. |
| 05 | [05-corner-anchor.md](05-corner-anchor.md) | — (work record, no planning session) | Regression guard for confirmed results (`scripts/regression.py`), and the corner anchor: side ends moved onto clearly visible rounded corners (curled corners). |
| 06 | [06-measure-grid.md](06-measure-grid.md) | [06-prompt.md](06-prompt.md) | Measuring in the picker: a zoom-dependent grid along the photo axes, the pointer's position and offset to the outline, two-point distances, copy as text. |
| 07 | [07-occlusion.md](07-occlusion.md) | [07-prompt.md](07-prompt.md) | Occlusion mask (`--occlusion`): what covers the card (fingers, stands), found where it crosses the outline (colour, and since 07b edges for clear stands; 07c: models compared, optional TEED edge filter `--edge-model`); debug tile 1d, mask files, picker layer, synthetic ground truth. |
| 08 | [08-measure-modes.md](08-measure-modes.md) | [08-prompt.md](08-prompt.md) | Measure kinds in the picker (point, distance, polygon with perimeter and area), removing the last point (right click, Backspace, panel button), copy as text or JSON, and a status bar with hints for the current action. |
| 09 | [09-curved-edges.md](09-curved-edges.md) | [09-prompt.md](09-prompt.md) | Curved edges in the picker: a bend fitted from the bend guides (adopted or the user's own), drawn per edge, and a de-bent output (JS port of `warp.Bend` and the Coons blend); the arc guides' radius for the output corners; the bend in the JSON export. |
| 10 | [10-picks-cli.md](10-picks-cli.md) | [10-prompt.md](10-prompt.md) | Picks as CLI input: `extract_card.py --picks` renders a picked outline (picker JSON, `annotations.jsonl`, `manifest.jsonl`) without detection; `--compare` measures the pipeline's outline against references (metrics, diff mask, overlay), from a fresh run or an earlier manifest (`--results`). |
| 11 | [11-visibility.md](11-visibility.md) | [11-prompt.md](11-prompt.md) | Visibility groups in the picker: the eye as a split button whose checklist shows or hides edge points, edge lines, bend guides and bend curves on their own; H still hides everything and keeps the checklist. |
| 12 | [12-corner-kinds.md](12-corner-kinds.md) | [12-prompt.md](12-prompt.md) | Corner points and arc guides placed by hand: the edges panel's *Add* first, its four buttons follow the kind (edges or corners, with counts), an active corner that advances, filled corners blocked. |
| 13 | [13-port-eval.md](13-port-eval.md) | [13-prompt.md](13-prompt.md) | **Done.** Detection in the browser and as a library: Pyodide (whole pipeline, self-hosted) vs. a JS port on opencv.js (signals + candidates slice) vs. WebAssembly, measured on the regression photos; keeping a port in sync; models in the browser; Java options; dependency versions. Result: [docs/porting.md](../porting.md). |
| 14 | [14-sample-speed.md](14-sample-speed.md) | [14-prompt.md](14-prompt.md) | **Done.** A faster `candidates.sample` (the top function of the profile): `np.intp` indices, bit-identical, −4 to −5% for the full pipeline in CPython and Pyodide; float32 measured and dropped; a vectorised `line_quads` evaluated (6–7×, not integrated). |

[02-ideas.md](02-ideas.md) is also the living list of ideas; plans 02 and 03 started from it. [todo.md](todo.md) collects the out-of-scope and later items of all plans.
