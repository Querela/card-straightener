# Plan 46: tests side by side, and only those that a change touches

Prompt: [46-prompt.md](46-prompt.md). Status: **done**, see [Outcome](#outcome). Branch `plan/46-test-runs` from `main` (a2c9107), in the main working directory. Phase commits; at the end I ask how to merge.

## Progress

- [x] 0. Branch, plan and prompt stored
- [x] 1. Runner: parts, side by side, result file, resume
- [x] 2. `--changed`, test of threads
- [x] 3. Trial of threads
- [x] 4. Longest file
- [x] 5. Before and after; the Python parts measured again. Open: the browser checks, on a quiet computer ([todo.md](todo.md#tests-evaluation-and-build))
- [x] 6. Finish

## Context

`scripts/run_tests.py` runs everything one after the other. The Python files alone take about 6 min (sum of `tests/resources.json`, 2026-12-28, idle computer), of which `test_cards.py` is 104 s. Sessions work around this by hand: the plan 44 session is running two hand-made pytest halves right now. The measured needs exist, but no program reads them, and they are already out of date (`test_prints.py` is missing).

Goal: shorter waits while iterating, without overloading the computer (6 GB, often shared with training or another worktree), with numbers that say themselves when they are outdated.

Findings that shape the design:

- **CI does not use `run_tests.py`** (it calls `uv run pytest`, `npm test` and the browser checks directly). It stays exactly as it is.
- **Free memory cannot be assumed.** Now: 1.9 GB available, swap full, load 7 from plan 44. So the runner looks at the live state, not only at the table.
- **Selecting by imports helps only partly.** A change in the pipeline's core reaches 16 of 25 files (342 of 360 s), so there the gain must come from running side by side. For line art (208 s), icons (239 s), `bleed` (2 s) or web-only changes it saves much.
- **Files are independent:** they write to `tmp_path`, and the browser checks use free ports and temporary folders.

Decided with the user: extend `run_tests.py` itself; browser checks only on request; work in the main directory.

## Usage

```bash
# everything as today (lint, Python, web, unused code), side by side as far as the computer allows
uv run scripts/run_tests.py
# only what the changes since main can affect, including uncommitted ones
uv run scripts/run_tests.py --changed
# parts by a piece of their name
uv run scripts/run_tests.py cards lineart
# with browser checks (also with --changed), or one by name
uv run --group e2e scripts/run_tests.py --browser
# what would run, why, and what it needs
uv run scripts/run_tests.py --changed --list
# one after the other
uv run scripts/run_tests.py --jobs 1
# only what the last run left open: not run, failed or interrupted
uv run scripts/run_tests.py --resume
# wait up to 2 hours for free memory instead of 5 minutes (for a run in the background)
uv run scripts/run_tests.py --resume --wait 2h
# with as many threads as the libraries want, as users and CI have it
uv run scripts/run_tests.py --threads default
```

pytest options (`-k bleed`, `-x`) still work: they run in a single pytest process as today, so documented calls such as `UPDATE_BLEED_FIXTURES=1 … -k bleed` do not change.

## Design

**`scripts/test_parts.py` (new):** what a part is. `parts()`, `BROWSER`, `processes()`, `memory()` and the loading of the table move here from `scripts/measure_tests.py`, so that measuring and running share one list and the same thread settings.

**Threads.** By default every part gets `OPENBLAS_NUM_THREADS=1` and `OPENCV_FOR_THREADS_NUM=<n>`. `n` comes from the trial below; a part may have its own value if the trial shows a need (`test_icons`, `test_lineart`).

**Are more threads still covered?** Yes, in three ways, as fewer threads locally must not hide a problem that users have:

- **CI** sets no limit, so every push tests with the default threads of the libraries.
- **`--threads default`** does the same here. It is part of step 5, and the rule for changes to the versions of OpenCV or NumPy and to code that uses threads itself.
- **A new small test**, `tests/python/test_threads.py`: one synthetic scene through the detection and one card through line art, in processes of their own with 1 and with several threads (at least 4, also where fewer cores exist). Corners must agree within 0.01 px (the limit that the regression check reports) and the drawing within the 0.02 % of its reference test. It runs everywhere, CI included, as a normal pytest file.

A first probe: OpenCV obeys the variable (1, 3, 12 threads), and eight basic operations (blur, Sobel, perspective warp, bilateral filter, least squares, SVD …) gave bit-identical results with 1, 3 and 12 threads. The whole pipeline is not tried yet. If the new test finds a difference, that is a finding of its own, and I report it before going on. This is about threads *inside* the libraries; simultaneous requests to the backend have their own tests already (`test_concurrent_saves_keep_every_record`), which the limits do not touch.

**Starting a part.** Longest first, and a part starts only if:

1. **Memory:** its `memory_mb` fits into `MemAvailable`, minus a reserve of 700 MB, minus what the running parts are still expected to take (table value less present use).
2. **Processor:** its cores fit into those that are free now, from `/proc/stat`. Processes with a raised nice value (training) count half, since tests take precedence over them. One part may always run.
3. **Large parts (over 1 GB):** a lock file shared by all worktrees of the user, so that never two run at once, also not with another session.

If a part does not fit, the runner says what it waits for. If memory does not suffice for 5 min with nothing of its own running, the part is reported as **not run**: neither a crash of WSL nor a silent gap. `--wait` sets another limit.

**Result file and `--resume`.** The runner writes `out/tests/last-run.json` (not in git, one per worktree) after every finished part, so it is also right after Ctrl+C or a crash:

```json
{ "format": 1, "state": "incomplete", "exit_code": 75, "resume": "uv run --group e2e scripts/run_tests.py --resume",
  "code": "a2c9107+5e1f…", "threads": "limited", "started": "…", "ended": "…",
  "parts": { "python/test_cards": { "status": "passed", "seconds": 98.2, "memory_mb": 402 },
             "e2e_lineart/backend": { "status": "not_run", "reason": "memory", "needs_mb": 2298, "free_mb": 1210 },
             "python/test_picks": { "status": "failed", "passes_alone": false, "log": "out/tests/python-test_picks.log" } } }
```

- **Status:** `passed`, `failed`, `not_run`, `interrupted`. **Exit codes:** 0 all passed, 1 something failed, 75 nothing failed but parts were not run ("try again later"). A script or session can decide by these alone, without reading the text; `--json` prints the file at the end.
- **`--resume`** runs what is not `passed` and keeps the options of that run. `code` is the commit plus a hash of all changes: if the code has changed since, earlier passes no longer count, so all parts of that run start again, and it says so. A result is therefore never put together from two states of the code.
- **Scheduling:** `--resume --wait 2h` in the background starts each part as soon as there is room and ends when all are done; a session is told when it ends. No service or cron job of its own; if one is wanted later, exit code 75 and `--resume` are enough for it.

**Output.** One line per finished part (name, seconds, passed), the full output only of failed ones, the present summary line at the end with the total time. Ctrl+C ends all children. A failed part is run once more alone; the result is still *failed*, but it says "passes alone", which marks a timing problem (rule in the code style guide: find the cause).

**`--changed`.** Files from `git diff` against the merge base with `main`, plus uncommitted and new ones.

- Python: from the import graph (`ast`, all imports, also those inside functions), so a part runs if it reaches a changed module.
- Not visible in imports: a short table in `test_parts.py`, e.g. `scripts/ablation.py` → `test_ablation`, `src/web/lib/maker.js` → `test_lineart`, `src/web/lineart/` → `test_lineart_page`, `third-party.json` → `test_third_party`, `tests/fixtures/`.
- Only documentation: lint and nothing else. **Any file without a rule: everything.** Unsure means run.
- It is for iterating. Before a commit that ends a phase, the full run remains the rule.

**Keeping the table current.** The runner looks at its parts anyway, so at the end it names those that are missing, or that need over 25 % and 50 MB more memory than recorded, with the command to measure them again. It changes no file in git itself. A missing part counts as 600 MB and 2 cores. `measure` without names already measures everything missing.

## Steps

0. Branch `plan/46-test-runs` from `main`; store plan and prompt, row in `docs/plans/README.md`. The open session file in `.ai/sessions/` is left alone.
1. `test_parts.py`, the runner, `--list`, `--jobs`, names, lock, result file, `--resume`, `--wait`. Tests with invented parts and memory values.
2. `--changed` with its table and tests; `test_threads.py`.
3. **Trial of threads:** 1, 2, 3, 4 and unlimited on `test_cards`, `test_lineart`, `test_icons`, `test_picks`; seconds and processor seconds.
4. **Longest file:** `test_cards.py` (104 s) limits every parallel run. Look with `--durations`; if a few tests dominate, split the file (the `grid` fixture stays with its users) or make scenes smaller only where the test checks the same.
5. Measure all parts again with the chosen threads. Compare the full run before and after, and run everything once with `--threads default`.
6. Docs, `todo.md` (delete the item of plan 39), version unchanged (tooling only), outcome; then ask how to merge.

**Load:** steps 0 to 2 need only light tests. Steps 3 to 5 need a quiet computer, or their numbers are wrong and they slow down plan 44: I check for its training first, and if it is still running I stop after step 2 and tell you, instead of measuring beside it.

**Time:** writing the code takes me a few minutes. A full measurement takes about 13 min (noted in the README), the thread trial about 10 to 15 min (sum of the four files over five settings). Expected gain, to be confirmed in step 5: Python from about 6 min to 2 to 2.5 min on an idle computer, limited by `test_cards.py` until it is split; little or no gain while a training runs.

## Files

- New: `scripts/test_parts.py`, `tests/python/test_run_tests.py`, `tests/python/test_threads.py`, `docs/plans/46-test-runs.md`, `46-prompt.md`
- Changed: `scripts/run_tests.py`, `scripts/measure_tests.py`, `tests/resources.json`, maybe `tests/python/test_cards.py`
- **So that new sessions know it:** `CLAUDE.md` (section Checks: `--changed` while iterating, full run before finishing, do not start pytest halves by hand, exit code 75 means `--resume --wait` in the background), `docs/code-style-guide.md` (section Tests, replaces "two at a time"), `README.md` (script table, typical loop), and my memory note on limited memory
- Unchanged: `.github/workflows/`, `pyproject.toml` (no new dependency such as pytest-xdist: it knows nothing about memory, and spreads single tests over processes, which builds the module fixtures several times)

Merging with plan 44 is easy: it does not touch the runner. Its new `test_finder.py` is reported as missing in the table and measured then.

## Verification

- Unit tests for the choice of the next part (memory, cores, large ones, nothing fits, missing entry) and for `--changed` (pipeline module, line art, web only, docs only, unknown file).
- `--changed` against reality: for some modules, compare its choice with the test files that load them at run time (`sys.modules` after the run); none may be missing.
- The same number of tests passed and skipped as `uv run pytest`, and a deliberately failing test gives a non-zero exit code and its output.
- Resuming: after an invented lack of memory, after Ctrl+C, and after a change of the code (everything again); exit codes 0, 1 and 75; the JSON file is valid at every moment.
- Two runners at once with a large part each: the second one waits.
- Full run three times in a row side by side, without failures; lowest `MemAvailable` noted.
- `uv run pytest`, `npm test` and `npm run check` directly, as CI does.

## Outcome

Built as planned. Times from the night of 2026-12-29, with nothing else running on the computer:

| | One after the other (sum of the parts in `tests/resources.json`) | Side by side |
| --- | --- | --- |
| All but the browser checks (32 parts) | 391 s | 159 s |
| With the browser checks (51 parts) | 804 s | 407 s, at least 1.9 GB stayed available |

Earlier the same day, beside work of plan 44 in the other worktree, the run without browser checks took 171 to 233 s, and 473 s one after the other.

What was decided or turned out on the way:

- **Threads:** OpenBLAS waits actively, so its threads only cost on small matrices. With one, `test_icons` needs 9 instead of 141 s of processor time and is faster, `test_cards` 119 instead of 191 s. Side by side the complete run took 283 s with the default threads (measured beside plan 44). For OpenCV 1 to 4 threads made little difference; 2 were chosen. No part needs a value of its own.
- **Results do not depend on the threads:** outline, straightened card and line drawing were identical to the bit with 1 and 4 threads (`test_threads.py`).
- **More at once is not proportionally faster:** side by side the larger parts take about 2.4 times as long as alone, also on the quiet computer. The parts share the way to the memory: a plain computing loop takes 1.3 times as long with six at once, one that works on large arrays 5.7 times.
- **Six at once stay the default** (2026-12-30, quiet computer, without browser checks): 181 s with `--jobs 3`, 169 s with 4, 149 and 159 s with 6, 155 s with 8. Three at once need a third less processor time than six (12 instead of 18 min) for about 27 s more, so `--jobs 3` suits a computer that is shared with other work.
- **`test_cards.py` is split:** choosing and extracting is in `test_cards_choice.py`. No test was changed.
- **`--since REF`** came in addition: on a long branch, `--changed` soon means everything. `--since HEAD` takes only what is not committed.
- **The rules of `--changed` were checked** by recording which files of the project every test file really opens. This found missing rules and too wide ones. Three files put all sources into the zip for the browser without using the code; they do not count as users of them.
- **Large parts** begin at 1.2 instead of 1 GB and are preferred, since they run one after the other and were left at the end.
- **Interrupting:** two signals in a row stopped the ending of the parts, so a browser went on alone and the run counted as passed. Signals now only set a flag.
- **The state of the code** is a hash of the contents without documentation and notes, not commit plus changes: a commit in between does not make results invalid.
- **The types** (`npm run check`) are part of the complete run, as they take 1 s.
- `measure_tests.py` measures with the same few threads. All 51 parts were measured again on the quiet computer in 13 min. Memory changed little; the seconds of most larger Python parts are less than half of those measured beside plan 44.
