# Running the detection outside CPython: Pyodide, a JS port, WebAssembly, Java

Result of [plan 13](plans/13-port-eval.md) (December 2026). The question: how to run the card detection offline in the browser (static hosting, e.g. GitHub Pages), later as a standalone library, and maybe in Java, and how to keep a port in sync with the Python. Everything was tried hands-on in [`lab/port-eval/`](../lab/port-eval/); the desk research is in [`lab/port-eval/research/`](../lab/port-eval/research/).

## TL;DR

- **Pyodide runs the whole, unchanged pipeline in the browser** and gives the same results as CPython with the same OpenCV version. With Pyodide's own packages it costs a 25.7 MB self-hosted download (18.5 MB gzip, cached after the first visit), 4.4 s start-up plus 5 s for the first photo, then about 2× CPython's time per photo (full pipeline: 7.3 s in Node, 7.5 s in Chromium, vs. 3.7 s), and its OpenCV 4.11 changes the bend on 2 of 23 photos.
- **Our own OpenCV 5.1 build for Pyodide fixes most of that**: a recipe derived from Pyodide's (SIMD, `-O3`, only the modules used) gives a 2.9 MB wheel instead of 9.2 MB, a 19.4 MB bundle (12.3 MB gzip), 3.6–3.7 s start-up, 6.4 s per photo in Node and 6.2 s in Chromium (−13 to −17%), and parity with CPython (bend ≤ 0.13 px, the same warnings on 23/23). It is the fastest way to *full* in-browser detection with no sync burden at all.
- **A hand port to JS on opencv.js is feasible and accurate**: the signals + candidates slice (1,082 Python lines → 1,224 JS lines) matches CPython on all 23 regression photos as closely as Pyodide does. It needs a custom opencv.js build (the official one lacks LSD and Subdiv2D), which is also much smaller (2.8 MB `.wasm`, 0.8 MB gzip). Download and start-up are an order of magnitude smaller than Pyodide's, and the slice runs slightly faster than in CPython (1.2 s in Chromium vs. 1.5 s). The cost is the port itself plus keeping it in sync.
- **Sync is manageable with two mechanical guards**, both prototyped here: per-stage golden fixtures written by Python and checked by `node --test`, and a *port map* (an AST hash per ported Python function) whose test fails when a ported function changes. No transpiler handles NumPy + cv2.
- **WebAssembly for our own code is not where the time goes.** The hottest pure-JS loop, rewritten in Rust → wasm, is 2.4× faster (simd128), but the slice gains only ~5%, because most of the time is spent in OpenCV, which is wasm already. opencv.js built with SIMD is no faster on the slice than without.
- **What is left of Pyodide's gap is NumPy and Python, and it is not fixed by builds**: BLAS plays no role, and NumPy's large elementwise operations are only 1.3–1.6× slower than native without SIMD. The time goes into gathers (`candidates.sample`, 2.5× slower), tens of thousands of calls on tiny arrays, and OpenCV filters that CPython runs on 12 threads. The levers are in our code (`intp` indices, float32, fewer and larger calls), which would also speed up CPython.
- **The models run in JS unchanged**: all five ONNX files load in onnxruntime-web.
- **Java**: JEP runs the unchanged Python inside the JVM with identical results (needs a native CPython beside the JVM). GraalPy is blocked: there is no OpenCV for it. Pure-JVM or faster-than-CPython means a hand port on bytedeco OpenCV, kept in sync like the JS port.
- **Dependencies**: the latest stack (OpenCV 5.1, NumPy 2.5) is correct and should become the minimum. OpenCV 4.x (and therefore today's Pyodide) gives a different bend on 2 of 23 photos, caused by `cv2.remap`'s sub-pixel quantisation in 4.x.

**Recommendation:** ship in-browser detection first with **Pyodide and our own OpenCV 5.1 build** (full pipeline, no second code base, parity with CPython, behind a "load detector" step with a service-worker cache). In parallel, keep the **JS port** of the slice as the path to a light standalone library, and grow it stage by stage with the fixture + port-map guards. Speed up the pipeline itself (benefits every runtime) before any further build tuning.

## The candidates

| | Pyodide | JS port on opencv.js | Own WebAssembly (Rust) | Java |
| --- | --- | --- | --- | --- |
| What runs | the unchanged Python package (CPython 3.14 in wasm, NumPy, opencv-python 4.11 or our OpenCV 5.1 build) | a hand port, one JS function per Python function, calling a custom opencv.js (OpenCV 5.1) | hot loops of the JS port | JEP: the unchanged Python in the JVM; else a hand port on bytedeco OpenCV |
| Scope tried | whole pipeline (no OCR/depth) | signals + candidates ("slice") | `background_probability`'s per-pixel loop | whole pipeline via JEP; GraalPy import test |
| Parity with CPython | same as CPython with the same OpenCV: with our OpenCV 5.1 build bend ≤ 0.13 px and warnings 23/23; with Pyodide's 4.11 the bend differs on 2 photos | top candidate identical on 23/23, corners ≤ 0.012 px | within 1 ulp of the JS loop | JEP: identical |
| Sync burden | none | high: every Python change to a ported function needs a JS change (guarded) | as the JS port, per kernel | JEP none; port: as JS |
| Library story | heavy (runtime + packages) | light ESM/IIFE bundle (32 KB) + opencv.js | a 20 KB `.wasm` per kernel | JEP: needs CPython; port: a jar + native OpenCV |

## Measurements

Machine: WSL2, 12 cores, 5 GB RAM; Node 26.14, headless Chromium 161, CPython 3.12. Photos: the 23 confirmed photos of `data/regression.jsonl`, work size 1024 px. "Slice" is signals + candidates on the work image, "full" is `pipeline.process` without OCR layout and depth. Times are medians of 3 runs after a warm-up, from one sequential pass on an otherwise idle machine (`lab/port-eval/bench/timing-pass.sh`); the `pyodide-cv51` rows (our OpenCV 5.1 build, phase 5b) were measured the same way right after it, and both Pyodide bundles in Chromium again back to back, since a first Chromium run had been noisy. The tables below are generated by `python3 lab/port-eval/bench/report.py --summary` and copied in unchanged.

### Parity with CPython, slice (worst case over the photos; booleans: count of yes)

| variant | images | top_same_source | top_corner_px | top_score | n_candidates | segments | lines | canny_rel | grabcut_rel | probe_lab | probe_gx | probe_gy | probe_mag | probe_fg_prob |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpython-cv411 | 23 | 23 | 0.001 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cpython-cv414 | 23 | 23 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| opencvjs | 23 | 23 | 0.0121 | 0.00111 | 0 | 2 | 2 | 1.07e-05 | 0 | 0 | 0.0001 | 0.0001 | 0.0001 | 0 |
| opencvjs-plain | 23 | 23 | 0.0121 | 0.00111 | 0 | 2 | 2 | 1.07e-05 | 0 | 0 | 0.0001 | 0.0001 | 0.0001 | 0 |
| opencvjs-wasm | 23 | 23 | 0.0121 | 0.00111 | 0 | 2 | 2 | 1.07e-05 | 0 | 0 | 0.0001 | 0.0001 | 0.0001 | 0 |
| pyodide | 23 | 23 | 0.0121 | 0.00111 | 0 | 2 | 2 | 1.07e-05 | 0 | 0 | 0.0001 | 0.0001 | 0.0001 | 0 |
| pyodide-cv51 | 23 | 23 | 0.0121 | 0.00111 | 0 | 2 | 2 | 1.07e-05 | 0 | 0 | 0.0001 | 0.0001 | 0.0001 | 0 |

### Parity with CPython, full (worst case over the photos; booleans: count of yes)

| variant | images | quad_px | bend_px | radius | warnings_same |
| --- | --- | --- | --- | --- | --- |
| cpython-cv411 | 23 | 0 | 6.51 | 0.004 | 22 |
| cpython-cv414 | 23 | 0 | 6.51 | 0.004 | 22 |
| java-jep | 23 | 0 | 0 | 0 | 23 |
| pyodide | 23 | 0.304 | 6.51 | 0.004 | 22 |
| pyodide-cv51 | 23 | 0.304 | 0.13 | 0 | 23 |

### Timings (seconds)

| results | runtime | images | init_s | first_detect_s | slice_s median | slice_s max | full_s median | full_s max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpython-cv411 | CPython 3.12.13 | 23 |  |  | 1.66 | 2.43 | 3.79 | 5.94 |
| cpython-cv414 | CPython 3.12.13 | 23 |  |  | 1.52 | 2.3 | 3.78 | 5.98 |
| cpython | CPython 3.12.13 | 23 |  |  | 1.51 | 2.36 | 3.7 | 6.52 |
| java-jep | JDK 21.0.13.1 + JEP | 23 | 0.94 |  |  |  | 4.15 | 6.78 |
| opencvjs-chromium | Chromium 161.0.8219.4 (headless) | 23 | 0.11 | 2.19 | 1.23 | 2.19 |  |  |
| opencvjs-node | Node v26.14.0 | 23 | 0.09 | 2.23 | 1.44 | 2.42 |  |  |
| opencvjs-plain-chromium | Chromium 161.0.8219.4 (headless) | 23 | 0.09 | 2.15 | 1.29 | 2.14 |  |  |
| opencvjs-plain-node | Node v26.14.0 | 23 | 0.09 | 2.26 | 1.4 | 2.48 |  |  |
| opencvjs-wasm-node | Node v26.14.0 | 23 | 0.07 | 2.21 | 1.43 | 2.41 |  |  |
| pyodide-chromium | Chromium 161.0.8219.4 (headless) | 23 | 4.98 | 5.23 | 2.71 | 5.23 | 7.52 | 11.9 |
| pyodide-cv51-chromium | Chromium 161.0.8219.4 (headless) | 23 | 3.74 | 4.74 | 2.49 | 4.24 | 6.21 | 10.4 |
| pyodide-cv51-node | Node v26.14.0 | 23 | 3.55 | 4.9 | 2.43 | 4.59 | 6.38 | 11 |
| pyodide-node | Node v26.14.0 | 23 | 4.44 | 5.26 | 2.64 | 4.36 | 7.32 | 11.8 |

### background_probability loop: JS vs. Rust/wasm (milliseconds per photo)

| kernel | runtime | images | ms median | ms max | max_diff | speed-up vs js |
| --- | --- | --- | --- | --- | --- | --- |
| js | Node v26.14.0 | 23 | 85.6 | 117 | 0 | 1 |
| wasm-scalar | Node v26.14.0 | 23 | 49.2 | 78.4 | 1.19e-07 | 1.67 |
| wasm-simd | Node v26.14.0 | 23 | 35.3 | 54.9 | 1.19e-07 | 2.47 |

Sizes (raw / gzip -9):

| file | raw | gzip |
| --- | --- | --- |
| Pyodide bundle (runtime, NumPy, OpenCV 4.11, our package; `pyodide/build.py`) | 25.7 MB | 18.5 MB (wheels and zips are compressed already) |
| Pyodide bundle with our OpenCV 5.1 (`build.py --opencv-wheel … --out pyodide-cv51`) | 19.4 MB | 12.3 MB |
| OpenCV wheel: Pyodide's 4.11 / ours 5.1 `-O2` / ours 5.1 `-O3` | 9.2 / 2.1 / 2.9 MB | |
| opencv.js custom, plain (`.js` + `.wasm`) | 0.13 + 2.82 MB | 0.03 + 0.80 MB |
| opencv.js custom, SIMD (`.js` + `.wasm`) | 0.13 + 5.09 MB | 0.03 + 1.21 MB |
| opencv.js official 5.1.0 (single file) | 15.9 MB | 4.5 MB |
| JS slice library `card-detect.mjs` / `card-detect.iife.js` (Vite) | 31.6 / 23.7 KB | 11.0 / 9.9 KB |
| Rust kernel `bgprob.wasm` / `bgprob-simd.wasm` | 20.0 / 20.7 KB | |

## Pyodide

- **Self-hosting**: `lab/port-eval/pyodide/build.py` downloads the pinned Pyodide release from npm (checksum from the registry), the NumPy and OpenCV wheels (checksums from the lock file), trims the lock file to the packages needed, removes OpenCV's Haar cascades, and zips our package. The result is a folder of static files, all same-origin; no COOP/COEP headers are needed (single-threaded). The largest file (OpenCV) is well below GitHub Pages' limits.
- **Worker**: Pyodide needs a *module* worker. Load it during idle time after page load, so the first detection does not pay for the start-up.
- **Speed**: Pyodide's OpenCV is built without SIMD and threads (`-Oz`), so filters are much slower than native, while LSD, grabCut and findContours are close. Memory snapshots, which would cut start-up, are still private API.
- **Our own OpenCV**: `scripts/pyodide/build_opencv.sh` builds `recipes/opencv-python-headless` (derived from the opencv-python recipe of pyodide-recipes, MPL-2.0) with `pyodide-build` 0.39 and Emscripten 5.0.3, the versions of Pyodide 314.0.8: the `opencv-python-headless` 5.1.0.95 sdist, only `core`, `imgproc`, `geometry` and the Python bindings, no image or video I/O, wasm SIMD (`CV_ENABLE_INTRINSICS=ON`, `-msimd128`) and `-O3`. About 11 minutes with 2 jobs (5 GB RAM). Lessons: the NumPy headers must come from Pyodide's own NumPy wheel; the typing-stub generator fails on a trimmed module list, so a recipe patch makes the stubs optional; Pyodide's default `-O2 -fPIC` leaves `cvtColor` and u8 `GaussianBlur` 1.5–3× slower than the same code in opencv.js, `-O3` closes that. Not included: `imread`/`imencode` and `inpaint` (the pipeline in Pyodide gets pixels from the page; `bleed` would need `photo`). A version update is one edit of `meta.yaml` (version, URL, sha256) and a rerun.
- **Using opencv.js from Pyodide instead** (like onnxruntime-web) was measured and rejected: the pipeline moves ~0.8 GB into OpenCV and ~0.65 GB out per photo (full-resolution `cvtColor`, `Scharr`, `GaussianBlur`, `remap`), and every byte would be copied between Pyodide's and opencv.js's separate wasm memories (≈ 0.7–1 s per photo), more than SIMD gains. The 235 cv2 calls per photo, 151 of them on tiny arrays, cost < 1 ms together, so vendoring small OpenCV functions would not help either. Building OpenCV into Pyodide's memory, as above, avoids both.
- **Where the time goes** (cProfile, own time per photo, CPython → Pyodide with our OpenCV): `candidates.sample` 0.57 → 1.33 s (bilinear gathers, 885 calls), `ufunc.reduce` 0.20 → 0.43 s (91,700 calls on tiny arrays), `remap` + `cvtColor` 0.07 → 0.50 s (CPython uses 12 threads), geometry helpers called thousands of times ~0.4 → ~0.8 s; linear algebra is negligible. NumPy's large elementwise operations are only 1.3–1.6× slower than native, so a SIMD or BLAS build of NumPy has little to win (NumPy has no wasm32 SIMD kernels anyway). On wasm32 NumPy's index type `intp` is 32-bit: int64 index arrays cost a conversion per gather (118 vs. 97 µs) and int64 `clip` is 3.4× slower than native. So `sample` uses `intp` indices and clips each axis once (bit-identical; `sample` 1.25 → 1.06 s per photo in Pyodide, full pipeline −4.6% in Pyodide and −3.7% in CPython). float32 weights gained only 1–2% and were dropped; a vectorised `line_quads` would save another 4–6% (evaluated in `lab/port-eval/py/line_quads_vec.py`, not integrated).
- **Models**: Python `onnxruntime` does not exist for Pyodide; the route is onnxruntime-web. The browser detection runs depth before the pipeline (its map goes in), the text detector after it (its probabilities go in), and TEED, which the occlusion step calls in the middle, through `pyodide.ffi.run_sync` (JSPI; without it the edge filter is skipped and noted).
- **OpenCV version**: Pyodide 314.0.8 ships OpenCV 4.11 (4.14 is in pyodide-recipes, not yet released), so it inherits the 4.x bend difference below; our own build avoids it.

## The JS port on opencv.js

- **Build**: `lab/port-eval/wasm/build_opencvjs.sh` builds OpenCV 5.1 with emsdk 6.0.9, a whitelist of the functions used (`opencv_js.slice.config.py`), and separate `.js` + `.wasm` files, with and without SIMD. The official opencv.js lacks a usable LSD (the factory is not bound) and Subdiv2D; a small template patch (`cv::segmentation`) was needed for OpenCV 5.1 with a small whitelist. emsdk keeps one `upstream/` folder per checkout, so after building the Pyodide OpenCV (Emscripten 5.0.3) run `emsdk install 6.0.9` again before rebuilding opencv.js.
- **Binding quirks**: LSD is `new cv.LineSegmentDetector(mode)`; Canny on given derivatives is `cv.Canny1`; in Node the module comes as a Promise; every `Mat` must be `delete()`d.
- **Bit-level hazards met while porting** (each one would silently break parity): `np.random.default_rng(seed).choice` (SeedSequence + PCG64 + Lemire's bounded integers, and a different sampler than `permutation`; ported bit-exactly in `nprandom.mjs`); float32 arithmetic and NEP 50 promotion (`Math.fround` everywhere it matters); `np.exp` on float32 is a SIMD approximation; `argsort` is not stable; `eigh`'s sign; equal scores whose order depends on the last bit. The remaining noise (a few LSD segments, ≤ 1.3 px) comes from LSD in wasm vs. native, not from the port: Pyodide shows exactly the same.
- **Build system**: written as ES modules with JSDoc types. `npm run build` (Vite library mode) emits ESM for a library and an IIFE that a classic `<script>` can load; opencv.js stays a separate runtime file. `npm run check` runs `tsc --checkJs`. Pitfall: `new URL('literal', import.meta.url)` makes Vite inline the referenced file as base64 in library mode.

## Keeping a port in sync

Python stays canonical. Two guards, both in this repo's lab. Since December 2026 they are not part of the standard test run or CI, because the site ships the Python pipeline in Pyodide and not the JS port; run them with `uv run pytest lab/port-eval/tests` when working on the port:

1. **Golden fixtures per stage**: Python writes the intermediate results of a synthetic scene (`lab/port-eval/fixtures/slice-synthetic.json`: probe values of every signal, segments, lines, contours, top candidates); a pytest fails when they are stale (`UPDATE_PORT_FIXTURES=1` rewrites them), and `node --test` checks the port against them with documented tolerances. On real photos the same comparison runs via `bench/report.py`. This is the pattern `tests/fixtures/{bend,bleed}-fixtures.json` already uses.
2. **Port map**: `lab/port-eval/opencvjs/portmap.json` maps each ported Python function (and module constants) to its JS function, with a hash of the Python function's normalised AST (comments, docstrings and formatting do not count). `lab/port-eval/tests/test_portmap.py` fails and names the JS function to review when a ported function changed; `python3 lab/port-eval/py/portmap.py --update` acknowledges the review. Tried once: changing `EDGE_UNIT` in `signals.py` fails the test naming the JS side; a docstring change passes.

Fixtures catch behaviour drift that the port map cannot see (e.g. a changed OpenCV); the port map catches changes the fixtures do not exercise. Together they flag drift on both sides (for a port that ships, run them in CI). LLM-assisted porting fits this loop well: the oracle is the Python on real inputs, never a ported test suite.

## WebAssembly as a performance target

A CPU profile of the JS slice puts 77% of the time in `computeSignals`, a third of that in grabCut, which runs in OpenCV's wasm. The hottest pure-JS loop is `background_probability`'s per-pixel distance + logistic (5–10%). As a Rust kernel (`lab/port-eval/wasm/bgprob`, plain exports, no wasm-bindgen) it is 1.5× faster scalar and 2.4× with simd128, within 1 ulp, and parity on all photos is unchanged; the slice gains about 5%. The opencv.js SIMD build gains nothing measurable on the slice (1.23 vs. 1.29 s in Chromium). So for speed, the levers are doing less work (smaller grabCut input, fewer passes) and threads (which need cross-origin isolation: `coi-serviceworker` on GitHub Pages), not moving our own code to wasm. A Rust or C++ core as the single source for all languages is blocked by OpenCV: there is no working opencv-rust for wasm32, and no pure-Rust LSD + grabCut.

## Models in JS

All five ONNX files (TEED edges, PP-OCRv4 det/rec/cls, Depth Anything V2 small q8) load and run unchanged in onnxruntime-web 1.31.1 (wasm execution provider); depth at 518×518 takes ~5.7 s single-threaded in Node. Both routes use them the same way: the JS port calls onnxruntime-web directly, Pyodide through the JS bridge.

## GPU in the browser (WebGPU)

**Rule:** the browser build always runs by default with Pyodide and WebAssembly, without a GPU, a server or a further download. Whatever is added for a GPU is off by default and falls back to WebAssembly. This also holds for settings of the Python side such as `CS_DEVICE`, which the browser must never notice ([test](../tests/python/test_models_device.py)).

As of 2027-01-01, WebGPU is possible for the models, and not worthwhile for NumPy and OpenCV:

| Part | State | For us |
| --- | --- | --- |
| **onnxruntime-web** | WebGPU backend, also in a worker | Candidates are the models that take long on one CPU thread: drawing (4.5–19 s), upscaler (about 1 s per tile), U²-Net, and ISNet with other weights. |
| **Download** | Its WebGPU build has a WebAssembly file of 28.8 instead of 14.9 MB | Only as an extra download for those who switch it on. |
| **8-bit models** (depth, SlimSAM, the browser's ISNet) | Other projects report them slower than on the CPU, some with wrong results | Stay on WebAssembly, or get a 16-bit copy (ISNet about 88 instead of 44 MB). |
| **16-bit models** (drawing) | Run only where the GPU and the browser have `shader-f16` | Needs a check, and a fallback. |
| **Browsers** | In workers: Chrome and Edge from 113, Firefox from 141 on Windows, not by default on Linux and Android. Safari from 26, which is not a focus | Never for everyone. |
| **NumPy** | None in NumPy or Pyodide. WgPy, a similar library, has had no commit since March 2025 | No: the time goes into tens of thousands of calls on tiny arrays, which a GPU makes slower. |
| **OpenCV** | No backend found; the [pull request](https://github.com/opencv/opencv/pull/18066) for its network part was closed unmerged in November 2026 | No: own shaders for `remap` or filters would be a second code base with other rounding. |

It comes in only if it fits in seamlessly; without it nothing is missing, and the target to optimize for stays WebAssembly on phones. **Parked** after the [trial](../lab/webgpu-eval/README.md): in Firefox on Windows the drawing model failed on the GPU, and the browser then gave out no GPU at all until it was restarted. Of four small models only the upscaler was clearly faster (4×), the others 1.2–1.5× and slower in their first run.

## Java

Details: [`lab/port-eval/java/README.md`](../lab/port-eval/java/README.md).

- **JEP** (CPython embedded through JNI) runs the unchanged pipeline with identical results on all 23 photos and about CPython's speed (4.15 vs. 3.7 s; the JEP venv uses Ubuntu's Python 3.12.3, the reference uv's 3.12.13); Java hands over the pixels as a NumPy array. It needs a native CPython plus wheels per platform, and `libpython` must match the one JEP was built against.
- **GraalPy** has NumPy wheels (works, same RNG) but no OpenCV wheels; building OpenCV for it is hours with an uncertain outcome and would still be native per platform.
- **Native port**: bytedeco `opencv-platform` (latest 4.14.0-1.5.14) exposes the full OpenCV C++ API. The JS port's structure carries over almost line by line, with the same fixtures and port map. Note: OpenCV 4.14, so the same `remap` difference as below until bytedeco ships OpenCV 5. ONNX Runtime Java (1.32.0) covers the models.

## Dependency versions

`pyproject.toml` only sets minimums (`opencv-python-headless>=4.10`); `uv.lock` resolves the latest (OpenCV 5.1.0.95, NumPy 2.5.5, Pillow 13.0.0, onnxruntime 1.32.0), and `scripts/regression.py check` passes all 23 photos with it. With OpenCV 4.11 or 4.14, two confirmed photos fail (image05 by 4.1 px, image09 by 5.6 px). The cause, isolated stage by stage: `cv2.remap` with `INTER_CUBIC` and float maps quantises the sampling position to 1/32 px in 4.x but not in 5.x. The rectified image feeds `measure_bend`, whose choice flips on image09. Rounding the maps to 1/32 px in 5.1 reproduces 4.14 to ±1 grey level. Timing differences between the versions are small (see the CPython rows above).

Recommended: raise the minimum to `opencv-python-headless>=5.1`, since the regression set is only correct with it. Optionally make the bend choice less sensitive to sub-pixel resampling, which would also make Pyodide's own OpenCV 4.11 and a bytedeco port (4.14) agree.

## Follow-up plan (sketch)

1. Raise the OpenCV minimum to 5.1 (or make `measure_bend` robust to resampling, then keep 4.x).
2. **Done** (the bundle in `dist/offline/` from `scripts/build_offline.py`, copied into `dist/web/` at the root rather than `dist/web/pyodide/` only, since onnxruntime-web and the models come along; the engine runs the models as steps around the pipeline: depth before it, text detection after it, TEED inside it through JSPI). The sketch was: in-browser detection in the picker via Pyodide with our OpenCV 5.1 build: `build.py`, `build_opencv.sh` and the recipe move from the lab to `scripts/` (the wheel built in CI or committed as a release asset, since the build takes ~11 minutes), the bundle is copied into `dist/web/pyodide/` after the Vite build (generated and large, so not in `src/web/public/`), a module worker (`src/web/detect/worker.js`, `new Worker(new URL(…, import.meta.url), {type: 'module'})`, which works unbuilt and built) loads it on demand, and the app's service worker caches it on first use (a Workbox `runtimeCaching` rule, sketched in `vite.config.mjs`). The `/api/detect` bridge stays as the fast path when a local server runs.
3. Grow the JS port stage by stage behind the fixture + port-map guards (rectify, refine, bend next), with the custom opencv.js build in CI. `src/web/` is on the Vite build; a library build of the port can become another Vite config or mode.
4. Speed of the pipeline itself, for every runtime: scoring many candidates per call instead of thousands of small calls, a smaller grabCut input (`np.intp` in `candidates.sample` is done). Guarded by `scripts/regression.py check`, since it changes the reference.
5. Speed for the JS path: then threads via `coi-serviceworker`, before any more of our own wasm.
