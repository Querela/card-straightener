"""Ablation study: how much each pipeline step contributes, and what it costs.

Runs the full pipeline, the full pipeline plus depth, every step of pipeline.STEPS switched
off on its own, and a minimal variant with all of them off, on the benchmark sets (hand-checked
real photos and, with --synthetic, generated scenes). Per variant it reports:

* corner error (largest corner distance / card diagonal): mean, median, share below 1 % / 2 %,
* worse / better: images whose error changed by more than 0.5 % against the full pipeline,
* edge residual: remaining curvature of the output's sides (px at 750 px card width), which the
  corner error cannot see (bending changes the output, not the corners),
* time per image, and the full pipeline's time per step,
* per annotated card (real photos with several annotated cards, plan 25): every found card is
  paired with an annotated card (one to one by outline overlap); found share, corner error of the
  found ones, missed cards, worse / better per card. The masked pass is a variant too (`-masked_pass`).

The report goes to docs/ablation.md and the raw numbers to data/ablations/<date>.json.

  uv run scripts/ablation.py --synthetic out/synthetic
  uv run scripts/ablation.py --only full,-bend --jobs 2 --no-save
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import few_threads  # before NumPy

import numpy as np

from card_straightener.feedback import git_commit
from card_straightener.imageio import read_jsonl
from card_straightener.imageio import load_image
from card_straightener.picks import best_quad, pair_cards
from card_straightener.pipeline import (STEPS, DetectionError, Options, choose_bend, corner_error, detect, finish,
                                        measure_bend, process)

ROOT = Path(__file__).resolve().parents[1]

OUT_DIR = ROOT / "data" / "ablations"
REPORT = ROOT / "docs" / "ablation.md"
BASE = Options(classify=False)
# variants beyond STEPS (an option, not a skip entry)
EXTRA = {"masked_pass": "look for further cards with the found ones masked out"}
PAIR_IOU = 0.3  # a found card and an annotated card are the same card (as benchmark.py)


def variants() -> dict[str, Options]:
    v = {"full": BASE, "full+depth": replace(BASE, depth=True), "full+layout": replace(BASE, classify=True)}
    v |= {f"-{s}": replace(BASE, skip=frozenset({s})) for s in STEPS}
    v["-masked_pass"] = replace(BASE, masked_pass="off")
    v["minimal"] = replace(BASE, skip=frozenset(STEPS))
    return v


def items(args) -> list[tuple[str, Path, np.ndarray]]:
    out = []
    if args.annotations.exists():
        photos: dict[str, list] = {}  # several cards of one photo (plan 22): scored against the best overlap
        for row in read_jsonl(args.annotations):
            if (ROOT / row["path"]).exists():
                photos.setdefault(row["path"], []).append(row["quad"])
        for rel, quads in photos.items():
            out.append((f"real/{Path(rel).name}", ROOT / rel, np.array(quads if len(quads) > 1 else quads[0], float)))
    if args.synthetic:
        for row in read_jsonl(args.synthetic / "truth.jsonl"):
            out.append((f"synthetic/{row['name']}", args.synthetic / row["name"], np.array(row["quad"])))
    return out


def edge_residual(r) -> float | None:
    """Mean peak deviation (px at 750 px width) of the output's sides from straight lines."""
    if r.flat:
        return None
    size, m = r.card_size, r.dbg_margin
    fits = measure_bend(r.rectified_dbg, size, m)
    bend = choose_bend(fits, size, m, "on")
    peaks = [bend.max_abs(i) for i in range(4) if bend.max_abs(i) > 0 or fits[i].refined]
    return float(np.mean(peaks)) * 750 / size[0] if peaks else None


def card_errors(found: list[np.ndarray], refs: np.ndarray) -> list[float | None]:
    """Per annotated card (in file order): the corner error of the found card paired with it, or
    None (missed). Pairs one to one by outline overlap (`pair_cards`)."""
    out: list[float | None] = [None] * len(refs)
    for i, j, _ in pair_cards(found, list(refs), PAIR_IOU):
        out[j] = corner_error(found[i], refs[j])
    return out


def run_one(job: tuple[str, str, str, list, Options]) -> dict:
    variant, key, path, truth, opts = job
    truth = np.asarray(truth, float)
    several = truth.ndim == 3
    try:
        if several:
            # every card of the list (the primary first: the same result as `process`)
            det = detect(load_image(path, opts.work_size), opts)
            found = [finish(det, k.candidate, k.rank) for k in det.cards] if det.cards else [finish(det, None, 1)]
            r = found[0]
        else:
            r = process(path, opts)
        row = {"variant": variant, "key": key, "error": corner_error(r.quad, best_quad(r.quad, truth)),
               "residual": edge_residual(r), "timings": r.timings}
        if several:
            row["cards"] = card_errors([f.quad for f in found], truth)
        return row
    except DetectionError:
        failed = {"variant": variant, "key": key, "error": 1.0, "residual": None, "timings": {}}
        return failed | ({"cards": [None] * len(truth)} if several else {})


