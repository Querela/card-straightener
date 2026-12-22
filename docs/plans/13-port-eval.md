# Plan 13: card detection in the browser (and beyond): Pyodide vs. JS port vs. WebAssembly

Prompt: [13-prompt.md](13-prompt.md) (the Pyodide/OpenCV.js item lost from [todo.md](todo.md), restored there under *13*). Status: **in progress** (started 2026-12-21). Branch: `plan/13-port-eval`.

## Progress

- [x] 0. Branch `plan/13-port-eval`, plan stored (this file, the prompt, README row, todo section)
- [x] 1. Desk research: A Pyodide, B opencv.js and WebAssembly, C sync and Java (`lab/port-eval/research/`)
- [x] 2. Python baseline (`lab/port-eval/baseline.py`) and the committed synthetic fixture
- [x] 3. Pyodide prototype (whole pipeline), self-hosted bundle, Node and Chromium runners
- [x] 4. JS slice on opencv.js (signals + candidates), Vite build, parity tests, port map
- [x] 4b. Python dependency versions (added on request): accuracy and speed of the latest stack vs. older OpenCV
- [x] 5. WebAssembly: custom opencv.js build, one hot loop in Rust
- [x] 5b. Pyodide with OpenCV 5.1 (added on request): a `cv2` stand-in over opencv.js, and/or OpenCV 5.1 with SIMD built as a Pyodide package (same memory)
- [x] 5c. Pyodide performance tuning (added on request): NumPy (SIMD via `-msimd128`, BLAS) after a profile
- [x] 6. Java spike (JEP, GraalPy)
- [x] 7. Synthesis `docs/porting.md`, outcome notes, then ask how to merge

