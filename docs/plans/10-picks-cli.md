# Plan 10: picks as CLI input — render from a picked outline, compare with references

Prompt: [10-prompt.md](10-prompt.md). Status: **done** (branch `plan/10-picks-cli`); outcome at the end.

## Progress

- [x] 0. Branch, plan stored (this file, the prompt, README row, todo pointer)
- [x] 1. `picks.py`: loading and matching records; `Result.to_json` with `bend` / `radius_ratio`
- [x] 2. Given outline in `pipeline.process`, `extract_card.py --picks`
- [x] 3. Comparison: metrics, diff mask, overlay, `--compare`, `--results`
- [x] 4. Real examples, docs, outcome
- [x] 5. Ask how to merge back (squash, `--no-ff`, or the user merges): the user merges

**Resume here:** nothing left; the user merges `plan/10-picks-cli` into `main` themselves.

## Context

`extract_card.py` always detects the card itself. The picker's corner JSON (*Save: JSON*), `data/annotations.jsonl` (*Annotate*, reference corners) and the CLI's own `manifest.jsonl` all hold a card outline (quad, since plan 09 also `bend` and `radius_ratio` from the picker), but nothing in Python renders or checks with them (only `benchmark.py` compares corners). The user wants:

1. **Render from picks**: a hand-picked (or earlier) outline rendered by the pipeline's output stage (bicubic + anti-alias, margins, transparency, debug grid, analysis), without detection. Inputs are single JSON (picker download) and JSON Lines (`annotations.jsonl`, `manifest.jsonl`). So yes: with the original images, `manifest.jsonl` can be re-rendered (e.g. another width or margin) without detection, once manifests also record the bend profiles (today only `bend_correction`, the largest displacement per side).
2. **Compare**: what the pipeline reports versus a reference (e.g. a hand-made `annotations.jsonl`): numbers and a debug image/mask showing where the shapes differ. The pipeline's side comes from a fresh run, or from an earlier run's manifest.

Answers from planning: both as `extract_card.py` flags, with the shared code in a new module; the comparison takes the pipeline side from a fresh run by default, or from records (`--results`).

## Work order: branch, resumable phases

Per the memories: work branch `plan/10-picks-cli` from `main`; phases each with green tests and their own commit; **Progress** checklist and **Resume here** line at the top of the stored plan.

0. Create the branch (from `085d0c3`; the README edit of the last session was already part of it). Store the plan files, README row "in progress" and the todo pointer (the *09* item "Python CLI input of a picker record"), and commit.
1. `picks.py` loading and matching, `Result.to_json` with `bend` / `radius_ratio` (section 1). Commit.
2. Given geometry in `pipeline.process` and `--picks` (section 2). Commit.
3. Comparison: metrics, mask, overlay image, `--compare`, `--results` (section 3). Commit.
4. Tests on real examples, docs, outcome (sections 5, 6). Commit.
5. Ask the user how to merge back: squash merge, `--no-ff` merge, or leave it to them.

## 1. Records: `src/card_straightener/picks.py` (new)

- `Reference` dataclass, the outline a record describes, normalised from every source format:
  - identity: `source` (path as recorded), `name`, `sha256`, `size` (the image size the record was made on), `orientation` (picker: `browser` / `pipeline`), `kind` (`picker` / `annotation` / `manifest`), `origin` (file and line, for messages);
  - geometry: `quad` (4×2, TL TR BR BL), `bend` (dict `{size, profiles}` or None), `radius_ratio` (or None).