def summarize(rows: list[dict], base: dict[str, float]) -> dict:
    e = np.array([x["error"] for x in rows])
    res = [x["residual"] for x in rows if x["residual"] is not None]
    t = [x["timings"].get("total", 0.0) for x in rows]
    diff = np.array([x["error"] - base.get(x["key"], x["error"]) for x in rows])
    return {"n": len(rows), "mean": float(e.mean()), "median": float(np.median(e)),
            "ok@1%": float((e < 0.01).mean()), "ok@2%": float((e < 0.02).mean()),
            "worse": int((diff > 0.005).sum()), "better": int((diff < -0.005).sum()),
            "residual_px": float(np.mean(res)) if res else float("nan"), "time": float(np.mean(t))}


def card_rows(rows: list[dict]) -> dict[str, float | None]:
    """Every annotated card of the rows: a photo with one annotated card counts as one card (its
    primary's error, missed above 50 %), a photo with several as each paired card."""
    out = {}
    for r in rows:
        if "cards" in r:
            out |= {f"{r['key']}#{j + 1}": e for j, e in enumerate(r["cards"])}
        else:
            out[r["key"]] = r["error"] if r["error"] < 0.5 else None
    return out


def summarize_cards(rows: list[dict], base: dict[str, float | None]) -> dict:
    """Per-card summary: annotated cards, found share, error of the found ones, worse / better
    (a card missed counts as 100 % error against `full`)."""
    cards = card_rows(rows)
    e = np.array([v for v in cards.values() if v is not None])
    as_err = lambda v: 1.0 if v is None else v  # noqa: E731
    diff = np.array([as_err(v) - as_err(base.get(k, v)) for k, v in cards.items()])
    return {"n": len(cards), "found": len(e) / max(1, len(cards)), "missed": len(cards) - len(e),
            "mean": float(e.mean()) if len(e) else float("nan"), "median": float(np.median(e)) if len(e) else float("nan"),
            "ok@2%": float((e < 0.02).sum() / max(1, len(cards))),
            "worse": int((diff > 0.005).sum()), "better": int((diff < -0.005).sum())}


def describe(name: str) -> str:
    return {**STEPS, **EXTRA}.get(name.lstrip("-"), {"full": "all steps", "full+depth": "plus depth map (optional model)",
                                                   "full+layout": "plus layout classification (optional OCR)",
                                                   "minimal": "all listed steps off"}.get(name, ""))


