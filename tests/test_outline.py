"""Outline representations (src/card_straightener/outline.py) on synthetic models and images."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.geometry import line_through  # noqa: E402
from card_straightener.outline import (  # noqa: E402
    SIDES, OutlineModel, bezier_outline, bezier_points, deviation, key_points, measured_outline, mesh,
    one_way, rebuild, runs, simplify, simplify_measured)
from card_straightener.warp import Bend, homography, output_maps  # noqa: E402

QUAD = np.array([[100, 80], [720, 110], [760, 960], [70, 930]], float)
SIZE = (630, 880)
RADIUS = 0.047 * 630
BENDS = {
    "flat": Bend(),
    "bulge": Bend(((-8, 8, 0), (0.0,), (0.0,), (0.0,))),
    "lean": Bend(((-6, 3, 3, 0), (0.0,), (-5, 5, 0), (0.0,))),
    "curl": Bend(((0.0,), (6, -3, 0, 0), (0.0,), (2, -4, 2.5))),
    "all": Bend(((-8, 8, 0), (6, -3, 0, 0), (-9, -35, 42, -9.6), (2, -4, 2.5))),
}


def model(name: str, radius: float = RADIUS) -> OutlineModel:
    return OutlineModel(QUAD, SIZE, BENDS[name], radius)


@pytest.mark.parametrize("name", BENDS)
def test_key_points_rebuild_the_outline(name):
    m = model(name)
    kp = key_points(m)
    rb = rebuild(kp, SIZE)
    mx, _ = deviation(rb.polygon(), m.polygon())
    assert mx < 0.5, (name, mx)
    assert rb.radius == pytest.approx(RADIUS, abs=0.3)
    assert sum(p.kind == "edge" for p in kp) == 8 and sum(p.kind == "corner" for p in kp) == 4
    assert sum(p.kind == "bend" for p in kp) <= 16


def test_straight_card_has_no_bend_points():
    kp = key_points(model("flat"))
    assert len(kp) == 12 and not any(p.kind == "bend" for p in kp)
    assert [p.where for p in kp if p.kind == "bend"] == []
    bulge = [p.where for p in key_points(model("bulge")) if p.kind == "bend"]
    assert bulge == ["top"]  # one point explains a symmetric bulge


def test_edge_points_lie_on_the_quad_sides():
    m = model("curl")
    for i, side in enumerate(SIDES):
        line = line_through(QUAD[i], QUAD[(i + 1) % 4])
        for p in (p for p in key_points(m) if p.kind == "edge" and p.where == side):
            assert abs(line @ [p.x, p.y, 1]) < 1e-6  # normalised line: distance in px


def test_radius_comes_from_the_corner_points():
    rb = rebuild(key_points(model("lean", radius=50.0)), SIZE)
    assert rb.radius == pytest.approx(50.0, abs=0.3)


def test_to_photo_matches_the_output_maps():
    """The outline maps card points exactly as the output warp maps output pixels."""
    m = model("all")
    mx, my = output_maps(homography(QUAD, SIZE, 0), SIZE, 0, m.bend)
    pts = np.array([[0, 0], [100, 0], [629, 440], [315, 879], [0, 500], [200, 300]], float)
    xi, yi = pts[:, 0].astype(int), pts[:, 1].astype(int)
    assert np.allclose(m.to_photo(pts), np.stack([mx[yi, xi], my[yi, xi]], 1), atol=1e-3)


def test_douglas_peucker_keeps_within_tolerance():
    outline = model("all").polygon()
    thin = simplify(outline, 1.0)
    assert len(thin) < len(outline) / 10
    assert one_way(outline, thin)[0] <= 1.0 + 1e-3


def test_bezier_follows_the_outline():
    m = model("all")
    segs = bezier_outline(m)
    assert len(segs) == 8 and all(s.shape == (4, 2) for s in segs)
    assert deviation(bezier_points(segs), m.polygon())[0] < 0.5
    for a, b in zip(segs, segs[1:] + segs[:1]):  # segments join
        assert np.allclose(a[3], b[0], atol=1e-6)


def test_mesh_triangles_lie_inside():
    m = model("bulge")
    boundary = simplify(m.polygon(), 1.0)
    verts, tris = mesh(m, boundary)
    assert len(tris) > len(boundary) - 2
    contour = boundary.astype(np.float32).reshape(-1, 1, 2)
    for t in tris:
        cx, cy = verts[t].mean(0)
        assert cv2.pointPolygonTest(contour, (float(cx), float(cy)), False) >= 0


def test_runs_bridge_small_gaps_and_wrap_around():
    mask = np.ones(40, bool)
    assert [len(r) for r in runs(mask)] == [40]
    mask[[5, 6]] = False  # bridged
    assert len(runs(mask)) == 1
    mask[20:30] = False  # a real gap: one run wrapping around index 0
    r = runs(mask)
    assert len(r) == 1 and r[0][0] == 30 and r[0][-1] == 19


def test_measured_outline_on_a_drawn_card():
    """A light rounded card drawn on a dark background: the measured outline follows it, and
    a hidden corner leaves a gap instead of a shortcut."""
    m = OutlineModel(np.array([[100, 100], [730, 100], [730, 980], [100, 980]], float), SIZE, Bend(), RADIUS)
    img = np.full((1100, 850, 3), 30, np.uint8)
    cv2.fillPoly(img, [np.round(m.polygon() * 16).astype(np.int32)], (200, 200, 200), cv2.LINE_AA, shift=4)
    meas = measured_outline(m, img)
    assert meas.inlier.mean() > 0.95
    assert one_way(meas.points[meas.inlier], m.polygon())[0] < 1.0
    cv2.rectangle(img, (60, 60), (190, 190), (30, 30, 30), -1)  # hide the TL corner
    meas = measured_outline(m, img)
    parts = simplify_measured(meas)
    assert len(parts) == 1 and meas.inlier.mean() < 0.95  # one open run around the gap
    assert np.linalg.norm(parts[0][0] - parts[0][-1]) > 100


def test_debug_image_and_tile(tmp_path):
    from test_card_straightener import fake_card

    from card_straightener.debug import TITLE_H, build_row, edge_grid_image, outline_points_image
    from card_straightener.outline import representations
    from card_straightener.pipeline import Options, process
    from card_straightener.synth import make_scene

    scene = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.5)
    path = tmp_path / "scene.jpg"
    cv2.imwrite(str(path), scene.image)
    r = process(path, Options(classify=False))
    rep = representations(r)
    assert rep.stats["key points"]["max"] < 0.5
    img = outline_points_image(r, width=300, rep=rep)
    assert img.ndim == 3 and img.shape[1] == 4 * 300 + 3 * 4
    assert build_row(r, height=200).shape[0] == 226
    grid = edge_grid_image(r, half=20, zoom=3)  # 5 x 5 crops of 2 * 20 * 3 px, each with a title bar
    assert grid.shape == (5 * (120 + TITLE_H), 5 * 120, 3)
