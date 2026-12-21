"""Records as input and reference (src/card_straightener/picks.py, extract_card.py --picks / --compare)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from card_straightener.picks import file_sha256, load_records, match, parse_records, reference  # noqa: E402
from card_straightener.pipeline import Options, process  # noqa: E402
from card_straightener.synth import make_scene  # noqa: E402
from card_straightener.warp import Bend  # noqa: E402
from test_card_straightener import fake_card  # noqa: E402

QUAD = [[100, 80], [720, 110], [760, 960], [70, 930]]


@pytest.fixture(scope="module")
def scene_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("picks")
    scene = make_scene(fake_card(), np.random.default_rng(5), (900, 1200), difficulty=0.3)
    cv2.imwrite(str(d / "scene.png"), scene.image)
    return d, np.asarray(scene.quad, float)


# ---------------------------------------------------------------- loading


def test_formats_object_array_and_lines(tmp_path):
    picker = {"name": "a.jpg", "path": None, "sha256": "ab", "size": [800, 1000], "orientation": "browser",
              "quad": QUAD, "bend": {"size": [630, 880], "profiles": [[-8, 8, 0], [0], [0], [0]]}, "radius_ratio": 0.05,
              "created": "2026-12-19T00:00:00Z"}
    one = tmp_path / "a_corners.json"
    one.write_text(json.dumps(picker))
    (r,) = load_records(one)
    assert r.kind == "picker" and r.name == "a.jpg" and r.size == (800, 1000) and r.radius_ratio == 0.05
    assert r.bend["size"] == [630, 880] and r.quad.shape == (4, 2) and r.origin == str(one)
    arr = tmp_path / "many.json"
    arr.write_text(json.dumps([picker, {**picker, "sha256": "cd", "name": "b.jpg"}]))
    assert [x.name for x in load_records(arr)] == ["a.jpg", "b.jpg"]
    lines = tmp_path / "ann.jsonl"
    lines.write_text("# comment\n\n" + json.dumps({"path": "x/img.jpg", "quad": QUAD}) + "\n"
                     + json.dumps({"path": "x/bad.jpg", "quad": [[1, 2]]}) + "\n")
    msgs = []
    refs = load_records(lines, warn=msgs.append)
    assert [(x.kind, x.name, x.origin.endswith(":3")) for x in refs] == [("annotation", "img.jpg", True)]
    assert len(msgs) == 1 and ":4" in msgs[0]
    assert parse_records("") == []


def test_manifest_rows_last_wins_and_old_rows_note_the_missing_bend(tmp_path):
    row = {"source": "examples/x.jpg", "source_size": [800, 1000], "quad": QUAD, "card_size": [750, 1048],
           "bend_correction": [1.0, 0, 0, 0], "metrics": {"corner_radius": 0.049}}
    new = {**row, "quad": [[p[0] + 1, p[1]] for p in QUAD], "bend": Bend(((-8, 8, 0), (0.0,), (0.0,), (0.0,))).to_json((750, 1048)),
           "radius_ratio": 0.048}
    f = tmp_path / "manifest.jsonl"
    f.write_text(json.dumps(row) + "\n" + json.dumps(new) + "\n")
    (r,) = load_records(f)
    assert r.kind == "manifest" and r.quad[0, 0] == 101 and r.bend is not None and r.radius_ratio == 0.048 and not r.note
    old = reference(row)
    assert old.bend is None and old.radius_ratio == 0.049 and "older manifest" in old.note
    assert reference({"quad": QUAD, "bend": {"size": [0, 1], "profiles": []}}).bend is None  # malformed: ignored


# ---------------------------------------------------------------- matching


def test_match_by_content_path_and_name(tmp_path):
    a, b, c = tmp_path / "a.jpg", tmp_path / "sub" / "b.jpg", tmp_path / "c.jpg"
    b.parent.mkdir()
    z = tmp_path / "zzz.jpg"
    for i, p in enumerate((a, b, c, z)):
        p.write_bytes(bytes([i]) * 10)
    rec = tmp_path / "recs.jsonl"
    rows = [{"name": "renamed.jpg", "sha256": file_sha256(a), "quad": QUAD},  # by content
            {"path": "sub/b.jpg", "quad": QUAD},  # by path, relative to the record file
            {"path": "elsewhere/c.jpg", "quad": QUAD}]  # by file name only
    rec.write_text("\n".join(json.dumps(r) for r in rows))
    refs = load_records(rec)
    pairs, msgs = match(refs, [a, b, c, z], rec)
    assert [(p.name, r.raw is rows[i] or r.raw == rows[i]) for i, (p, r) in enumerate(pairs)] == [("a.jpg", True), ("b.jpg", True), ("c.jpg", True)]
    assert msgs == [f"{z}: no record"]
    # without images: the records' own paths (only b resolves)
    pairs, msgs = match(refs, None, rec)
    assert [p.name for p, _ in pairs] == ["b.jpg"] and len(msgs) == 2


# ---------------------------------------------------------------- manifest rows carry the bend


def test_result_json_has_bend_and_radius(scene_dir):
    d, _ = scene_dir
    r = process(d / "scene.png", Options(classify=False))
    rec = r.to_json()
    assert 0.02 < rec["radius_ratio"] < 0.08
    if r.bend.active:
        assert Bend.from_json(rec["bend"]).active
    ref = reference(json.loads(json.dumps(rec)))
    assert ref.kind == "manifest" and np.allclose(ref.quad, r.quad, atol=0.01)


# ---------------------------------------------------------------- rendering a given outline


def test_given_outline_skips_detection_and_renders_it(scene_dir):
    from card_straightener.pipeline import Given
    from card_straightener.warp import card_size, rectify

    d, true_quad = scene_dir
    g = Given(quad=tuple(map(tuple, true_quad.tolist())), origin="test")
    r = process(d / "scene.png", Options(classify=False, given=g))
    assert r.signals is None and not r.candidates and not r.flat
    assert np.allclose(r.quad, true_quad)
    assert any(w["code"] == "given" for w in r.analysis.warnings)
    assert not any(w["code"] == "low_confidence" for w in r.analysis.warnings)
    assert r.to_json()["detector"] == "given"
    img = cv2.imread(str(d / "scene.png"))
    expected, _ = rectify(img, true_quad, card_size(750), 0)
    assert np.abs(r.output.astype(int) - expected.astype(int)).max() == 0
    # a bend recorded at another card size is rescaled to the output width
    bend = Bend(((-16, 16, 0), (0.0,), (0.0,), (0.0,)))  # top bulges 4 px at 1500 px width
    g2 = Given(quad=g.quad, bend=bend.to_json((1500, 2095)), radius_ratio=0.06, origin="test")
    r2 = process(d / "scene.png", Options(classify=False, given=g2))
    assert r2.bend.max_abs(0) == pytest.approx(2.0, abs=1e-3)  # 4 px at 1500 -> 2 px at 750
    assert r2.radius_ratio == 0.06
    # the record was made on a differently sized (e.g. rotated) image
    with pytest.raises(ValueError, match="picked on a 1200x900 image"):
        process(d / "scene.png", Options(classify=False, given=Given(quad=g.quad, size=(1200, 900), origin="x")))


def test_round_trip_key_points_render_like_the_pipeline(scene_dir):
    """The picker's record of a pipeline result (key points -> fit_bend) renders the same card."""
    from card_straightener.outline import CORNERS, SIDES, OutlineModel, arc_radius, fit_bend, key_points

    d, _ = scene_dir
    r = process(d / "scene.png", Options(classify=False))
    m = OutlineModel.of(r)
    kp = key_points(m)
    bend = fit_bend(r.quad, r.card_size, {s: np.array([[k.x, k.y] for k in kp if k.kind == "bend" and k.where == s])
                                          for s in SIDES if any(k.kind == "bend" and k.where == s for k in kp)})
    radius = arc_radius(r.quad, r.card_size, bend, {c: np.array([[k.x, k.y] for k in kp if k.kind == "corner" and k.where == c])
                                                     for c in CORNERS})
    rec = {"name": "scene.png", "size": list(r.image.size), "orientation": "pipeline", "created": "now",
           "quad": np.round(r.quad, 2).tolist(), "bend": bend.to_json(r.card_size), "radius_ratio": radius / r.card_size[0]}
    ref = reference(json.loads(json.dumps(rec)))
    again = process(d / "scene.png", Options(classify=False, given=ref.given()))
    diff = np.abs(again.output.astype(float) - r.output.astype(float))
    assert diff.mean() < 2.0, diff.mean()


