"""The learned card finder (finder.py, cards.with_found, plan 44), with made-up network answers: no model file needed."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from card_straightener import finder, models
from card_straightener.candidates import Candidate
from card_straightener.cards import CardHypothesis, corners_apart, with_found
from card_straightener.finder import Found
from card_straightener.layers import available_layers, render_layer
from card_straightener.pipeline import Options, corner_error, detect, process, process_image
from card_straightener.imageio import load_image
from card_straightener.signals import compute_signals
from card_straightener.synth import make_scene
from test_card_straightener import fake_card

QUAD = np.array([[300, 200], [580, 210], [570, 610], [290, 600]], float)


def cells_of(quads: list[tuple[np.ndarray, float]], shape: tuple[int, int], corners: list[tuple[float, float]] = ()) -> np.ndarray:
    """What the network would say for these cards (px of its input), and for marked corners."""
    out = np.zeros((1, 15, shape[0] // 4, shape[1] // 4), np.float32)
    for quad, score in quads:
        mid, extent = quad.mean(0) / 4, 100.0
        c, r = (int(v) for v in mid)
        out[0, 0, r, c] = score
        out[0, 1:3, r, c] = mid - [c + 0.5, r + 0.5]
        out[0, 3, r, c] = np.log(extent / 4)
        out[0, 4:12, r, c] = ((quad - quad.mean(0)) / extent).ravel()
    for x, y in corners:
        c, r = int(x / 4), int(y / 4)
        out[0, 12:15, r, c] = 0.9, x / 4 - c - 0.5, y / 4 - r - 0.5
    return out


def one_card(x: np.ndarray) -> np.ndarray:
    """A network that always sees one card, in the middle of its input."""
    h, w = x.shape[2:]
    return cells_of([(np.array([[0.3 * w, 0.2 * h], [0.6 * w, 0.2 * h], [0.6 * w, 0.75 * h], [0.3 * w, 0.75 * h]]), 0.8)], (h, w))


@pytest.fixture(autouse=True)
def default_runner():
    models.set_runner(None)
    yield
    models.set_runner(None)


def test_input_keeps_the_picture_at_the_upper_left():
    bgr = np.zeros((600, 800, 3), np.uint8)
    bgr[..., 0] = 255  # blue
    x = finder.finder_input(bgr)
    assert x.shape == (1, 3, 768, 1024) and x.dtype == np.float32
    np.testing.assert_allclose(x[0, :, 0, 0], [0, 0, 1])  # RGB
    tall = finder.finder_input(np.zeros((1000, 500, 3), np.uint8))
    assert tall.shape == (1, 3, 1024, 512)


def test_output_gives_the_corners_in_the_pictures_pixels():
    f = finder.SIDE / 2048
    found = finder.found_from_output(cells_of([(QUAD, 0.7)], (768, 1024)), (2048, 1536))
    assert len(found) == 1 and found[0].score == pytest.approx(0.7)
    np.testing.assert_allclose(found[0].quad, QUAD / f, atol=0.1)


def test_a_marked_corner_close_by_is_taken():
    near, far = QUAD[0] + [4, 3], QUAD[2] + [60, 60]
    found = finder.found_from_output(cells_of([(QUAD, 0.7)], (768, 1024), [near, far]), (1024, 768))
    np.testing.assert_allclose(found[0].quad[0], near, atol=0.1)
    np.testing.assert_allclose(found[0].quad[2], QUAD[2], atol=0.1)


def test_unsure_cards_and_art_windows_are_left_out():
    inner = QUAD.mean(0) + (QUAD - QUAD.mean(0)) * 0.6 + [0, 20]
    other = QUAD + [340, 0]
    found = finder.found_from_output(cells_of([(QUAD, 0.8), (inner, 0.5), (other, 0.1)], (768, 1024)), (1024, 768))
    assert [f.score for f in found] == [pytest.approx(0.8)]


# ------------------------------------------------------------------ the card list

@pytest.fixture(scope="module")
def signals():
    return compute_signals(np.random.default_rng(0).integers(0, 255, (768, 1024, 3), np.uint8))


def listed(*quads: np.ndarray) -> tuple[list[CardHypothesis], list[Candidate]]:
    cands = [Candidate(q, "lines", 1 - 0.1 * i) for i, q in enumerate(quads)]
    return [CardHypothesis(i + 1, c.quad, c.score, c.score, c.source, i) for i, c in enumerate(cands)], cands


def test_without_an_answer_nothing_changes(signals):
    cards, cands = listed(QUAD)
    assert with_found(cards, cands, signals, []) is cards and len(cands) == 1


def test_the_own_outline_stays_if_it_is_about_the_same(signals):
    cards, cands = listed(QUAD)
    out = with_found(cards, cands, signals, [Found(np.roll(QUAD + 3, 1, axis=0), 0.9)])  # another corner first: the same card
    assert [k.candidate for k in out] == [0] and out[0].source == "lines" and len(cands) == 1


def test_another_outline_replaces_the_own_one(signals):
    inner = QUAD.mean(0) + (QUAD - QUAD.mean(0)) * 0.8
    cards, cands = listed(inner)
    out = with_found(cards, cands, signals, [Found(QUAD, 0.9)])
    assert len(out) == 1 and out[0].rank == 1 and out[0].source == "finder"
    seed = cands[out[0].candidate]
    assert seed.quad is QUAD or np.array_equal(seed.quad, QUAD)
    assert [d.rule for d in seed.decisions] == ["finder"] and seed.decisions[0].before is cands[0]


def test_cards_only_one_of_both_saw_are_all_listed(signals):
    left, right = QUAD - [280, 0], QUAD + [300, 0]
    cards, cands = listed(QUAD, left)
    out = with_found(cards, cands, signals, [Found(QUAD + 2, 0.9), Found(right, 0.8)])
    assert [k.rank for k in out] == [1, 2, 3]
    assert out[0].quad is cards[0].quad  # the primary card stays the first
    assert {k.source for k in out} == {"lines", "finder"} and any(k.quad is cards[1].quad for k in out)


def test_corners_apart_is_a_share_of_the_diagonal():
    assert corners_apart(QUAD, QUAD) == 0
    assert corners_apart(QUAD + [0, 10], QUAD) == pytest.approx(10 / np.linalg.norm(QUAD[2] - QUAD[0]))


# ------------------------------------------------------------------ the pipeline

@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    s = make_scene(fake_card(), np.random.default_rng(5), (900, 1200), difficulty=0.3)
    path = tmp_path_factory.mktemp("finder") / "scene.png"
    cv2.imwrite(str(path), s.image)
    return path, s.quad


def test_a_card_that_was_missed_is_found_and_refined(scene):
    path, truth = scene
    image = load_image(path)
    rough = image.to_work(truth) + np.array([[4, -3], [-3, 4], [3, 3], [-4, 3]])  # as exact as the network is
    r = process_image(image, Options(classify=False))
    models.set_runner(lambda name, index, x: cells_of([(rough, 0.9)], x.shape[2:]), lambda name: name == "finder")
    det = detect(image, Options(classify=False, finder=True))
    det.cards[:] = with_found([], det.candidates, det.signals, det.found)  # as if the edge search had found nothing
    from card_straightener.pipeline import extract

    again = extract(det, 1)
    assert again.candidates[0].source == "finder"
    assert corner_error(again.quad, truth) < max(0.01, 1.5 * corner_error(r.quad, truth))


def test_missing_or_failing_network_changes_nothing(scene):
    path, _ = scene
    base = process(path, Options(classify=False))
    models.set_runner(lambda *a: None, lambda name: False)
    r = process(path, Options(classify=False, finder=True))
    np.testing.assert_array_equal(r.quad, base.quad)
    assert "finder" in r.analysis.codes and "learned cards" not in available_layers(r)

    def broken(name, index, x):
        raise ValueError("corrupt file")

    models.set_runner(broken, lambda name: name == "finder")
    r = process(path, Options(classify=False, finder=True))
    np.testing.assert_array_equal(r.quad, base.quad)
    assert "model_failed" in r.analysis.codes and "finder" not in r.analysis.codes


def test_layer_shows_what_was_seen(scene):
    path, _ = scene
    models.set_runner(lambda name, index, x: one_card(x), lambda name: name == "finder")
    r = process(path, Options(classify=False, finder=True))
    img = render_layer(r, "learned cards")
    assert img.shape[2] == 4 and img[..., 3].any()