**Resume here:** the work continues in the git worktree `../card-straightener-plan13` (branch `plan/13-port-eval`; `dist/`, `out/`, `.models/` and the example photos are symlinks into the main tree), because the main tree was switched to another branch (`chore/pyproject`) during the work. A sequential timing pass of all variants runs with `lab/port-eval/bench/timing-pass.sh` (results in `out/port-eval/results/`, then `bench/report.py`). After the rebase onto `main` (pyproject + `uv.lock`), the lab runs in the project environment: `uv run python lab/port-eval/baseline.py`, `uv run pytest` includes `lab/port-eval/tests`, and older OpenCV runs via `uv run --with opencv-python-headless==4.11.0.86 python …`. All phases done (the Chromium rerun of both Pyodide bundles and the regenerated tables included); only the merge is open (see Outcome). Findings so far:
- Research (phase 1): opencv.js (official 5.1.0 and 4.14) has **no usable LSD** and no Subdiv2D, and is built without SIMD. Pyodide's cv2 has no SIMD and no threads (`-Oz`). All five ONNX models load unchanged in onnxruntime-web.
- Pyodide (phase 3): the bundle is 25.7 MB raw and runs the unchanged pipeline in Node and Chromium. Pyodide needs a **module** worker; the UMD opencv.js needs a classic one (`importScripts`).
- JS port (phase 4): signals + candidates pass the fixture test and match CPython on all 23 photos as closely as Pyodide does (same worst case: top candidate within 0.012 px). The remaining noise is LSD in WebAssembly, not the port. Custom opencv.js (OpenCV 5.1, emsdk 6.0.9, `wasm/build_opencvjs.sh`): `.wasm` 2.8 MB plain, 5.1 MB SIMD (official single file 15.9 MB). Binding quirks: LSD is `new cv.LineSegmentDetector(cv.LineSegmentDetectorModes.LSD_REFINE_STD)`, the Canny derivative overload is `cv.Canny1`, the module is a Promise in Node, and OpenCV 5.1's template needed a `cv::segmentation` patch for small whitelists. Vite library build (`npm run build` in `lab/port-eval`): `card-detect.mjs` 31.6 KB (11.0 KB gzip), `card-detect.iife.js` 23.7 KB (9.9 KB gzip); opencv.js stays a separate runtime file (the default path is kept out of `new URL(literal, import.meta.url)`, which Vite's library mode would otherwise inline as a 170 KB base64 asset). `npm run check` (`tsc --checkJs`, strict off) is clean after 5 small JSDoc casts. Size of the port: 1,224 JS lines (of which 135 RNG and 82 comparison helpers) for 1,082 Python lines in the three modules (only the slice's parts of `geometry.py`).
- WebAssembly (phase 5): a CPU profile of the JS slice (`node --cpu-prof`) puts 77% in `computeSignals`, a third of that in grabCut (already wasm), and the hottest pure-JS loop in `background_probability` (≈ 5–10%). That loop as a Rust kernel (`wasm/bgprob`, 20 KB `.wasm`, plain exports, no wasm-bindgen; `setBgProbKernel` swaps it in): 82 → 53 ms scalar, 34 ms with simd128 (2.4×), within 1 ulp of the JS loop (`exp`), and the slice's parity on all 23 photos is unchanged. End to end the slice gains only about 5%. The opencv.js SIMD build is likewise only slightly faster than the plain one on the slice (≈ 0–20%, noisy). The slice's time is in OpenCV's own wasm, so a faster JS slice needs less work (smaller grabCut input, fewer passes) or threads, not more of our code in wasm. `bench/kernel.mjs` and `run.mjs --kernel wasm` measure it; both are in the timing pass.
- Pyodide with OpenCV 5.1 (phase 5b, measurements): per photo (full pipeline, 23 photos) the pipeline makes 235 cv2 calls, 151 of them on tiny arrays (121 × `contourArea`; together < 1 ms), but moves ~0.8 GB into cv2 and ~0.65 GB out (full-resolution `cvtColor`, `Scharr`, `GaussianBlur`, `remap`). cv2 is 0.85 s of CPython's 3.9 s and 2.39 s of Pyodide's 7.44 s (`py/cv2calls.py`, `bench/pyodide-cv2calls.mjs`; LSD's `detect` is a method and not counted); the rest of Pyodide's gap is NumPy/Python (~5.0 vs. ~3.1 s; Pyodide's NumPy has no SIMD and no BLAS). Filter micro-benchmark (`bench/filters.py`/`.mjs`, ms; CPython 12 threads / 1 thread, Pyodide cv2 4.11, opencv.js 5.1 plain, SIMD, SIMD with the copies a stand-in would make): cvtColor BGR2Lab 3 MP 2.7 / 13.1 / 24.4 / 24.4 / 25.6 / 35.4; GaussianBlur u8×3 σ1 1.7 / 6.4 / 145 / 145 / 30.6 / 40.2; GaussianBlur u8 σ94 1030 / 985 / 1700 / 1742 / 1128 / 1146; GaussianBlur f32×3 σ1.5 5.1 / 5.3 / 22.5 / 22.2 / 6.2 / 8.5; remap cubic 4.1 / 16 / 28 / 36 / 28.5 / 31.7. So SIMD fixes `GaussianBlur` (3.6–4.7×) but not `cvtColor` or `remap`; the copies cost ~1 ms per 2 MB (≈ 0.7–1 s for the pipeline's 1.4 GB). Consequence: Track A (all cv2 through opencv.js) would bring OpenCV 5.1 parity and ~9 MB less download but be no faster, probably slower; the many small calls do not matter (no need to vendor them for speed). Track B (same memory) keeps the SIMD gain without copies: about 0.6 s of 7.4 s, plus OpenCV 5.1 and a trimmed download.
- Pyodide with our OpenCV 5.1 (phase 5b, Track B, `pyodide/build_opencv.sh`, recipe derived from pyodide-recipes): the trimmed build (core, imgproc, geometry, python3; wasm SIMD; `-O3`, since Pyodide's default `-O2 -fPIC` leaves `cvtColor` and u8 `GaussianBlur` 1.5–3× slower than opencv.js) gives a 2.9 MB wheel instead of 9.2 MB, start-up 3.55 instead of 4.44 s, full pipeline 6.38 instead of 7.32 s (−13%), slice 2.43 instead of 2.64 s, and restores parity with CPython: bend ≤ 0.13 px (was 6.51), warnings same on 23/23. Two packaging fixes were needed: NumPy headers taken from Pyodide's NumPy wheel, and the typing stubs made optional (their generator fails without the `features` module). Track A (all cv2 through opencv.js) was not built: the copies would cost more than SIMD gains.
- Pyodide performance (phase 5c, `py/profile_full.py`, `bench/pyodide-profile.mjs`): own time per photo, CPython → Pyodide (cv51): `candidates.sample` 0.57 → 1.33 s (885 calls, bilinear gathers on a few thousand points), `ufunc.reduce` 0.20 → 0.43 s (91,700 calls, i.e. per-call overhead), `remap`/`cvtColor` 0.07 → 0.50 s (CPython uses 12 threads), small geometry helpers ~0.4 → ~0.8 s; linear algebra negligible. Micro-benchmarks: large elementwise NumPy ops are only 1.3–1.6× slower in Pyodide (memory-bound), gathers 2.1×, `sample()` 2.5×; int64 index arrays cost extra on wasm32 (`intp` is int32: gather 118 → 97 µs with `intp`, `clip` on int64 3.4× slower than CPython). Conclusion: **BLAS: no gain** (no matrix work in the profile). **A SIMD NumPy build: little to gain** (NumPy's meson build has no wasm32 SIMD targets; only compiler auto-vectorisation of elementwise loops, which are not the bottleneck); not built. The remaining levers are in our code (proposal, outside this plan): `intp`/int32 indices and float32 in `sample`, scoring many candidates per call instead of many small calls; and threads, which Pyodide does not offer.
- Java (phase 6, `lab/port-eval/java/README.md`): JEP runs the unchanged pipeline in the JVM with results identical to CPython (0.46 s interpreter start; needs a native CPython whose `libpython` matches the one JEP was built against). GraalPy has NumPy wheels (2.2.4, works, same RNG) but no OpenCV wheels, so it is blocked by cv2.
- Sync hazards found while porting: `default_rng(0).choice` needs NumPy's SeedSequence + PCG64 + Lemire's bounded integers (`choice` uses a different sampler than `permutation`!), ported bit-exactly in `nprandom.mjs`; `eigh` sign (harmless downstream); `argsort` not stable; float32 semantics (NEP 50); `np.exp(float32)` SIMD approximation; equal scores whose order depends on last-bit noise.
- Dependencies (4b): `pyproject.toml` declares minimums only (`opencv-python-headless>=4.10`); `uv.lock` (and before it, the scripts' inline metadata) resolves the latest (OpenCV 5.1.0.95, NumPy 2.5.5, Pillow 13.0.0, onnxruntime 1.32.0). `scripts/regression.py check` passes with them (all 23 at 0.01 px). With OpenCV **4.11 or 4.14** two confirmed results fail (image05 4.1 px, image09 5.6 px). Cause, isolated: `cv2.remap(INTER_CUBIC)` with float maps quantises the sampling position to 1/32 px in 4.x but not in 5.x (5.1 with maps rounded to 1/32 px matches 4.14 to ±1 grey level). The rectified image feeds `measure_bend`, whose bend choice flips on image09. So the declared minimum should be OpenCV 5.1 (and Pyodide, which ships 4.11, inherits the difference until it ships OpenCV 5).

## Context

Auto-detection in the picker needs the local Python bridge today (`scripts/serve_picker.py`, `/api/detect`). The goal is detection that runs in the browser on a static host (GitHub Pages), and later a standalone library (JS, and maybe Java) without the picker UI. Before building it, this plan compares the ways there with prototypes and measurements, judged in isolation from the picker. The user's priorities:

1. With a Python→JS translation: how to keep both sides in sync for future changes.
2. With JS: can the models run there too (they are ONNX already: depth, TEED edges, OCR).
3. With Pyodide: bundle and self-host everything as static files, and make it fast (OpenCV, start-up).
4. Is WebAssembly a good performance target for the JS side?
5. A later Java port: reuse (ideally the Python directly) vs. performance.

The facts this starts from:
- The core (`pipeline.process`) is about 3,500 lines of NumPy-heavy Python with about 60 distinct OpenCV calls (LSD, Canny, Scharr, grabCut, kmeans, findContours, approxPolyDP, remap, Subdiv2D, …). The median is 3.9 s per photo natively; signals + candidates take about 1.8 s of that (`out/cards-done/manifest.jsonl`).
- A parity pattern exists already: Python writes `web/tests/{bend,bleed}-fixtures.json`, a Python test fails when they are stale, and `node --test` checks the JS against them.
- The picker opens from `file://` today (IIFE files, no ES modules). Decision: in-browser detection only needs to work when the page is served (GitHub Pages or a static server), and offline after a first visit (service-worker cache). The IIFE style is **not** a constraint for this work: the prototypes are written as ES modules with a build system (Vite), whose library mode emits both ESM (for a standalone library) and an IIFE bundle (which the current picker could still load). The bundling cost or benefit (size, start-up) is part of the measurements.
- The lost todo text (commit `45ecda5`): "Pyodide (has opencv-python and could run the pipeline code unchanged, but a large download) or OpenCV.js", and "if the JS pipeline port brings a build step, add `tsc --checkJs --noEmit`".

Decisions from the planning questions: the JS/WASM prototypes cover a **vertical slice** (signals + candidates), while Pyodide runs the whole unchanged pipeline. **Java**: desk research plus a time-boxed spike. Desk research runs in **3 Sonnet subagents**, following the guard rails in `~/privat/claude-stuff/insights/`.

## Work setup (resumable, see memories)

- Branch `plan/13-port-eval` from `main`. Phase 0 stores this plan as `docs/plans/13-port-eval.md` with **Progress** checklist and **Resume here** line, the prompt as `13-prompt.md`, a README row "in progress", and a `## 13 — …` section in `todo.md` (restore the lost Pyodide/OpenCV.js and `tsc --checkJs` items there).
- Everything lives in **`lab/port-eval/`**, isolated from `web/` and `src/`. It is not deployed (the Pages workflow only copies `web/`). Large downloads and builds go to `dist/port-eval/` (already gitignored), and per-image results to `out/port-eval/`.
- No change to `src/card_straightener/` behaviour. Adapters live in the lab, e.g. a `LoadedImage` built from a pixel array instead of a path.
- Each phase ends green (`uv run scripts/run_tests.py`, `node --test 'web/tests/*.test.js'`, plus the lab's own tests) and is committed on its own.

## Common contract and measurements

Every variant implements the same small API, run in a Web Worker in the browser and directly in Node:

```
detect({data, width, height}, {stage: 'slice' | 'full'}) -> {candidates: [{quad, score, source}], quad?, bend?, radius_ratio?, warnings?, timings}
```

(`full` exists only for Pyodide.) The image is decoded by the host (browser `createImageBitmap`, or Node via a PNG of the Python work image), so AVIF/EXIF handling is the same for all, and PIL is not needed in the browser.

Data: the 23 confirmed photos of `data/regression.jsonl` (local `examples/`, not committed) plus one synthetic card from `synth.py` for committed fixtures.

Measured per variant: download size (raw, gzip, brotli; bundled vs. unbundled where it applies), cold start (init + first detect), warm time per image (median/max, per stage), peak memory, parity with Python (same top candidate; max corner difference in px on the work image; score difference), lines ported and hours spent, sync burden. Runs in Node 26 and in headless Chromium (Playwright, as in `tests/e2e_picker.py`) served over `http://localhost`.

## Phases

### 0. Branch and stored plan
As above. Commit.

### 1. Desk research (3 Sonnet subagents in parallel, each resumable)
Each agent writes `lab/port-eval/research/<topic>.md` as it goes (TL;DR first, sources tiered with official docs first, a search-evidence section using at least two search routes, claims dated after mid-2026 flagged), and a `lab/port-eval/research/.status/<topic>.json` when done. If the usage limit hits, a restart skips finished topics. I check the flagged post-cutoff claims against a second source.
- **A: Pyodide.** Self-hosting a pinned release (only the needed packages: numpy, opencv-python; lockfile, `pyodide-pack`/tree-shaking, own package as a wheel or zip), file sizes vs. the GitHub Pages limits, caching (service worker), memory snapshots, worker setup. Which OpenCV modules Pyodide's build includes (LSD, grabCut, Subdiv2D). Calling onnxruntime-web from Python via the JS bridge.
- **B: opencv.js and WebAssembly.** What the official build includes (LSD, grabCut, kmeans, intersectConvexConvex), custom whitelist builds, SIMD and threads. Threads need cross-origin isolation, which GitHub Pages can't set by header: does `coi-serviceworker` work? Rust/AssemblyScript/C++ for our own hot loops. onnxruntime-web / transformers.js for the three ONNX models (WASM vs. WebGPU, sizes).
- **C: Sync and Java.** Python→JS sync practice: golden fixtures, source-hash port maps, transpilers (Transcrypt and the like, and why NumPy/cv2 break them), LLM-assisted porting with CI guards. Java: OpenCV Java bindings (openpnp/bytedeco), JEP (CPython embedded in the JVM), GraalPy with numpy/cv2, running a WASM core via Chicory/GraalWasm, ONNX Runtime Java.

Meanwhile (no agent): phase 2.

### 2. Python baseline and fixtures
- `lab/port-eval/baseline.py` (PEP 723, like the other scripts): for each regression photo, write the work image (PNG) and the outputs of `compute_signals` + `generate_candidates` (major lines, mask stats, top-10 candidates with scores) plus the full `process(...).to_json()` and timings to `out/port-eval/python/`.
- A committed fixture `lab/port-eval/fixtures/slice-synthetic.json` (synthetic card), with a stale-check test in the style of `tests/test_outline.py` (`UPDATE_PORT_FIXTURES=1`).

### 3. Pyodide prototype (whole pipeline, unchanged code)
- `lab/port-eval/pyodide/build.py`: downloads the pinned Pyodide release and checksums it, then copies only the needed packages plus our package (zip of `src/card_straightener`) into `dist/port-eval/pyodide/`, a folder that any static host can serve as several files.
- `worker.js` (ES module worker, built with the same Vite setup) + a small Python entry `entry.py` (pixels → `LoadedImage` → `process` without OCR/depth, or → slice).
- Runners: Node and a Chromium page. Measure as above. Optimisations to try and measure one by one: only the needed packages, preloading in the worker during idle time, a memory snapshot if supported, skipping imports of debug/OCR modules, a lower `work_size`.
- Check: the results equal the CPython baseline (expected near exact, same OpenCV C++ code). Any difference is recorded.

### 4. JS slice on opencv.js (hand port) + sync mechanism
- Port `geometry.py` (the parts used), `signals.py` (without depth) and `candidates.py` to `lab/port-eval/opencvjs/src/*.js` as ES modules (JSDoc types, `tsc --checkJs --noEmit` in the build, which also covers the lost todo item). `lab/port-eval/package.json` with Vite in library mode builds `dist/port-eval/lib/` as ESM + IIFE, so the same code serves a library and the picker. Keep the module and function names of the Python, one JS function per Python function.
- Parity tests (`node --test`) against the phase 2 fixtures, and on all regression photos against `out/port-eval/python/`.
- **Sync prototype (priority 1):** a port map `lab/port-eval/opencvjs/portmap.json` (JS function ↔ Python function ↔ hash of the Python function's AST). A Python test fails when a mapped Python function changes and the map was not updated, naming the JS function to review. Together with the stale fixtures this makes CI flag drift on both sides. Measure the friction: change one constant in `signals.py` and walk through the loop.
- Record the lines ported, the time spent, and every place where opencv.js lacks something or behaves differently.

### 5. WebAssembly
- **opencv.js builds:** official release vs. a custom whitelist build with SIMD (emsdk via the Docker image `emscripten/emsdk`, output to `dist/port-eval/opencvjs-custom/`), and threads only if cross-origin isolation works on a static host. Measure size and slice time.
- **Our own hot loop:** profile the JS slice, take the hottest pure-JS part (probably the sampling in `score_quad` / `merge_segments`), write it in Rust → `wasm32` (cargo is installed), and compare with the JS version (time, size, code complexity).

### 5b. Pyodide with OpenCV 5.1 (added on request, 2026-12-22)

Question from the review of the draft `docs/porting.md`: Pyodide's cv2 is OpenCV 4.11 without SIMD (slow filters, the `remap` bend difference, 10.6 MB gzip). Can Pyodide use OpenCV 5.1 instead, like it can use onnxruntime-web?

- **Measure first:** count the cv2 calls per photo by function and array size (CPython, all 23 photos). This decides whether per-call bridge costs matter, and which small calls are worth doing without OpenCV.
- **Track A, bridge:** a `cv2` stand-in module (Python, in the lab) that maps the calls the pipeline makes onto opencv.js 5.1 (the custom SIMD build) through Pyodide's JS bridge, copying arrays between Pyodide's and opencv.js's wasm memories. Small, frequent calls on tiny arrays (point lists, contours) may be done in NumPy inside the stand-in instead, if the counts show they dominate and OpenCV's algorithm is simple to reproduce exactly. Pyodide then loads without its OpenCV wheel. Measure download, slice and full time, and parity with CPython (OpenCV 5.1) via `bench/report.py`.
- **Track B, same memory:** OpenCV 5.1 with SIMD built as a Pyodide package (opencv-python from source with `pyodide build`, a side module linked into Pyodide's own memory, as Pyodide's 4.11 wheel is), trimmed to the modules used. No copies and the unchanged `cv2` API. Time-boxed: the build needs Pyodide's exact Emscripten version and a lot of RAM (5 GB here; build with few jobs).
- Outcome into `docs/porting.md` (the Pyodide section and the recommendation).

### 5c. Pyodide performance tuning (added on request, 2026-12-22)

After Track B: Pyodide's NumPy is built without SIMD (NumPy's meson build has no wasm32 CPU features) and without BLAS (`-Dallow-noblas=true` in pyodide-recipes), and NumPy/Python is ~5.0 of Pyodide's 7.4 s per photo (CPython ~3.1 s).

- Profile the full pipeline in Pyodide (cProfile, Node) to see which NumPy operations dominate, and whether linear algebra matters.
- Depending on the profile: NumPy built from a derived recipe with `-msimd128` (compiler auto-vectorisation of the generic loops), and/or linked against Pyodide's OpenBLAS. Pinned, scripted builds like `build_opencv.sh`, so a version change is one edit and a rerun.
- Code changes in `src/` (dtypes, fewer full-image temporaries) only as a proposal, not in this plan, since they change the reference.
- Measure each step (timings, parity, download) and record what is worth keeping.

### 6. Java spike (time-boxed to about 1 hour)
Try, in order of reuse: JEP running the unchanged package (CPython + numpy + cv2 inside the JVM); GraalPy importing numpy and cv2 and running `compute_signals`. Note the outcome (works / how fast / what breaks) and the native option (OpenCV Java bindings + a port, kept in sync like the JS port), using research C.

### 7. Synthesis and outcome
- `docs/porting.md` (reference doc): TL;DR, comparison table (size, cold start, warm time per stage, parity, effort, sync burden, library story, model story, Java story), a recommendation, and a sketch of the follow-up plan (e.g. Pyodide first for full parity, JS for the hot path, or the reverse, based on the numbers). Link it from the README and from `docs/plans/README.md`.
- Outcome section in `13-port-eval.md`; later items into `todo.md` (full port, picker integration including whether `web/` moves to the Vite build, library packaging).
- Ask how to merge the branch (squash / `--no-ff` / user merges).

## Critical files

- New: `lab/port-eval/{baseline.py, pyodide/, opencvjs/, wasm/, java/, research/, fixtures/, bench/}`, `docs/porting.md`, `docs/plans/13-port-eval.md`, `docs/plans/13-prompt.md`.
- Read and ported, not changed: `src/card_straightener/{signals,candidates,geometry,imageio,pipeline}.py`.
- Reused: `imageio.LoadedImage`, `pipeline.process` / `Options(classify=False, depth=False)`, `synth.py` for the synthetic card, the fixture pattern of `tests/test_outline.py` / `web/tests/bend.test.js`, and the Playwright setup of `tests/e2e_picker.py`.
- Updated: `docs/plans/README.md`, `docs/plans/todo.md`, `README.md` (link to `docs/porting.md`), and maybe `scripts/run_tests.py` (include the lab's tests).

## Verification

- `uv run scripts/run_tests.py` and `node --test 'web/tests/*.test.js'` stay green (nothing in `src/`/`web/` changes behaviour).
- `node --test lab/port-eval/opencvjs/tests/` passes against the committed fixture; the stale-fixture and port-map tests fail when a ported Python function changes (checked once by hand, then reverted).
- `lab/port-eval/bench/run.mjs` (Node) and `bench/browser.py` (Playwright, Chromium) produce `out/port-eval/results.jsonl` for every variant on the 23 regression photos; the tables in `docs/porting.md` are generated from it, not typed in.
- The Pyodide bundle loads from a plain `python -m http.server` over `dist/port-eval/pyodide/` (static host simulation) with the network tab showing only same-origin requests.

## Outcome

Done on 2026-12-22. Result: [docs/porting.md](../porting.md), with the generated tables of the final timing pass (`lab/port-eval/bench/timing-pass.sh`, then `bench/report.py --summary`).

- **Recommendation: Pyodide with our own OpenCV 5.1 build** for in-browser detection: the unchanged pipeline, parity with CPython (bend ≤ 0.13 px, warnings 23/23), a 19.4 MB bundle (12.3 MB gzip), 3.6–3.7 s start-up, 6.4 s per photo in Node and 6.2 s in Chromium (CPython 3.7 s). The JS port of the slice on a custom opencv.js stays the path to a light library (start-up 0.1 s, slice faster than CPython), guarded by fixtures and the port map.
- Not worth it, measured: opencv.js called from Pyodide (copies cost more than SIMD gains), vendoring small OpenCV functions (the 151 small calls per photo cost < 1 ms), our own hot loops in Rust/wasm (2.4× on the loop, ~5% on the slice), opencv.js SIMD for the slice, BLAS and SIMD builds of NumPy.
- Java: JEP works with identical results; GraalPy is blocked by cv2; a native port would use bytedeco OpenCV 4.14.
- Dependencies: the latest stack is correct; OpenCV 4.x changes the bend on 2 of 23 photos (`remap` quantisation). Recommended: `opencv-python-headless>=5.1` (not changed here, since another session owns `pyproject.toml`).
- Added on request during the plan: 4b (dependencies), 5b (OpenCV 5.1 for Pyodide), 5c (Pyodide performance).
- Follow-ups: in `todo.md` under 13.
