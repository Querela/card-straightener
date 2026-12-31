"""Planes, basic shapes and main lines (plan 49) on drawn scenes whose composition is known."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from card_straightener import models
from card_straightener.lineart import Lineart, LineartOptions, pictures
from card_straightener.lineart import composition as co
from test_lineart import card  # noqa: F401  (fixture)

H, W = 400, 600
NONE = np.zeros((H, W), np.uint8)


def layers():
    """Sky, hills and ground, each darker and nearer, with a round subject on them: picture, depth and subject."""
    art, depth = np.full((H, W, 3), (235, 215, 190), np.uint8), np.full((H, W), 0.1, np.float32)
    for top, color, near in ((150, (150, 170, 140), 0.45), (280, (60, 90, 70), 0.75)):
        art[top:], depth[top:] = color, near
    subject = cv2.circle(NONE.copy(), (300, 220), 70, 1, -1)
    art[subject > 0], depth[subject > 0] = (60, 60, 210), 1
    return art, depth, subject


def scene(depth=True, subject=True, unknown=NONE, art=None):
    a, d, s = layers()
    return co.scene(a if art is None else art, s if subject else None, None, d if depth else None, unknown, 1.0)


def test_planes_from_far_to_near():
    plane = co.planes(scene(), 4, 60, 50, 2, True)
    assert [int(plane[y, 60]) for y in (60, 215, 360)] == [0, 1, 2] and plane[220, 300] == 3
    shown = co.planes_picture(plane, 4)
    assert shown.shape == (round(H * co.LONG / W), co.LONG, 3)
    grey = [int(shown[round(y * co.LONG / W), 200, 0]) for y in (60, 215, 360)]
    assert grey == [int(v) for v in co.greys(4)[:3]]


def test_planes_by_darkness_without_the_model():
    plane = co.planes(scene(depth=False), 4, 100, 50, 2, True)
    assert [int(plane[y, 60]) for y in (60, 215, 360)] == [0, 1, 2]


def test_the_depth_can_overrule_the_darkness():
    s = scene()
    s.depth = 1 - s.depth  # the bright sky is nearest
    by_depth, by_dark = (co.planes(s, 4, share, 50, 2, True) for share in (100, 0))
    assert by_depth[60, 60] > by_depth[360, 60] and by_dark[60, 60] < by_dark[360, 60]


def test_the_subject_keeps_its_outline():
    s = scene()
    plane = co.planes(s, 4, 60, 100, 5, True)
    assert ((plane == 3) != (s.subject > 0)).mean() < 0.003
    assert (co.planes(s, 4, 60, 50, 2, False) <= 3).all()


def test_small_areas_join_and_print_is_left_out():
    art, _, _ = layers()
    art[40:80, 40:80] = (30, 40, 40)
    s = scene(depth=False, art=art)
    assert co.planes(s, 4, 60, 0, 0, True)[60, 60] == 2 and co.planes(s, 4, 60, 0, 2, True)[60, 60] == 0
    hidden = NONE.copy()
    hidden[30:90, 30:90] = 1
    assert co.planes(scene(depth=False, art=art, unknown=hidden), 4, 60, 0, 0, True)[60, 60] == 0


@pytest.mark.parametrize("color", [0, 128, 255])
def test_a_plain_picture(color):
    s = co.scene(np.full((H, W, 3), color, np.uint8), None, None, None, NONE, 1.0)
    plane = co.planes(s, 4, 60, 50, 2, True)
    assert (plane == 0).all() and co.shapes(s, plane, 4, False, False, 1.5) == [] and co.main_lines(s, plane, 8, 50, 8) == []


def test_subject_everywhere_or_all_hidden():
    art, depth, _ = layers()
    s = co.scene(art, np.ones((H, W), np.uint8), None, depth, NONE, 1.0)
    assert (co.planes(s, 4, 60, 50, 2, True) == 3).all()
    s = co.scene(art, None, None, depth, np.ones((H, W), np.uint8), 1.0)
    assert co.planes(s, 4, 60, 50, 2, True).shape == (H, W)


def test_the_shape_that_fits():
    box = cv2.fillPoly(NONE.copy(), [np.array([[100, 100], [300, 150], [280, 230], [80, 180]])], 1)
    triangle = cv2.fillPoly(NONE.copy(), [np.array([[300, 40], [500, 350], [100, 350]])], 1)
    ellipse = cv2.ellipse(NONE.copy(), (300, 200), (150, 70), 30, 0, 360, 1, -1)
    for mask, kind in ((box, "box"), (triangle, "triangle"), (ellipse, "ellipse")):
        found = co.fit(mask, False)
        assert found and found[0] == kind and found[2] > 0.95
    star = cv2.fillPoly(NONE.copy(), [np.array([[100, 50], [300, 150], [500, 50], [400, 200], [500, 350], [300, 250], [100, 350]])], 1)
    assert co.fit(star, True)[0] == "polygon" and co.fit(star, False)[0] != "polygon"
    assert co.fit(NONE, False) is None


def test_shapes_of_the_scene():
    s = scene()
    plane = co.planes(s, 4, 60, 50, 2, True)
    found = co.shapes(s, plane, 4, False, False, 1.5)
    assert found[-1].kind == "ellipse" and found[-1].plane == 3  # the subject comes last, on top
    assert [x.plane for x in found] == sorted(x.plane for x in found)
    assert len(co.shapes(s, plane, 4, False, False, 20)) < len(found)
    assert co.shapes(s, plane, 4, True, False, 1.5)
    assert co.shapes_picture(found, (H, W), 4).shape == (round(H * co.LONG / W), co.LONG, 3)


def test_main_lines_are_the_longest_and_not_twice_the_same():
    s = scene()
    plane = co.planes(s, 4, 60, 50, 2, True)
    lines = co.main_lines(s, plane, 8, 50, 8)
    length = [np.linalg.norm(np.diff(p, axis=0), axis=1).sum() for p in lines]
    once = (W - 0.04 * W) * 2 - 100 + 2 * np.pi * 70  # both horizons, one cut by the subject, and its outline
    assert 0.85 * once < sum(length) < 1.1 * once
    assert min(length) > 0.07 * W and len(co.main_lines(s, plane, 1, 50, 8)) == 1
    hidden = scene(unknown=np.ones((H, W), np.uint8))
    assert co.main_lines(hidden, plane, 8, 50, 8) == []


# ---------------------------------------------------------------------------- in the chain of steps


def depth_model(name, index, x):
    assert name == "depth"
    n, c, h, w = x.shape
    return [np.linspace(0, 1, h, dtype=np.float32)[None, :, None].repeat(w, 2)]


@pytest.fixture
def with_depth():
    models.set_runner(depth_model, lambda name: name == "depth")
    yield
    models.set_runner(None)


def test_only_when_asked_for(card, with_depth):  # noqa: F811
    line_art = Lineart(card)
    r = line_art.run(LineartOptions())
    assert not set(pictures.COMPOSED) & set(pictures.names(r)) and ("depth", 0) not in line_art.used
    with pytest.raises(KeyError):
        pictures.picture(r, "study_planes")
    with pytest.raises(ValueError):
        r.study("planes")
    c = line_art.run(LineartOptions(), composition=True)
    assert set(pictures.COMPOSED) <= set(pictures.names(c)) and ("depth", 0) in line_art.used
    np.testing.assert_array_equal(r.image, c.image)
    x0, y0, x1, y1 = c.study_window
    for name in pictures.COMPOSED:
        h, w = pictures.picture(c, name).shape[:2]
        assert abs(w / h - (x1 - x0) * card.shape[1] / ((y1 - y0) * card.shape[0])) < 0.02, name


def test_it_shows_the_chosen_part(card, with_depth):  # noqa: F811
    o = LineartOptions(window=(0.1, 0.1, 0.9, 0.5), overflow=True)
    r = Lineart(card).run(o, composition=True)
    assert r.study_window == o.window and r.window != o.window
    h, w = r.study("planes").shape[:2]
    assert abs(w / h - 0.8 * card.shape[1] / (0.4 * card.shape[0])) < 0.03


def test_the_look_of_the_drawing_does_not_change_it(card, with_depth):  # noqa: F811
    line_art = Lineart(card)
    before = {n: line_art.run(LineartOptions(), composition=True).study(n) for n in ("planes", "shapes", "lines")}
    r = line_art.run(LineartOptions(colors=5, detail_subject=0, detail_background=100, edges=0, tones=2, width=200), composition=True)
    for name, picture in before.items():
        np.testing.assert_array_equal(picture, r.study(name))
    r = line_art.run(LineartOptions(study_planes=6, study_shape_from="lines", study_shape_polygons=True, study_lines=20), composition=True)
    assert not np.array_equal(before["planes"], r.study("planes"))