def report(record: dict) -> str:
    groups = record["groups"]
    lines = ["# Ablation study", "",
             f"Generated by `scripts/ablation.py` on {record['date'][:10]} (commit {record['commit']}). "
             "Each row switches one step off (`-step`) or adds an optional one (`+`); `minimal` switches all listed steps off. "
             "Error: largest corner distance / card diagonal. Worse/better: images whose error changed by more than 0.5 % against `full`. "
             "Residual: remaining curvature of the output's sides in px at 750 px width (what bending fixes; corner error cannot see it). "
             f"Time: mean seconds per image on this machine with {record['jobs']} runs in parallel (compare rows with each other; the per-step table below is a single process).", ""]
    for g, rows in groups.items():
        lines += [f"## {g.capitalize()} ({next(iter(rows.values()))['n']} images)", "",
                  "| variant | step | mean error | median | ok@1% | ok@2% | worse | better | residual px | time s |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for name, s in rows.items():
            step = describe(name)
            lines.append(f"| `{name}` | {step} | {s['mean']:.2%} | {s['median']:.2%} | {s['ok@1%']:.0%} | {s['ok@2%']:.0%} "
                         f"| {s['worse']} | {s['better']} | {s['residual_px']:.2f} | {s['time']:.2f} |")
        lines.append("")
    if record.get("cards"):
        rows = record["cards"]
        lines += [f"## Every annotated card (real photos, {next(iter(rows.values()))['n']} cards)", "",
                  "Photos with several annotated cards: every found card (not only the primary) paired one to one with an annotated card by outline overlap; "
                  "photos with one annotated card count their primary. Found: share of annotated cards with a found card (IoU ≥ 0.3). "
                  "Error: of the found ones. ok@2%: share of all annotated cards found within 2 %. Worse/better: cards whose error changed by more than 0.5 % against `full` (a missed card counts as 100 %).", "",
                  "| variant | step | found | missed | mean error | median | ok@2% | worse | better |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for name, s in rows.items():
            lines.append(f"| `{name}` | {describe(name)} | {s['found']:.0%} | {s['missed']} | {s['mean']:.2%} | {s['median']:.2%} "
                         f"| {s['ok@2%']:.0%} | {s['worse']} | {s['better']} |")
        lines.append("")
    lines += ["## Time per step (full pipeline + depth + layout, real photos)", "",
              "| step | mean s | share |", "|---|---|---|"]
    total = record["step_times"].get("total", 1.0)
    for k, v in sorted(record["step_times"].items(), key=lambda kv: -kv[1]):
        if k != "total":
            lines.append(f"| {k} | {v:.2f} | {v / total:.0%} |")
    lines += [f"| total | {total:.2f} | |", ""]
    if record.get("changes"):
        lines += ["## Images that change", ""]
        lines += [f"- `{v}` {k}: {a:.2%} -> {b:.2%}" for v, k, a, b in record["changes"]]
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--synthetic", type=Path, help="directory with truth.jsonl (card-straightener synth)")
    p.add_argument("--annotations", type=Path, default=ROOT / "data" / "annotations.jsonl")
    p.add_argument("--only", help="comma-separated variant names (default: all)")
    p.add_argument("--jobs", type=int, default=3, help="parallel processes (each needs ~0.5 GB)")
    p.add_argument("--no-save", action="store_true")
    few_threads.add_option(p)
    args = p.parse_args()

    vs = variants()
    if args.only:
        vs = {k: v for k, v in vs.items() if k in args.only.split(",") or k == "full"}
    todo = items(args)
    jobs = [(name, key, str(path), truth.tolist(), opts) for name, opts in vs.items() for key, path, truth in todo]
    print(f"{len(vs)} variants x {len(todo)} images = {len(jobs)} runs on {args.jobs} processes")
    t0 = time.perf_counter()
    with ProcessPoolExecutor(args.jobs) as ex:
        results = []
        for i, r in enumerate(ex.map(run_one, jobs, chunksize=2), 1):
            results.append(r)
            if i % 25 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)}  {time.perf_counter() - t0:.0f}s", flush=True)

    groups, changes = {}, []
    for g in ("real", "synthetic"):
        rows = [r for r in results if r["key"].startswith(g)]
        if not rows:
            continue
        base = {r["key"]: r["error"] for r in rows if r["variant"] == "full"}
        groups[g] = {name: summarize([r for r in rows if r["variant"] == name], base) for name in vs}
        for r in rows:
            if r["variant"] != "full" and abs(r["error"] - base[r["key"]]) > 0.005:
                changes.append((r["variant"], r["key"], base[r["key"]], r["error"]))
    real_rows = [r for r in results if r["key"].startswith("real")]
    cards = {}
    if any("cards" in r for r in real_rows):
        base_cards = card_rows([r for r in real_rows if r["variant"] == "full"])
        cards = {name: summarize_cards([r for r in real_rows if r["variant"] == name], base_cards) for name in vs}
        for name in vs:
            if name == "full":
                continue
            for k, v in card_rows([r for r in real_rows if r["variant"] == name]).items():
                b = base_cards.get(k, v)
                if "#" in k and abs((1.0 if v is None else v) - (1.0 if b is None else b)) > 0.005:
                    changes.append((name, k, 1.0 if b is None else b, 1.0 if v is None else v))
    # Step costs: the real photos with every optional step on (one more pass, timings only).
    real = [(k, p) for k, p, _ in todo if k.startswith("real")] or [(k, p) for k, p, _ in todo]
    step_runs = [process(p, replace(BASE, depth=True, classify=True)).timings for _, p in real]
    step_times = {k: float(np.mean([t.get(k, 0.0) for t in step_runs])) for k in {k for t in step_runs for k in t}}

    record = {"date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(), "jobs": args.jobs,
              "groups": groups, "cards": cards, "step_times": step_times, "changes": sorted(changes),
              "results": [{k: v for k, v in r.items() if k != "timings"} | {"time": r["timings"].get("total")} for r in results]}
    text = report(record)
    print("\n" + text)
    if not args.no_save:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out = OUT_DIR / f"{dt.datetime.now():%Y%m%d-%H%M%S}.json"
        out.write_text(json.dumps(record, indent=1))
        REPORT.write_text(text)
        print(f"saved {out.relative_to(ROOT)} and {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