# ---------------------------------------------------------------- comparison


def test_compare_metrics_and_mask():
    from card_straightener.picks import DIFF_PIPELINE, DIFF_REFERENCE, compare, model_of

    ref = reference({"quad": QUAD})
    same = compare(model_of(ref), model_of(ref), (900, 1100))
    m = same.metrics
    assert m["corners_max_px"] == 0 and m["outline_max_px"] < 0.01 and m["iou"] == 1.0 and not same.mask.any()
    # the pipeline's right side 3 px further out: background taken in on the right
    wider = reference({"quad": [QUAD[0], [QUAD[1][0] + 3, QUAD[1][1]], [QUAD[2][0] + 3, QUAD[2][1]], QUAD[3]]})
    cmp = compare(model_of(wider), model_of(ref), (900, 1100))
    m = cmp.metrics
    assert m["outline_max_px"] == pytest.approx(3, abs=0.3) and m["corners_max_px"] == pytest.approx(3, abs=0.01)
    # (the arcs move a little with the wider card: a few px also on the reference's side)
    assert m["at"] in ("right", "TR", "BR") and m["only_reference_px"] < 0.05 * m["only_pipeline_px"]
    assert (cmp.mask == DIFF_PIPELINE).sum() == m["only_pipeline_px"] and (cmp.mask == DIFF_REFERENCE).sum() == m["only_reference_px"]
    ys, xs = np.nonzero(cmp.mask == DIFF_PIPELINE)
    assert (xs > 700).mean() > 0.9  # mostly along the right side (top and bottom tilt a little with it)
    # the other way round: the card cut off
    back = compare(model_of(ref), model_of(wider), (900, 1100)).metrics
    assert back["only_reference_px"] == m["only_pipeline_px"] and back["only_pipeline_px"] == m["only_reference_px"]
    # a reference with a bend: compared as a bent outline
    bent = reference({"quad": QUAD, "bend": {"size": [750, 1048], "profiles": [[-24, 24, 0], [0], [0], [0]]}})
    m = compare(model_of(ref), model_of(bent), (900, 1100)).metrics
    assert m["at"] == "top" and m["outline_max_px"] > 4 and m["corners_max_px"] == 0


