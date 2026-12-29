"""Several cards: choosing one and extracting all, in the pipeline, the backend and the browser. Apart from test_cards.py
(finding them), as each of the two takes about a minute and they can run side by side."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from card_straightener.imageio import from_pixels
from card_straightener.pipeline import DetectionError, Options, process_cards, process_image

from test_card_straightener import fake_card
from test_cards import layout, loaded, nearest, run

# --------------------------------------------------------------------------- choosing and extracting

@pytest.fixture(scope="module")
def grid():
    return layout(2, 2, tilt=3.0)


def test_process_cards_extracts_every_card(grid):
    img, quads = grid
    results = process_cards(loaded(img), Options(classify=False))
    assert [r.card for r in results] == [1, 2, 3, 4]
    assert sorted(nearest(quads, r.quad) for r in results) == [0, 1, 2, 3]  # each card once
    primary = run(img)
    np.testing.assert_array_equal(results[0].quad, primary.quad)  # card 1 is process_image's result
    np.testing.assert_array_equal(results[0].output, primary.output)
    assert results[2].to_json()["card"] == 3
    assert "extracted card 3" in next(w["message"] for w in results[2].analysis.warnings if w["code"] == "multiple_cards")
    assert len(process_cards(loaded(img), Options(classify=False), 2)) == 2


def test_choose_by_rank_and_point(grid):
    img, quads = grid
    listed = run(img).to_json()["cards"]
    third = run(img, card=3)
    assert third.card == 3 and nearest(quads, third.quad) == nearest(quads, listed[2]["quad"])
    for i, q in enumerate(quads):
        r = run(img, at=tuple(q.mean(0)))
        assert nearest(quads, r.quad) == i
    with pytest.raises(DetectionError, match="card 5 asked for, 4 found"):
        run(img, card=5)
    with pytest.raises(DetectionError, match="no card at"):
        run(img, at=(5.0, 5.0))  # the table in the corner


def test_single_mode_still_points_but_lists_nothing(grid):
    img, quads = grid
    with pytest.raises(DetectionError, match="single card mode"):
        run(img, single=True, card=2)
    r = run(img, single=True, at=tuple(quads[3].mean(0)))
    assert nearest(quads, r.quad) == 3


def test_flat_input_has_one_card():
    image = from_pixels(cv2.cvtColor(fake_card(), cv2.COLOR_BGRA2RGBA))  # transparent rounded corners: a flat scan
    r = process_image(image, Options(classify=False))
    assert r.flat and r.to_json()["cards"] == [{"rank": 1, "quad": np.round(r.quad, 2).tolist(), "score": None,
                                                 "rel_score": 1.0, "source": "flat"}]
    with pytest.raises(DetectionError, match="one card only"):
        process_image(image, Options(classify=False, card=2))


# --------------------------------------------------------------------------- picker: bridge and browser

def test_bridge_chooses_cards_without_detecting_again(grid, tmp_path):
    from test_webapp_bridge import load_server_module

    mod = load_server_module()
    img, quads = grid
    cv2.imwrite(str(tmp_path / "grid.png"), img)
    bridge = mod.Bridge([tmp_path], tmp_path / "ann.jsonl")
    assert bridge.options.masked_pass == "auto"
    assert mod.Bridge([tmp_path], tmp_path / "ann.jsonl", masked_pass="always").options.masked_pass == "always"
    path = str(tmp_path / "grid.png")
    first = bridge.detect(path)
    assert first["card"] == 1 and [c["rank"] for c in first["cards"]] == [1, 2, 3, 4]
    assert "multiple_cards" in [w["code"] for w in first["warnings"]]
    third = bridge.detect(path, bridge.choice({"card": "3"}))
    assert third["card"] == 3 and nearest(quads, third["quad"]) == nearest(quads, first["cards"][2]["quad"])
    assert len(bridge._detections) == 1  # the second card came from the same detection
    assert bridge.outline(path, bridge.choice({"card": "3"}))["quad"] == third["quad"]
    one = bridge.detect(path, bridge.choice({"single": "1"}))
    assert len(one["cards"]) == 1 and "multiple_cards" not in [w["code"] for w in one["warnings"]]
    assert one["quad"] == first["quad"]
    assert "card 7 asked for" in bridge.detect(path, bridge.choice({"card": "7"}))["error"]
    for bad in ({"card": "x"}, {"card": "0"}, {"at": "1"}):
        with pytest.raises(mod.BridgeError):
            bridge.choice(bad)
    bridge.cleanup()


def test_browser_select_reuses_the_detection(grid):
    import json

    from card_straightener import browser

    img, quads = grid
    rgba = cv2.cvtColor(img, cv2.COLOR_BGR2RGBA)
    browser.prepare(rgba.tobytes(), rgba.shape[1], rgba.shape[0], "grid")
    hint = json.loads(browser.run("grid", "{}"))
    assert hint["card"] == 1 and len(hint["cards"]) == 4
    det = browser._entry("grid").detection
    second = json.loads(browser.select("grid", json.dumps({"card": 2})))
    assert second["card"] == 2 and browser._entry("grid").detection is det
    assert nearest(quads, second["quad"]) == nearest(quads, hint["cards"][1]["quad"])
    at = json.loads(browser.select("grid", json.dumps({"at": list(quads[0].mean(0))})))
    assert nearest(quads, at["quad"]) == 0
    assert json.loads(browser.outline("grid"))["quad"] == at["quad"]  # outline and layers follow the chosen card
    single = json.loads(browser.run("grid", json.dumps({"single": True})))
    assert len(single["cards"]) == 1
