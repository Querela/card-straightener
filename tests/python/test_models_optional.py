"""Optional models (plan 17): every model is optional on its own, the pipeline runs with any
subset, a failing model is noted and skipped, and the split model steps (input, output) used by
the browser give the same result as the one-call versions."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from card_straightener import depth, layout, models
from card_straightener.hints import detect_json
from card_straightener.imageio import from_pixels, load_image
from card_straightener.layers import available_layers
from card_straightener.pipeline import Options, process, process_image
from card_straightener.synth import make_scene
from test_card_straightener import fake_card


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    d = tmp_path_factory.mktemp("models")
    s = make_scene(fake_card(), np.random.default_rng(5), (900, 1200), difficulty=0.3)
    path = d / "scene.png"  # lossless: the pixels path must see the same pixels
    cv2.imwrite(str(path), s.image)
    return path


@pytest.fixture(autouse=True)
def default_runner():
    models.set_runner(None)
    yield
    models.set_runner(None)


def fake_runner(name, index, x):
    """Deterministic stand-in outputs with the models' shapes."""
    n, c, h, w = x.shape
    if name == "depth":  # a near plateau in the middle
        out = np.zeros((1, h, w), np.float32)
        out[:, h // 4:3 * h // 4, w // 4:3 * w // 4] = 1.0
        return out
    if name == "ocr":  # three text lines, one in the title band
        out = np.zeros((1, 1, h, w), np.float32)
        for y in (30, 300, 400):
            out[0, 0, y:y + 12, 40:300] = 0.9
        return out
    return np.full((1, 1, h, w), 0.5, np.float32)  # edges


def test_models_are_optional_one_by_one():
    models.set_runner(fake_runner, lambda name: name == "depth")
    assert models.available("depth") and not models.available("ocr") and not models.available("edges")
    assert depth.available() and not layout.available()


def test_split_depth_matches_estimate_depth():
    models.set_runner(fake_runner, lambda name: True)
    bgr = np.random.default_rng(0).integers(0, 255, (300, 400, 3), np.uint8)
    x = depth.depth_input(bgr)
    assert x.dtype == np.float32 and x.shape[2] % 14 == 0 and x.shape[3] % 14 == 0
    split = depth.depth_from_output(fake_runner("depth", 0, x)[0], (400, 300))
    np.testing.assert_array_equal(depth.estimate_depth(bgr), split)
    assert split.shape == (300, 400)


def test_split_layout_matches_classify_layout():
    models.set_runner(fake_runner, lambda name: True)
    card = np.full((1048, 750, 3), 200, np.uint8)
    one = layout.classify_layout(card)
    two = layout.layout_from_prob(fake_runner("ocr", 0, layout.layout_input(card))[0, 0])
    assert one.to_json() == two.to_json()
    assert one.text_lines == 3 and one.title_lines == 1 and one.label == "partial_text"


def test_pipeline_without_any_model(scene):
    base = process(scene, Options(classify=False))
    models.set_runner(fake_runner, lambda name: False)
    r = process(scene, Options(depth=True, occlusion=True, edge_model=True))
    np.testing.assert_allclose(r.quad, base.quad, atol=1e-6)
    assert r.layout is not None and r.layout.label == "unknown"
    assert r.signals is not None and r.signals.depth is None
    assert "depth" not in available_layers(r)
    assert "edge_model" in r.analysis.codes and "model_failed" not in r.analysis.codes


def test_failing_model_is_noted_and_skipped(scene):
    base = process(scene, Options(classify=False))

    def broken(name, index, x):
        raise ValueError("corrupt file")

    models.set_runner(broken, lambda name: True)
    r = process(scene, Options(depth=True, occlusion=True, edge_model=True))
    np.testing.assert_allclose(r.quad, base.quad, atol=1e-6)
    notes = [w["message"] for w in r.analysis.warnings if w["code"] == "model_failed"]
    assert sorted(m.split()[0] for m in notes) == ["depth", "edges", "ocr"]
    assert "edge_model" not in r.analysis.codes  # the failure note says it already
    assert r.layout.label == "unknown" and not r.occlusion.edge_model_used
    assert not models.available("depth")  # not retried in this process
    json = detect_json(r, None)
    assert "depth" not in [layer["name"] for layer in json["layers"]]


def test_given_depth_map_is_used_like_a_computed_one(scene):
    models.set_runner(fake_runner, lambda name: name == "depth")
    computed = process(scene, Options(depth=True, classify=False))
    image = load_image(scene)
    pred = models.run("depth", 0, depth.depth_input(image.work))[0]
    models.set_runner(fake_runner, lambda name: False)  # nothing runs inside: the map comes in
    given = process_image(image, Options(depth=True, classify=False), depth_map=depth.depth_from_output(pred, image.work.shape[1::-1]))
    np.testing.assert_allclose(given.quad, computed.quad, atol=1e-6)
    assert given.signals.depth is not None and "depth" in available_layers(given)


def test_pixels_load_like_the_file(scene):
    a = load_image(scene)
    rgba = cv2.cvtColor(a.bgr, cv2.COLOR_BGR2RGBA)
    b = from_pixels(rgba, name="scene.png")
    np.testing.assert_array_equal(a.bgr, b.bgr)
    np.testing.assert_array_equal(a.work, b.work)
    assert b.alpha is None and b.scale == a.scale
    r = process_image(b, Options(classify=False))
    np.testing.assert_allclose(r.quad, process(scene, Options(classify=False)).quad, atol=1e-6)
