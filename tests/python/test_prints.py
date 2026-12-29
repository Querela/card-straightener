"""The known designs as a guide to the outline (prints.py). The "design" here is the synthetic card itself."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from card_straightener import art, prints
from card_straightener.candidates import Candidate, score_quad
from card_straightener.imageio import LoadedImage, load_image
from card_straightener.pipeline import Options, corner_error, detect, process_image
from card_straightener.refine import GradientField, refine_quad
from card_straightener.signals import compute_signals
from card_straightener.synth import make_scene
from test_card_straightener import fake_card


@pytest.fixture(scope="module")
def scene(tmp_path_factory) -> tuple[LoadedImage, np.ndarray]:
    s = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.3)
    p = Path(tmp_path_factory.mktemp("prints")) / "scene.png"
    cv2.imwrite(str(p), s.image)
    return load_image(p), s.quad


@pytest.fixture
def known(monkeypatch):
    """The synthetic card is a known design."""
    v = art.edge_vector(fake_card()[..., :3])
    monkeypatch.setattr(prints, "designs", lambda: v[None])


@pytest.fixture
def unknown(monkeypatch):
    v = np.random.default_rng(0).normal(size=(3, 2 * art.SIZE[0] * art.SIZE[1])).astype(np.float32)
    monkeypatch.setattr(prints, "designs", lambda: v / np.linalg.norm(v, axis=1, keepdims=True))


def inner(quad: np.ndarray, share: float) -> np.ndarray:
    return quad.mean(0) + (quad - quad.mean(0)) * share


def test_designs_are_unit_vectors_with_their_turned_copies():
    d = prints.designs()
    half = d.shape[1] // 2
    assert np.allclose(np.linalg.norm(d, axis=1), 1, atol=1e-3)
    assert np.allclose(d[len(d) // 2, :half], d[0, :half][::-1])


def test_a_clear_match_replaces_the_first_outline(scene, known):
    image, truth = scene
    sig, quad = compute_signals(image.work), image.to_work(truth)
    wrong, right = score_quad(inner(quad, 0.8), sig, "wrong"), score_quad(quad, sig, "right")
    wrong.score = 2 * right.score
    out = prints.prefer_known_print([wrong, right], image.work, sig)
    assert len(out) == 2 and out[0].source == "right" and out[0].decisions[-1].rule == "known_print"
    assert out[0].terms["print"] > out[0].terms["print_before"] + prints.GAIN


def test_a_weak_match_changes_nothing(scene, unknown):
    image, truth = scene
    sig, quad = compute_signals(image.work), image.to_work(truth)
    cands = [score_quad(inner(quad, 0.8), sig, "a"), score_quad(quad, sig, "b")]
    assert prints.prefer_known_print(cands, image.work, sig) is cands


def test_an_outline_as_good_as_the_others_stays(scene, known):
    image, truth = scene
    sig, quad = compute_signals(image.work), image.to_work(truth)
    cands = [score_quad(quad, sig, "first"), score_quad(inner(quad, 0.99), sig, "nearly the same")]
    assert prints.prefer_known_print(cands, image.work, sig) is cands


def test_moving_finds_the_print(scene, known):
    image, truth = scene
    quad = image.to_work(truth)
    moved, fits = prints.moved_to_print(image.work, inner(quad, 0.92))
    assert corner_error(inner(quad, 0.92), quad) > 0.03
    assert corner_error(moved, quad) < 0.015 and fits > prints.MOVE_CLEAR


def test_refinement_ignores_a_weak_match(scene, unknown):
    image, truth = scene
    field = GradientField(image.bgr)
    usual = refine_quad(field, truth, image.size)
    assert prints.refine_by_print(image.bgr, field, truth, usual) is usual


def test_no_candidates():
    assert prints.prefer_known_print([], np.zeros((10, 10, 3), np.uint8), None) == []


def test_the_option_is_off_by_default(scene, known):
    image, truth = scene
    plain, official = detect(image, Options(classify=False)), detect(image, Options(classify=False, official=True))
    assert not any("print" in c.terms for c in plain.candidates) and "known_print" not in plain.timings
    assert isinstance(official.candidates[0], Candidate) and "print" in official.candidates[0].terms
    assert corner_error(process_image(image, Options(classify=False, official=True)).quad, truth) < 0.01
