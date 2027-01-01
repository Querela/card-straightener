"""The records of the outline adjustments and candidate decisions (plan 27)."""

from __future__ import annotations

import json
import math

import cv2
import numpy as np
import pytest

from card_straightener.analysis import content_lines, content_skew, glare_mask, lighting_metrics
from card_straightener.candidates import Candidate, prefer_inner_card, prefer_single_card, promote_outer
from card_straightener.debug import steps_image
from card_straightener.layers import LAYER_GROUPS, available_layers, render_layer, snap_text
from card_straightener.pipeline import Given, Options, process, snap_to_border
from card_straightener.steps import Frame, SnapRecord
from card_straightener.synth import make_scene
from card_straightener.warp import Bend, card_size
from test_candidates import cand
from test_card_straightener import fake_card

SIZE = card_size(750)


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    d = tmp_path_factory.mktemp("steps")
    s = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.4)
    cv2.imwrite(str(d / "scene.jpg"), s.image)
    return d / "scene.jpg", s.quad


def test_frame_maps_both_ways():
    quad = np.array([[100, 120], [620, 90], [660, 830], [80, 800]], float)
    f = Frame(quad, SIZE, Bend(((0.0,), (4.0, -4.0, 0.0), (0.0,), (-6.0, 6.0, 0.0))))
    w, h = SIZE
    assert np.allclose(f.to_photo([[0, 0], [w, 0], [w, h], [0, h]]), quad, atol=1e-6)
    pts = np.array([[10.0, 20.0], [w / 2, h / 2], [w, h / 3], [0, h / 2], [-20, 200]])
    assert np.abs(f.to_card(f.to_photo(pts)) - pts).max() < 0.05


def bordered_card() -> np.ndarray:
    """A flat 'photo': a grey card border (30 px) around a dark print, on a white table."""
    w, h = SIZE
    img = np.full((h + 400, w + 400, 3), 240, np.uint8)
    cv2.rectangle(img, (200, 200), (200 + w, 200 + h), (120, 120, 120), -1)
    cv2.rectangle(img, (230, 230), (200 + w - 30, 200 + h - 30), (20, 20, 20), -1)
    return img


def test_snap_record_shows_the_moved_side():
    w, h = SIZE
    quad = np.array([[200, 230], [200 + w, 230], [200 + w, 200 + h], [200, 200 + h]], float)  # top on the inner line
    rec = SnapRecord(Frame(quad, SIZE))
    moved, notes = snap_to_border(bordered_card(), quad, SIZE, Bend(), rec)
    assert notes and rec.chosen == (0,) and not rec.reason
    assert rec.border == pytest.approx(30 / w, abs=0.006) and -rec.proposals[0] * w == pytest.approx(30, abs=3)
    assert rec.ratio_after < rec.ratio_before
    assert rec.ratio_after <= rec.ratio_limit and f"(limit {rec.ratio_limit:.1%})" in snap_text(rec)[1]
    assert np.allclose(rec.frame.to_photo(rec.moved), moved, atol=1e-6)
    assert len(rec.profiles) == 4 and all(len(p) == len(rec.offsets) for p in rec.profiles)


def test_snap_record_says_why_nothing_moved():
    w, h = SIZE
    good = np.array([[200, 200], [200 + w, 200], [200 + w, 200 + h], [200, 200 + h]], float)
    rec = SnapRecord(Frame(good, SIZE))
    out, notes = snap_to_border(bordered_card(), good, SIZE, Bend(), rec)
    assert out is good and not notes and rec.border is not None
    assert rec.reason == "every side shows the border line where expected"
    plain = SnapRecord(Frame(good, SIZE))
    snap_to_border(np.full((h + 400, w + 400, 3), 128, np.uint8), good, SIZE, Bend(), plain)
    assert plain.reason.startswith("border width unclear: 0 sides") and plain.border is None


def test_content_lines_and_glare_are_what_the_metrics_use():
    card = np.full((*SIZE[::-1], 3), 60, np.uint8)
    for y in (200, 400, 700, 900):
        cv2.line(card, (120, y), (620, y + 9), (230, 230, 230), 6, cv2.LINE_AA)
    seg, ang = content_lines(card)
    skew = content_skew(card)
    assert skew["content_lines"] == len(seg) == len(ang) >= 4
    assert skew["content_skew_deg"] == pytest.approx(math.degrees(math.atan2(9, 500)), abs=0.15)
    card[100:200, 100:300] = 255
    assert lighting_metrics(card)["glare_frac"] == pytest.approx(glare_mask(card).mean())
    assert glare_mask(card)[150, 200] and not glare_mask(card)[300, 50]


