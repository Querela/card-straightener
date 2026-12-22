# Plan 14: faster `candidates.sample` (intp indices, float32 weights)

Prompt: [14-prompt.md](14-prompt.md) (the speed item of plan 13 in [todo.md](todo.md)). Status: **done** (2026-12-22). Branch: `plan/14-sample-speed`.

## Progress

- [x] 0. Branch `plan/14-sample-speed`, plan stored (this file, the prompt, README row, todo section)
- [x] 1. Baseline: outputs and timings before the change (CPython, Pyodide), profile, `sample` micro-benchmark
- [x] 2. `np.intp` indices, each axis clipped once (bit-identical)
- [x] 3. float32 inside `sample`, float64 result: measured, passes the check, **dropped** (1–2% gain, the user chose to keep `sample` bit-identical)
- [x] 3b. Vectorised `line_quads` (added on request): evaluated in the lab (`lab/port-eval/py/line_quads_vec.py`), **not integrated** (the looped version is easier to understand)
- [x] 4. The lab port (no change needed), docs, outcome, then ask how to merge

**Resume here:** the work runs in the git worktree `../card-straightener-plan14` (branch `plan/14-sample-speed`; `dist/`, `out/`, `.models/`, the example photos are symlinks into the main tree, `lab/port-eval/node_modules` into the plan 13 worktree (main's lacks `@types/node`, so `npm run check` fails there until `npm install`), `.gitignore` is a copy because it is untracked), so the main tree's uncommitted `todo.md` edits stay untouched. Baseline outputs: `out/port-eval/before/` (CPython) and `before-pyodide/` (Pyodide cv51, Node), timings in `out/port-eval/results/before*.jsonl`, profiles `out/port-eval/p14-profile-*-before.json`; plan 13's outputs are kept in `out/port-eval-plan13/`. Micro-benchmark: `lab/port-eval/py/sample_bench.py` (CPython) and `bench/pyodide-sample.mjs` (Pyodide), all variants side by side. All phases done; only the merge is open (see Outcome). Findings:
- Measuring: sequential runs on this machine (WSL) vary by 10–15% from run to run, even in code this plan does not touch (grabCut 0.38 → 0.48 s between two profiles), more than the whole gain. End-to-end numbers therefore come from `lab/port-eval/py/sample_ab.py` (and `bench/pyodide-sample-ab.mjs`): the full pipeline with two `sample` variants alternating photo by photo in one process, 3 rounds, median per photo. This worktree's venv is Python 3.14 (main's is 3.12); both sides of every comparison use the same one.
- Phase 2 (`np.intp`, each axis clipped once): outputs bit-identical to the baseline on all 23 photos in CPython and in Pyodide (`report.py --ref before` / `--ref before-pyodide`: all zero). Micro-benchmark (µs per call, int64 → intp; field 2 channels, 3,000 points / gray / Lab 400 points): CPython 574 → 415, 220 → 158, 150 → 109; Pyodide 1180 → 777, 652 → 471, 329 → 211. Full pipeline (A/B): CPython 101.4 → 97.6 s for the 23 photos (−3.7%, median ratio 0.961), Pyodide 154.9 → 147.8 s (−4.6%, 0.958).
- The port map's AST hash depended on the Python version (`ast.dump` leaves empty fields out since 3.13), so `lab/port-eval/tests/test_portmap.py` failed under 3.14 with the map written under 3.12; `portmap.py` now dumps with `show_empty=True` on 3.13+, and both versions agree. The JS `sample` needed no change for phase 2 (a per-point loop, same order and weights).
- Phase 3 (float32 weights and sum inside `sample`, float64 result), measured with the package changed and as `sample_bench` variants: `scripts/regression.py check` passes (worst image10, 0.05 px, 0.003% of the diagonal; all others at the references' 0.01 px rounding), `scripts/benchmark.py` unchanged (12 real photos, mean 0.09%, all within 1%), against the baseline only image10's bend moves (0.02 px) and all candidate scores agree to 5 digits. But the gain is small: full pipeline (A/B against intp) CPython −2.1% (median ratio 0.987), Pyodide −0.9% (0.984); a float32 result (no final cast) is no faster (CPython −1.9%). The casts to float32 cost about what the narrower arithmetic saves at these sizes (a few thousand points). The user chose to drop it: `sample` stays bit-identical to plan 13, and the JS port needs no float32 rounding (`Math.fround`).
- Phase 3b (vectorised `line_quads`, added on request after a mock-up): all pairs of major lines and all pairs of pairs as index arrays (`np.triu_indices`, which keeps `itertools.combinations` order), the rules of the loops as masks, the corners via an array version of `geometry.intersect`, `_valid_quad` and the pre-score on all quads at once, a stable sort like `list.sort`, and `order_corners` only for the kept quads. Same quads in the same order on 23/23 photos (13,447 quads, bit-identical) in both runtimes. Per photo: CPython 198 → 31 ms (6.3×, ≈ 4% of the full pipeline), Pyodide 490 → 69 ms (7.1×, ≈ 6%). Not integrated: the user finds the looped version easier to understand; the code stays in the lab as a reference (`py/line_quads_vec.py`, `bench/pyodide-line-quads.mjs`).

## Context

Plan 13 (phase 5c, `docs/porting.md`) profiled the full pipeline: `candidates.sample`, the bilinear sampler used by `score_quad`, `refine`, `corners` and `pipeline` (885 calls per photo), is the top function by own time: 0.57 s in CPython, 1.33 s in Pyodide (2.5× slower there). Two causes were measured: on wasm32 NumPy's index type `intp` is int32, so the int64 index arrays `sample` builds cost a conversion on every gather (118 → 97 µs) and int64 `clip` is 3.4× slower than native; and the weights are float64 while every sampled image is float32. The user chose only these two changes for now (no batch scoring, no `line_quads`/`complete_side` work), and allowed tiny numerical changes as long as `scripts/regression.py check` (0.01 px on the 23 photos) and the benchmark pass.

Goal: the same detection, faster in every runtime (CPython, Pyodide), with `sample` as readable as today.

## Work setup (resumable, see memories)

- The main tree has the user's uncommitted edits in `docs/plans/todo.md`: work in a git worktree `../card-straightener-plan14` on branch `plan/14-sample-speed` from `main`, with symlinks for `dist/`, `out/`, `.models/` and the example photos (as in plan 13), so the user's working tree is untouched.
- Phase 0: store this plan as `docs/plans/14-sample-speed.md` (Progress checklist + Resume here), the prompt as `14-prompt.md` (the question and both answers), a README row "in progress", a `## 14 — …` section in `todo.md` (on the branch). Commit.
- Each phase ends green and is committed on its own; at the end ask how to merge (squash / `--no-ff` / user merges).

## Phases

### 1. Baseline
- `uv run python lab/port-eval/baseline.py --variant before --repeat 3` (slice + full JSON per photo, CPython timings) and `uv run python lab/port-eval/py/profile_full.py` (CPython profile); Pyodide: rebuild the bundle with the current source (`python3 lab/port-eval/pyodide/build.py --opencv-wheel dist/port-eval/pyodide-build/dist-O3/<whl> --out pyodide-cv51`), then `PYODIDE_BUNDLE=pyodide-cv51 node lab/port-eval/bench/pyodide-profile.mjs` and `node lab/port-eval/bench/run.mjs pyodide --build pyodide-cv51 --repeat 3`.
- A small micro-benchmark of `sample` alone (3,000 points on a 1024×768×2 float32 field, as in `score_quad`), in both runtimes.

### 2. `np.intp` indices (bit-identical)
In `src/card_straightener/candidates.py` `sample`:
- `x0`, `y0` as `np.intp` (int32 on wasm32, int64 elsewhere) instead of `np.int64`.
- Clip each axis once (`x0`, `x0 + 1`, `y0`, `y0 + 1` and their in-bounds masks) instead of once per corner: 4 `clip` and 2 mask computations instead of 8 and 4. Same values, fewer NumPy calls.
- Check: outputs identical to the baseline (`python3 lab/port-eval/bench/report.py --ref before --variants after-intp`: zero differences in slice and full), plus `uv run pytest`. Measure (CPython, Pyodide), commit.

### 3. float32 inside `sample`, float64 result
- Fractions `fx`, `fy` still from the float64 coordinates (gather positions unchanged); the four weights, the weighted gathers and their sum in float32 (all callers pass float32 images: `Signals.fields`, `refine.GradientField.g`, `corners`' Lab and coverage, depth); one cast to float64 at the end, so every caller gets the same dtype as today and nothing else in the package changes. `sample` is not public API (not in `__init__`, not used by `scripts/` or `web/`).
- Callers today: `score_quad`, `refine` (edge profiles), `corners._support`/`_sharp_support`/colour bands, `pipeline` (border and overhang checks). They multiply the result with float64 normals (promoted anyway) or reduce it (`mean`, `median`); with the float64 result their arithmetic stays exactly as it is.
- Measure the variant with a float32 result too (no final cast); switch only if it is clearly faster, and then note that `corners`' colour means/medians run in float32.
- Expected effects: float32 rounding (~1e-7 relative, ~1e-5 absolute on gradients/Lab) can flip single `across > along` comparisons at equality, so support fractions and scores shift minimally and near-tie candidates could flip (the regression check decides); cross-runtime differences (CPython with SIMD vs. Pyodide) may grow slightly: rerun the plan 13 parity report (`pyodide-cv51` vs. CPython) and record it.
- Check: `uv run python scripts/regression.py check` (all 23 within 0.01 px), the benchmark (`scripts/benchmark.py`, same or better), `report.py --ref before` for the size of the changes (corners, bend, scores), `uv run pytest`. If a near-tie flips a candidate and the check fails, record it and drop this phase (keep phase 2 only).
- Measure, commit.

### 4. The lab port and the docs
- The port map (`lab/port-eval/opencvjs/portmap.json`) flags `candidates:sample`: mirror the change in `lab/port-eval/opencvjs/src/candidates.mjs` `sample` (`Math.fround` for the weights; indices are plain JS numbers already), regenerate the fixture (`UPDATE_PORT_FIXTURES=1 uv run pytest lab/port-eval/tests`), `python3 lab/port-eval/py/portmap.py --update`, `npm test` and `npm run check` in `lab/port-eval`.
- `docs/porting.md`: a short note in the "Where the time goes" bullet with the new numbers; `docs/approach.md` only if it describes `sample`'s numerics.
- Outcome in `14-sample-speed.md` (before/after table: `sample` own time and full pipeline, CPython and Pyodide; the size of the numeric changes), the todo item in section 13 updated (intp/float32 done; batch scoring, `line_quads`, `complete_side` still open), README row "Done". Then ask how to merge.

## Critical files

- Changed: `src/card_straightener/candidates.py` (`sample` only), `lab/port-eval/opencvjs/src/candidates.mjs`, `lab/port-eval/fixtures/slice-synthetic.*`, `lab/port-eval/opencvjs/portmap.json`, `docs/porting.md`, plan files.
- Reused: `lab/port-eval/baseline.py` (`--variant`), `bench/report.py` (`--ref`), `py/profile_full.py`, `bench/pyodide-profile.mjs`, `bench/run.mjs --build pyodide-cv51`, `pyodide/build.py --opencv-wheel`, `scripts/regression.py check`, `scripts/benchmark.py`.

## Verification

- Phase 2: zero differences against the baseline on all 23 photos (slice and full), tests green.
- Phase 3: `scripts/regression.py check` passes, benchmark not worse, differences against the baseline reported (expected ≤ 1e-3 px on corners); `sample` still returns float64 (unless the float32-result variant was chosen and noted); parity of `pyodide-cv51` vs. CPython not worse than in plan 13 (corners 0.30 px, bend 0.13 px).
- `uv run pytest` (includes the lab tests), `node --test 'web/tests/*.test.js'`, `npm test` + `npm run check` in `lab/port-eval`.
- Speed: `sample`'s own time and the full pipeline's median before/after, in CPython and in Pyodide (Node), from the same tools as plan 13.

## Outcome

What changed in the package: only `candidates.sample` (phase 2): `np.intp` indices and each axis clipped once. Its results are bit-identical to before, so no reference, fixture or JS port changed (the port map took the new hash).

| | CPython (3.14, native) | Pyodide (cv51, Node) |
| --- | --- | --- |
| `sample` micro-benchmark, field 2 ch / gray / Lab, µs | 574 / 220 / 150 → 415 / 158 / 109 | 1180 / 652 / 329 → 777 / 471 / 211 |
| `sample` own time per photo (cProfile) | 0.56 s → not measurable (the machine was slower overall during the second profile) | 1.25 → 1.06 s |
| full pipeline, 23 photos (interleaved A/B) | 101.4 → 97.6 s (−3.7%) | 154.9 → 147.8 s (−4.6%) |
| float32 on top (measured, dropped) | −2.1% | −0.9% |
| vectorised `line_quads` (evaluated, not integrated), per photo | 198 → 31 ms | 490 → 69 ms |

Where the build differs from the plan:
- Phase 3 was measured completely but dropped by the user (1–2% for a numeric change); phase 4's JS mirror (`Math.fround`) and fixture regeneration were therefore not needed.
- Added: phase 3b (vectorised `line_quads`, evaluation only), the A/B harness (`py/sample_ab.py`, because sequential runs were too noisy), and a fix to the port map's hash (independent of the Python version).
- The Pyodide parity against CPython was not rerun: phase 2 is bit-identical within each runtime (checked in both), so plan 13's parity stands.

Left open (in [todo.md](todo.md), section 14): scoring many candidates per call in `score_quad`, `complete_side`, and the vectorised `line_quads` if readability is weighed differently later.