def run_cli(*args):
    import subprocess

    return subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_card.py"), *map(str, args)],
                          capture_output=True, text=True, cwd=ROOT)


def test_cli_picks_compare_and_results(scene_dir, tmp_path):
    d, true_quad = scene_dir
    picks = tmp_path / "scene_corners.json"
    picks.write_text(json.dumps({"name": "scene.png", "path": str(d / "scene.png"), "quad": true_quad.tolist(),
                                 "orientation": "pipeline", "created": "now"}))
    out = tmp_path / "out"
    r = run_cli("--picks", picks, "-o", out, "--width", 300)
    assert r.returncode == 0, r.stderr
    (row,) = [json.loads(x) for x in (out / "manifest.jsonl").read_text().splitlines()]
    assert row["detector"] == "given" and row["card_size"] == [300, 419] and (out / "scene.jpg").exists()
    # compare a fresh detection with the true outline
    r = run_cli(d / "scene.png", "--compare", picks, "-o", out, "--width", 300, "--debug-dir", tmp_path / "dbg")
    assert r.returncode == 0, r.stderr
    (cmp,) = [json.loads(x) for x in (out / "compare.jsonl").read_text().splitlines()]
    assert cmp["corners_max_px"] < 15 and cmp["iou"] > 0.98 and "compare scene.png" in r.stderr
    assert (out / "scene_diff.png").exists() and (tmp_path / "dbg" / "scene" / "compare.jpg").exists()
    assert json.loads((out / "manifest.jsonl").read_text().splitlines()[-1])["compare"]["iou"] == cmp["iou"]
    # the same from the manifest, without running the pipeline
    r = run_cli("--compare", picks, "--results", out / "manifest.jsonl", "-o", tmp_path / "out2")
    assert r.returncode == 0, r.stderr
    (again,) = [json.loads(x) for x in (tmp_path / "out2" / "compare.jsonl").read_text().splitlines()]
    assert again["corners_max_px"] == pytest.approx(cmp["corners_max_px"], abs=0.05)
    assert not (tmp_path / "out2" / "manifest.jsonl").exists()
    assert run_cli("--picks", picks, "--compare", picks).returncode == 2