def test_rules_leave_a_decision():
    diag = math.hypot(1200, 900)
    frame, card = cand(100, 100, 500, 660, 0.6), cand(200, 230, 400, 510, 0.5)
    assert prefer_inner_card([frame, card], diag)[0] is card
    assert [(d.rule, d.before is frame) for d in card.decisions] == [("inner_card", True)]
    inner, outer = cand(115, 120, 485, 640, 0.6), cand(100, 100, 500, 660, 0.55)
    inner.terms["fg_in"] = outer.terms["fg_in"] = 0.9
    assert promote_outer([inner, outer], diag)[0] is outer
    assert [(d.rule, d.before is inner) for d in outer.decisions] == [("promote_outer", True)]
    pair = Candidate(np.array([[900, 100], [900, 660], [100, 660], [100, 100]], float), "lines", 0.6,
                     dict(frame.terms, area=0.4))
    single = Candidate(np.array([[105, 105], [495, 105], [495, 655], [105, 655]], float), "lines", 0.5,
                       dict(frame.terms, area=0.2, ratio_dev=0.0, min_side=0.95))
    assert prefer_single_card([pair, single])[0] is single
    assert [(d.rule, d.before is pair) for d in single.decisions] == [("single_card", True)]


def test_results_carry_the_records(scene):
    path, _ = scene
    r = process(path, Options(classify=False))
    s = r.steps
    assert s.snap and s.level and s.align and s.anchor
    assert s.snap.reason or s.snap.chosen
    assert s.level.reason or s.level.angle
    assert s.align.reason or s.align.angle
    assert [c.name for c in s.anchor.corners] == ["TL", "TR", "BR", "BL"]
    assert all(c.reason or c.moved for c in s.anchor.corners)
    rec = json.loads(json.dumps(r.to_json()["steps"]))
    assert set(rec) == {"check", "snap", "level", "align", "anchor", "decisions"}
    off = process(path, Options(classify=False, skip=frozenset({"border_snap", "corner_anchor"}), align="edges")).steps
    assert off.snap is off.level is off.align is off.anchor is None


def test_completed_candidates_know_their_source(scene):
    path, _ = scene
    done = [c for c in process(path, Options(classify=False)).candidates if "+complete:" in c.source]
    assert done
    for c in done:
        d = c.decisions[0]
        assert d.rule == "complete" and c.source.startswith(d.before.source)
        assert c.source.endswith(("top", "right", "bottom", "left")[d.side])


def test_flat_and_given_outlines_have_no_records(scene):
    path, quad = scene
    for opts in (Options(classify=False, flat="yes"), Options(classify=False, given=Given(tuple(map(tuple, quad))))):
        r = process(path, opts)
        assert r.to_json()["steps"] == {"decisions": []}
        assert "adjustments" not in {LAYER_GROUPS[n] for n in available_layers(r)} and steps_image(r) is None


def test_outer_edges_merges_the_peaks_of_one_wide_edge():
    rec = SnapRecord(Frame(np.zeros((4, 2)), SIZE))
    rec.outer[1] = [(-30 / 750, False), (-29 / 750, False), (-28 / 750, True), (-20 / 750, False)]
    rec.proposals, rec.chosen = {1: -29 / 750}, (1,)
    assert rec.outer_edges(1) == [(-29 / 750, False, True), (-20 / 750, False, False)]


def test_layers_and_steps_image_draw_every_step(scene):
    path, _ = scene
    r = process(path, Options(classify=False))
    pool = [c for c in r.candidates if c.decisions]  # any candidate a rule produced: draws the decisions layer
    r.candidates.insert(0, pool[0])
    names = available_layers(r)
    assert names[-6:] == ["refined", "border snap", "align", "corner anchor", "fit", "glare"] and "decisions" in names
    for n in ("decisions", "border snap", "align", "corner anchor", "glare"):
        img = render_layer(r, n)
        assert img.shape[2] == 4 and img[..., 3].any(), n
    pic = steps_image(r)
    assert pic.ndim == 3 and pic.shape[2] == 3 and pic.shape[1] > 2 * SIZE[0]


def test_snap_layer_draws_the_moved_side_where_it_went():
    from card_straightener.layers import GREEN, Canvas, View, draw_snap

    w, h = SIZE
    quad = np.array([[200, 230], [200 + w, 230], [200 + w, 200 + h], [200, 200 + h]], float)
    rec = SnapRecord(Frame(quad, SIZE))
    snap_to_border(bordered_card(), quad, SIZE, Bend(), rec)
    c = Canvas((w + 400, h + 400))
    draw_snap(View(c), rec)
    x = round((200 + 0.12 * w) * c.s)  # left of the edge strips and the label
    green = np.flatnonzero((c.img[:, x, :3] == GREEN).all(axis=1)) / c.s
    assert len(green) and abs(green.min() - 200) < 5