- `load_records(path) -> list[Reference]`:
  - accepted forms: one JSON object (picker download), a JSON array, or JSON Lines with `#` comment lines (like the picker's `parseCornerFile`);
  - field mapping: `path` (picker, annotations) or `source` (manifest); `size` (picker) or `source_size` (manifest); `radius_ratio`, else the manifest's `metrics.corner_radius`;
  - records without a valid quad are skipped, with a note;
  - for the same image, the last record wins (manifests are appended to on every run).
- `match(refs, images | None, record_file)`:
  - **with image inputs on the command line**: each image gets the reference with its `sha256` (hashed only if a record has one), else with the same resolved path, else the same file name (only when unique);
  - **without image inputs**: each record's path is resolved relative to the working directory, then the record file's folder, then the repository root;
  - unmatched images and unresolved records are reported on stderr.
- Reused helpers: `imageio.read_jsonl` (or the same comment rule), `feedback.rel_path`, and `warp.Bend.from_json` (plan 09).
- `Result.to_json` adds `bend` (`Bend.to_json(card_size)`, only when active) and `radius_ratio` (the radius used for the output). New manifests can then be re-rendered and compared with the bend. With an older manifest that has `bend_correction` but no `bend`, the card is used quad-only, with a warning.

## 2. Render from picks: `--picks FILE` (`pipeline.py`, `scripts/extract_card.py`)

- `Options.given: Given | None`, a frozen dataclass `{quad, bend, radius_ratio, origin}`. In `process` the given outline replaces steps 2–7: it is a photo (not flat), with no signals or candidates. The refinement becomes `Refinement(quad, [], quad, True, "given: <origin>")`, built as in the flat branch.
- **Rotation**: `opts.rotate` still applies on top. The record's corner order already contains any earlier rotation; the help text says so.
- **Bend**: `Bend.from_json(given.bend, size)`, rescaled to `--width`.
- **Skipped**: the border snap, alignment and corner anchor. A picked outline is final.
- **Still run**: `evaluate_corners` as a diagnostic. The radius is `given.radius_ratio`, else the measured one (`card_radius`), else the standard.
- **Analysis**: as usual (metrics, warnings, layout, occlusion if requested), plus an info warning `given` ("outline from FILE, no detection").
- **Size check**: if the record has a `size` and the loaded image differs, it raises a `ValueError` naming both sizes and the record's `orientation`. This catches photos whose EXIF rotation differs between browser and pipeline.
- **`extract_card.py --picks FILE`**: images come from the inputs (now `nargs="*"`, matched by `match`) or from the records' paths. All output options work as before (`--width`, `--margin`, `--transparent`, `--format`, `--debug`, `--json`, the manifest). The debug grid works as for flat inputs (no signal tiles); tile 1 shows the given quad.

## 3. Compare: `--compare FILE [--results FILE]` (`picks.py`, `debug.py`, `scripts/extract_card.py`)

- **Outlines**:
  - the pipeline's is `OutlineModel.of(result)`, or with `--results` it is built from that record (quad, bend, radius_ratio) without running anything;
  - the reference's is `OutlineModel(quad, size, Bend.from_json(...) or Bend(), radius_ratio or standard)`.
- **Metrics** (`picks.compare(pipe, ref, image_size) -> dict`):
  - corners: `corner_error` (`pipeline.py`, relative to the diagonal, rotation-invariant), plus the per-corner distance in px after the best relabelling;
  - outline: the max and mean deviation, both ways (`outline.deviation`), and where the max is (the side or corner, as in `scripts/regression.py`);
  - area: IoU of the filled outlines, and the px and % of the reference area that is only in the pipeline outline (background taken in) or only in the reference (card cut off).
- **Mask**: `<output>/<stem>_diff.png` in photo coordinates, single channel: 255 = only in the pipeline outline, 128 = only in the reference, 0 = both or neither (the convention is documented in the README).
- **Overlay**: `debug.compare_image(...)`, written to `<debug-dir>/<stem>/compare.jpg`, always with `--compare`:
  - the dimmed photo, red where only the pipeline's outline covers it, cyan where only the reference's does;
  - both outlines as thin lines, the metrics as a title;
  - enlarged crops of the 4 corners and of the point of largest deviation below, as in `outline_points_image`.
- **Records**:
  - one JSON line per image in `<output>/compare.jsonl` (source, reference origin, metrics, file paths);
  - one line per image on stderr ("compare image07: corners max 1.3 px (0.11 %), outline max 2.1 px at left, IoU 0.9987");
  - a closing summary (median and worst).
  - With a fresh run, the output image and manifest are written as usual, and the manifest record gets the `compare` metrics too.
- `--results FILE`: any record file (`manifest.jsonl`, another annotations file, a picker JSON) is the "pipeline" side. Nothing is run, and the photo is loaded only for the overlay. This compares an earlier run with the annotations in seconds, or two annotation sets with each other.
- `--picks` and `--compare` exclude each other (argparse error).

## 4. Out of scope (to `docs/plans/todo.md`, section *10*)

- `benchmark.py` / `regression.py` taking the outline (not only corners) from these comparisons.
- The picker reading `compare.jsonl` / the diff mask as a layer.
- `regression.jsonl` as an input format (its bend has no card size).

## 5. Tests

- `tests/test_picks.py`:
  - **loading**: a picker JSON object, a JSON array, JSON Lines with comments, a manifest row (`source`, `metrics.corner_radius`, new `bend`), the last-record-wins rule, and records without a quad skipped;
  - **matching**: by sha256, by path, by unique name, and the unmatched report;
  - **given rendering** on a synthetic scene (`synth.make_scene`, as in the existing tests): the given true quad yields the same output as `warp.rectify` with that quad, a given bend is applied after rescaling to `--width`, and a size mismatch raises;
  - **round trip**: from a pipeline result, the key points become a picker-style record (`key_points` → `fit_bend` → `Bend.to_json`, `radius_ratio`); rendering it with `--picks` matches the pipeline's own output (mean absolute difference small, e.g. < 2 grey levels);
  - **compare**: identical outlines give 0 px and IoU 1; a quad shifted by 3 px gives ~3 px and the right side; the mask values are 255, 128 and 0 in the right places;
  - **CLI**: `extract_card.py` via subprocess on a synthetic photo with `--picks`, `--compare` and `--compare --results manifest.jsonl`, checking the files written and `compare.jsonl`.
- Existing tests stay green (`to_json` only gains keys).

## 6. Docs

- **README**:
  - the options table of `extract_card.py` gets `--picks`, `--compare`, `--results`;
  - a short section with the three uses (render a picker JSON, re-render a manifest, compare a run with the annotations) and the diff mask convention;
  - the picker section's JSON note links to it.
- `docs/approach.md`: a short note on given outlines skipping steps 2–7, and on the comparison.
- `docs/plans/README.md`: row 10. `docs/plans/todo.md`: the *09* item is done via 10; a new section *10* holds section 4.
- The plan's outcome section: the measured numbers (see Verification).

## Critical files

- New: `src/card_straightener/picks.py`, `tests/test_picks.py`, `docs/plans/10-picks-cli.md`, `docs/plans/10-prompt.md`.
- Changed: `src/card_straightener/pipeline.py` (`Options.given`, `process`, `Result.to_json`), `src/card_straightener/debug.py` (`compare_image`), `scripts/extract_card.py`, README, `docs/approach.md`, `docs/plans/{README,todo}.md`.
- Reused: `warp.Bend.from_json` / `to_json`, `outline.OutlineModel` / `deviation`, `pipeline.corner_error`, `imageio.read_jsonl` / `load_image` / `save_image`, `feedback.rel_path`, the corner-crop layout of `debug.outline_points_image`, and the part lookup of `scripts/regression.py`.

## Verification

- `uv run scripts/run_tests.py` (all green, plus the new `tests/test_picks.py`) and `node --test web/tests/` (unchanged).
- `uv run scripts/extract_card.py examples --compare data/annotations.jsonl -o $SCRATCH/cmp`:
  - 13 annotated images get `compare.jsonl` rows and `compare.jpg` overlays;
  - image01 should show the known strip at the bottom right (4–12 px, from todo *05*);
  - the corner numbers should agree with `benchmark.py`'s corner error on the same images.
- `--compare data/annotations.jsonl --results $SCRATCH/cmp/manifest.jsonl`: the same numbers without re-running, and much faster.
- `uv run scripts/extract_card.py --picks data/annotations.jsonl -o $SCRATCH/picked`: the 13 cards render without detection, and the manifest has `given`.
- **Picker round trip**: in the picker (bridge on), take image10 with *Adopt* + *Outline*, save it with *Save: JSON*, then run `extract_card.py --picks image10_corners.json --width 750`. Compare with the pipeline's `image10.jpg` (mean absolute difference, and the `--compare` of the two records). Record the numbers in the outcome.

## Outcome

Implemented as planned: `src/card_straightener/picks.py` (records, matching, comparison), `pipeline.Given` on `Options.given`, `debug.compare_image`, and `extract_card.py --picks / --compare / --results`. Manifests now hold `bend` (when active) and `radius_ratio`, so a run can be re-rendered or compared without detecting again. Docs: README (options, section *Given outlines and comparison*, a link from the picker's JSON note), `docs/approach.md` (section 3 and 7), `--help` examples. Tests: `tests/test_picks.py` (formats, last record wins, matching, given rendering against `warp.rectify`, rescaled bend, size mismatch, the round trip from a result's key points, compare metrics and mask, the CLI in all three modes); 110 pytest pass, node tests unchanged.

### Measured

- `examples --compare data/annotations.jsonl`: all 11 annotated images (the plan said 13; `data/annotations.jsonl` holds 11), 59 s; 40 images without a record are skipped with one note. Corners max: median 0.07 px, worst 3.9 px (image10). Outline max: median 2.4 px, worst 22.2 px at BR (image10: its annotation is a plain quad, the pipeline bends the card). IoU: median 0.9988, worst 0.9824 (image10).
- image01 shows no strip at the bottom right (corners 0.22 px, outline max 3.4 px at BL): its annotation was taken over from the pipeline's outline, so the known 4–12 px error of todo *05* is in both. A reference made from the photo itself is needed to show it.
- `--results` from that run's manifest: the same numbers (±0.01 from rounding) in 3 s.
- `benchmark.py` corner errors agree with `compare.jsonl` for 10 of 11 images; image10 differs (0.31 % vs 0.25 %) because the benchmark runs with `dewarp="off", align="edges", classify=False`, the CLI with the defaults.
- `--picks data/annotations.jsonl`: all 11 render without detection; image05 (annotated in the picker with bend and arc guides) comes out with its bend applied.
- **Picker round trip** (playwright, bridge on): image10 with *Adopt* + *Outline*, the corner record rendered with `--picks … --width 750`, against the pipeline's own image10 at 750: corners 0 px apart, outline max 0.39 px (the picker's refitted bend, as in plan 09), IoU 0.9997, mean absolute pixel difference 1.2 grey levels (median 1).

### Deviations and details

- "No record" notes for unmatched images are folded into one line.
- `compare.jsonl` is rewritten on every run (not appended), unlike `manifest.jsonl`.
- With `--compare`, only images with a reference are processed.
- `radius_ratio` is rounded to 5 digits in the manifest.
- A given outline drops the `low_confidence` warning and `side_support` and sets `confidence` to None (the debug tile shows "given"); the manifest's `detector` is `given`. With `--dewarp off` a given bend is dropped.
- The overlay goes to `--debug-dir` (default `out/debug`) also when `-o` points elsewhere, like the other debug files.
