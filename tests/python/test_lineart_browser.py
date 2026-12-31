"""The line art as the page gets it (plan 30): the calls of the browser (lineart/browser.py), where the
worker runs the models between the steps, and the backend's route, compared with a plain run.
Pyodide itself is checked by scripts/pyodide/smoke_lineart.py."""

from __future__ import annotations

import json
from xml.etree import ElementTree

import cv2
import numpy as np
import pytest

from card_straightener import models
from card_straightener.lineart import Lineart, LineartOptions, Mark, browser, pictures
from card_straightener.lineart.options import from_json
from test_lineart import card  # noqa: F401  (fixture)

NAMES = ("edges", "ocr", "subject", "upscale", "click")


def fake(name, index, x):
    """Stand-in outputs with the models' shapes, made from the input."""
    if name == "click" and index == 0:
        return [np.full((1, 256, 64, 64), float(x["pixel_values"].mean()), np.float32), np.zeros((1, 256, 64, 64), np.float32)]
    if name == "click":
        assert x["input_labels"].dtype == np.int64
        masks = np.full((1, 1, 3, 256, 256), -1, np.float32)
        px, py = (x["input_points"][0, 0, 0] / 4).astype(int)
        for i, r in enumerate((10, 20, 30)):
            masks[0, 0, i, max(0, py - r):py + r, max(0, px - r):px + r] = 1
        return [np.array([[[0.5, 0.9, 0.1]]], np.float32), masks]
    n, c, h, w = x.shape
    if name == "upscale":
        return x.repeat(4, 2).repeat(4, 3)
    if name == "subject":
        out = np.zeros((1, 1, h, w), np.float32)
        out[..., h // 4:3 * h // 4, w // 4:3 * w // 4] = 1
        return out
    if name == "ocr":
        return np.zeros((1, 1, h, w), np.float32)
    grey = x.mean(1, keepdims=True)
    return np.abs(np.gradient(grey, axis=3)).astype(np.float32) / max(1e-6, float(np.ptp(grey)))


@pytest.fixture(autouse=True)
def clean():
    models.set_runner(fake, lambda name: False)  # not the installed ones
    yield
    models.set_runner(None)
    browser._cards.clear()
    browser._answers.clear()


def rgba(bgr):
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA)


def work(key: str, options: dict, colors: bool = False, composition: bool = False) -> tuple[dict, list[str]]:
    """The loop of the worker (detect/engine.js)."""
    ran: list[str] = []
    for _ in range(60):
        r = json.loads(browser.run(key, json.dumps(options), colors, composition))
        if "model" not in r:
            return r, ran
        ran.append(r["model"])
        x = {i["name"]: np.frombuffer(d, i["type"]).reshape(i["dims"]) for i, d in zip(r["inputs"], browser.inputs())}
        out = fake(r["model"], r["index"], x[""] if "" in x else x)
        out = out if isinstance(out, list) else [out]
        browser.provide([o.astype(np.float32).tobytes() for o in out], [list(o.shape) for o in out])
    raise AssertionError(f"does not come to an end: {ran}")


def test_same_drawing_as_a_plain_run(card):  # noqa: F811
    small = cv2.resize(card, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)
    settings = {"marks": [{"kind": "subject", "x": 0.5, "y": 0.4}]}
    h, w = small.shape[:2]
    browser.set_models(NAMES)
    browser.prepare(rgba(small).tobytes(), w, h, "a")
    info, ran = work("a", settings, colors=True)
    assert set(ran) == set(NAMES)
    assert info["models"]["subject"] and not info["models"]["figure"] and not info["failed"]
    data, shape = browser.picture("a", "result")
    got = np.frombuffer(data, np.uint8).reshape(shape)

    models.set_runner(fake, lambda name: name in NAMES)
    ref = Lineart(small).run(from_json(settings), colors=True)
    assert (got[..., 3] == 255 - ref.image).all()
    assert info["pictures"] == pictures.names(ref)
    assert browser.svg("a", "numbers", 300) == pictures.svg(ref, "numbers", 300)
    assert json.loads(browser.legend("a")) == ref.legend_json()


def test_a_changed_setting_runs_no_model_again(card):  # noqa: F811
    h, w = card.shape[:2]
    browser.set_models(NAMES)
    browser.prepare(rgba(card).tobytes(), w, h, "a")
    work("a", {})
    info, ran = work("a", {"detail_subject": 80})
    assert ran == [] and "edges" not in info["computed"]


def test_the_models_that_a_drawing_used_are_named_also_when_nothing_runs(card):  # noqa: F811
    h, w = card.shape[:2]
    browser.set_models(NAMES)
    browser.prepare(rgba(card).tobytes(), w, h, "a")
    used = [work("a", o)[0]["used"] for o in ({}, {}, {"find_subject": False}, {"text_fill": 0, "edges": 0, "drawing": 0, "find_subject": False, "upscale": False})]
    assert used[0] == used[1] and {"edges", "ocr", "subject"} <= set(used[0]) and "click" not in used[0]
    assert "subject" not in used[2] and "edges" in used[2] and used[3] == {}
    assert used[0]["edges"] == [{"index": 0, "sha256": models.MODELS["edges"]["files"][0].sha256}]


def test_the_composition_asks_for_the_depth_model(card):  # noqa: F811
    h, w = card.shape[:2]
    browser.set_models((*NAMES, "depth"))
    browser.prepare(rgba(card).tobytes(), w, h, "a")
    info, ran = work("a", {})
    assert "depth" not in ran and not set(pictures.COMPOSED) & set(info["pictures"])
    info, ran = work("a", {}, composition=True)
    assert ran == ["depth"] and "depth" in info["used"] and set(pictures.COMPOSED) <= set(info["pictures"])
    sizes = {tuple(browser.picture("a", name)[1]) for name in pictures.COMPOSED}
    x0, y0, x1, y1 = info["study_window"]
    assert len(sizes) == 1 and 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
    assert work("a", {"study_planes": 6}, composition=True)[1] == []


