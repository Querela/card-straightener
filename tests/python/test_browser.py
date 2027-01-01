"""The browser's calls (browser.py, plan 17) in CPython: the same hint as the bridge, the model
steps around the pipeline, layers as RGBA. Pyodide itself is checked by scripts/pyodide/smoke.mjs."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from card_straightener import browser, models
from card_straightener.hints import detect_json
from card_straightener.pipeline import Options, process
from card_straightener.synth import make_scene
from test_card_straightener import fake_card
from test_finder import one_card
from test_models_optional import fake_runner


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    d = tmp_path_factory.mktemp("browser")
    s = make_scene(fake_card(), np.random.default_rng(7), (900, 1200), difficulty=0.3)
    path = d / "scene.png"
    cv2.imwrite(str(path), s.image)
    rgba = cv2.cvtColor(s.image, cv2.COLOR_BGR2RGBA)
    return path, rgba


@pytest.fixture(autouse=True)
def default_runner():
    models.set_runner(None)
    yield
    models.set_runner(None)


def strip(hint):
    return {k: v for k, v in hint.items() if k not in ("timings", "path", "models")}


def test_hint_equals_the_bridge(scene):
    path, rgba = scene
    browser.set_models([])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k1")
    hint = json.loads(browser.run("k1", "{}"))
    hint = json.loads(browser.apply_layout("k1", None))
    models.set_runner(fake_runner, lambda name: False)  # the bridge without any model
    ref = detect_json(process(path, Options()), None)
    assert strip(hint) == strip(ref)
    assert hint["models"] == {"depth": False, "finder": False, "ocr": False, "edges": False}
    assert hint["metrics"]["layout"]["layout"] == "unknown"


def test_model_steps_around_the_pipeline(scene):
    path, rgba = scene
    browser.set_models(["depth", "ocr"])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k2")
    data, shape = browser.depth_input("k2")
    x = np.frombuffer(data, np.float32).reshape(shape)
    pred = fake_runner("depth", 0, x)
    browser.run("k2", "{}", pred.tobytes(), list(pred.shape))
    data, shape = browser.layout_input("k2")
    prob = fake_runner("ocr", 0, np.frombuffer(data, np.float32).reshape(shape))
    hint = json.loads(browser.apply_layout("k2", prob.tobytes(), list(prob.shape)))
    assert hint["models"] == {"depth": True, "finder": False, "ocr": True, "edges": False}
    assert "depth" in [layer["name"] for layer in hint["layers"]]
    models.set_runner(fake_runner, lambda name: name in ("depth", "ocr"))  # the same models inside CPython
    ref = detect_json(process(path, Options(depth=True)), None)
    assert strip(hint) == strip(ref)


def test_steps_are_reported(scene):
    _, rgba = scene
    browser.set_models([])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k6")
    heard: list[str] = []
    hint = json.loads(browser.run("k6", json.dumps({"occlusion": True}), on_step=heard.append))
    assert heard == ["cards", "outline", "corners", "occlusion"]
    heard.clear()
    again = json.loads(browser.select("k6", json.dumps({"card": 1}), heard.append))  # no new detection: from the outline on
    assert heard == ["outline", "corners", "occlusion"]
    assert strip(again) == strip(hint)


def test_card_finder_runs_before_the_pipeline(scene):
    path, rgba = scene
    browser.set_models(["finder"])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k5")
    data, shape = browser.finder_input("k5")
    cells = one_card(np.frombuffer(data, np.float32).reshape(shape))
    browser.run("k5", '{"check": false}', None, None, cells.tobytes(), list(cells.shape))
    hint = json.loads(browser.apply_layout("k5", None))
    assert hint["models"]["finder"] and "learned cards" in [layer["name"] for layer in hint["layers"]]
    models.set_runner(lambda name, index, x: one_card(x), lambda name: name == "finder")
    ref = detect_json(process(path, Options(finder=True, check=False)), None)
    assert strip(hint) == strip(ref)
    # with the check (the default), the finder only proposes, and nothing else differs either
    browser.run("k5", "{}", None, None, cells.tobytes(), list(cells.shape))
    hint = json.loads(browser.apply_layout("k5", None))
    assert "outlines compared" in [layer["name"] for layer in hint["layers"]]
    models.set_runner(lambda name, index, x: one_card(x), lambda name: name == "finder")
    assert strip(hint) == strip(detect_json(process(path, Options()), None))


def test_failed_model_is_noted(scene):
    _, rgba = scene
    browser.set_models(["ocr"])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k3")
    browser.mark_failed("depth", "Error: corrupt file")
    browser.run("k3", "{}")
    hint = json.loads(browser.apply_layout("k3", None))
    assert [w["code"] for w in hint["warnings"]].count("model_failed") == 1


def test_outline_and_layers(scene):
    _, rgba = scene
    browser.set_models([])
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "k4")
    hint = json.loads(browser.run("k4", json.dumps({"occlusion": True, "edge_model": True})))
    assert "edge_model" in [w["code"] for w in hint["warnings"]]  # no JSPI in CPython: noted, not fatal
    out = json.loads(browser.outline("k4"))
    assert len(out["quad"]) == 4 and out["outline"]
    for name in [layer["name"] for layer in hint["layers"]]:
        data, shape = browser.layer("k4", name)
        assert shape[2] == 4 and len(data) == np.prod(shape)  # some at the work size, as the bridge renders them
    with pytest.raises(KeyError):
        browser.layer("k4", "depth")


def test_old_pictures_are_dropped(scene):
    _, rgba = scene
    small = np.ascontiguousarray(rgba[::4, ::4])
    for i in range(browser.KEEP + 1):
        browser.prepare(small.tobytes(), small.shape[1], small.shape[0], f"old{i}")
    with pytest.raises(KeyError):
        browser.depth_input("old0")