def test_a_failing_model_is_left_out(card):  # noqa: F811
    h, w = card.shape[:2]
    browser.set_models(["edges"])
    browser.prepare(rgba(card).tobytes(), w, h, "a")
    assert json.loads(browser.run("a"))["model"] == "edges"
    browser.mark_failed("edges", "out of memory")
    info = json.loads(browser.run("a"))
    assert info["sources"] == ["ink", "borders"] and info["failed"] == {"edges": "out of memory"}


def test_wrong_settings_are_an_error(card):  # noqa: F811
    h, w = card.shape[:2]
    browser.set_models([])
    browser.prepare(rgba(card).tobytes(), w, h, "a")
    for bad in ({"nonsense": 1}, {"colors": "many"}, {"colors": 1000}, {"window": [0, 0, 1]}, {"find_subject": 1}, {"marks": [{"kind": "subject"}]},
                {"size": None}, {"window": "all"}, {"tones": 1}, {"tones": 9}, {"light_look": "x"}, {"study_hidden": ["card"]}, {"study_hidden": "art"}, {"study_planes": 1}, {"study_shape_from": "x"}, []):
        assert "error" in json.loads(browser.run("a", json.dumps(bad))), bad


def test_settings_from_json():
    o = from_json({"colors": 8, "upscale": None, "ink": None, "window": [0.1, 0.1, 0.9, 0.5], "marks": [{"kind": "remove", "x": 0.2, "y": 1}]})
    assert o == LineartOptions(colors=8, window=(0.1, 0.1, 0.9, 0.5), marks=(Mark("remove", 0.2, 1.0),))
    assert from_json({"window": "art"}).window == "art"
    assert from_json({"window": None}) == from_json({}) == LineartOptions()


def test_pictures(card):  # noqa: F811
    r = Lineart(card).run(LineartOptions(edges=0), colors=True)
    names = pictures.names(r)
    assert set(names) == {"art", "filled", "flat", "planes", "lines", "tones", "light", "study_tones", "layout", "result", "colors", "numbers", "ink", "borders"}
    for name in names:
        assert pictures.picture(r, name).shape[2] == 4
    for name in ("subject", "edges", "nonsense"):
        with pytest.raises(KeyError):
            pictures.picture(r, name)
    with pytest.raises(KeyError):
        pictures.svg(r, "flat")


def test_route_of_the_backend(card, tmp_path):  # noqa: F811
    from card_straightener.cli import webapp

    cv2.imwrite(str(tmp_path / "card.png"), card)
    bridge = webapp.Bridge([tmp_path], tmp_path / "a.jsonl")
    ask = {"path": str(tmp_path / "card.png"), "options": {"colors": 6}}
    body, kind = bridge.lineart(ask)
    info = json.loads(body)
    assert kind.startswith("application/json") and "result" in info["pictures"]
    body, kind = bridge.lineart(ask | {"picture": "result"})
    assert kind == "image/png" and cv2.imdecode(np.frombuffer(body, np.uint8), -1).shape[1::-1] == tuple(info["size"])
    body, kind = bridge.lineart(ask | {"svg": "numbers", "dpi": 150})
    assert kind == "image/svg+xml" and ElementTree.fromstring(body) is not None
    body, _ = bridge.lineart({**ask, "options": {"pens": [{"code": "A", "hex": "ff0000"}]}, "legend": True})
    assert {c["pen"] for c in json.loads(body)["colors"]} == {"A"}
    for bad in ({"options": {"colors": 1}}, {"options": {"pens": [{"code": "A"}]}}, {"options": [1]}, {"dpi": 0}, {"dpi": "x"}, {"picture": "nonsense"}, {"path": "/etc/passwd"}):
        with pytest.raises(webapp.BridgeError):
            bridge.lineart(ask | bad)
    bridge.cleanup()


def test_palettes_of_the_backend(tmp_path):
    from card_straightener.cli import webapp

    (tmp_path / "good.json").write_text(json.dumps({"name": "Good", "colors": [{"code": "A", "hex": "#FF0000"}]}), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    (tmp_path / "empty.json").write_text(json.dumps({"name": "Empty", "colors": []}), encoding="utf-8")
    bridge = webapp.Bridge([tmp_path], tmp_path / "a.jsonl", palettes=tmp_path)
    answer = bridge.palettes()
    assert answer["palettes"] == [{"id": "good", "name": "Good", "colors": [{"code": "A", "hex": "ff0000"}]}]
    assert [e["file"] for e in answer["errors"]] == ["bad.json", "empty.json"]
    bridge.palettes_dir = tmp_path / "missing"
    assert bridge.palettes() == {"palettes": [], "errors": []}
    bridge.cleanup()


def test_the_shipped_palettes_are_sound():
    """The build puts them into the static page unchecked, by the names in vite.config.mjs."""
    import re

    from card_straightener import PROJECT_ROOT
    from card_straightener.lineart import pens

    names = re.findall(r"'([^']+)'", re.search(r"const PALETTES = \[(.*?)\]", (PROJECT_ROOT / "vite.config.mjs").read_text(encoding="utf-8"))[1])
    assert "ohuhu-kahuku-120" in names
    for name in names:
        path = PROJECT_ROOT / "data" / "pens" / f"{name}.json"
        assert pens.load(path).to_json() == {"id": name, **json.loads(path.read_text(encoding="utf-8"))}
        assert f"!data/pens/{name}.json" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
