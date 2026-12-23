"""Several cards in one photo (plan 20): the card list, its gates and the pipeline's warning."""

from __future__ import annotations

import math
import subprocess
import sys

import cv2
import numpy as np
import pytest

from card_straightener.candidates import Candidate
from card_straightener.candidates import generate_candidates
from card_straightener.cards import find_cards, masked_candidates, overlap, primary_card
from card_straightener.signals import compute_signals
from card_straightener.imageio import from_pixels
from card_straightener.pipeline import DetectionError, Options, process_cards, process_image
from card_straightener.synth import make_scene
from card_straightener.warp import card_size

from test_card_straightener import fake_card


def paste(canvas: np.ndarray, card_bgra: np.ndarray, quad: np.ndarray) -> None:
    """Warp a BGRA card onto the canvas at `quad` (TL TR BR BL), alpha-composited."""
    h, w = card_bgra.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    m = cv2.getPerspectiveTransform(src, np.float32(quad))
    size = (canvas.shape[1], canvas.shape[0])
    warped = cv2.warpPerspective(card_bgra, m, size, flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
    a = warped[..., 3:4].astype(np.float32) / 255
    canvas[:] = (warped[..., :3] * a + canvas * (1 - a)).astype(np.uint8)


def table(size: tuple[int, int], seed: int = 0) -> np.ndarray:
    """A plain, slightly noisy table top (w, h)."""
    rng = np.random.default_rng(seed)
    w, h = size
    base = np.full((h, w, 3), (120, 135, 150), np.float32)
    base += rng.normal(0, 4, (h, w, 3))
    return np.clip(base, 0, 255).astype(np.uint8)


def layout(cols: int, rows: int, card_w: int = 300, gap: int = 60, margin: int = 80, tilt: float = 0.0):
    """A photo with a grid of cards (slightly turned by `tilt` deg); returns (bgr, true quads)."""
    cw, ch = card_size(card_w)
    size = (2 * margin + cols * cw + (cols - 1) * gap, 2 * margin + rows * ch + (rows - 1) * gap)
    img = table(size)
    card = cv2.resize(fake_card(), (cw, ch), interpolation=cv2.INTER_AREA)
    quads = []
    a = math.radians(tilt)
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    for r in range(rows):
        for c in range(cols):
            x0, y0 = margin + c * (cw + gap), margin + r * (ch + gap)
            q = np.array([[x0, y0], [x0 + cw, y0], [x0 + cw, y0 + ch], [x0, y0 + ch]], np.float64)
            centre = q.mean(0)
            q = (q - centre) @ rot.T + centre
            paste(img, card, q)
            quads.append(q)
    return img, quads


def loaded(bgr: np.ndarray):
    return from_pixels(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def run(bgr: np.ndarray, **kw):
    return process_image(loaded(bgr), Options(classify=False, **kw))


def nearest(quads, quad) -> int:
    """Index of the true card whose centre is nearest to `quad`'s."""
    c = np.mean(quad, axis=0)
    return int(np.argmin([np.linalg.norm(q.mean(0) - c) for q in quads]))


def cand(quad, score=0.5, source="lines", **terms) -> Candidate:
    t = {"min_side": 1.0, "ratio_dev": 0.0, "outside": 0.0, "area": 0.1} | terms
    return Candidate(np.asarray(quad, np.float64), source, score, t, [1.0] * 4)


def rect(x, y, w=63, h=88):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


# --------------------------------------------------------------------------- overlap and gates

def test_overlap_with_nearly_shared_side():
    """cv2.intersectConvexConvex gave 0 here (OpenCV 5.1): two nested quads sharing the left side (image03)."""
    a = np.array([[64.3, 74.4], [679.3, 76.6], [686.6, 938.3], [52.9, 938.6]])
    b = np.array([[63.9, 108.9], [650.0, 109.2], [656.5, 905.3], [53.3, 904.2]])
    assert overlap(b, a) > 0.99
    assert 0.85 < overlap(a, b) < 0.9
    sq = np.array(rect(0, 0, 2, 2), float)
    assert overlap(sq, sq + [1, 1]) == pytest.approx(0.25)
    assert overlap(sq, sq + [5, 0]) == 0.0


def test_find_cards_gates():
    cands = [
        cand(rect(0, 0), 0.50),                                   # primary
        cand(rect(2, 2, 60, 84), 0.48),                           # nested in the primary: same card
        cand(rect(100, 0), 0.45, source="lines+complete:top"),    # a completed side: not counted
        cand(rect(200, 0), 0.40, min_side=0.5),                   # a weak side
        cand(rect(300, 0), 0.40, ratio_dev=0.1),                  # wrong ratio
        cand(rect(400, 0), 0.10),                                 # far weaker than the primary
        cand(rect(500, 0, 20, 28), 0.40, area=0.01),              # much smaller
        cand(rect(600, 0), 0.42),                                 # another card
        cand(rect(610, 5), 0.41),                                 # the same other card again
    ]
    cards = find_cards(cands, 1000.0)
    assert [k.rank for k in cards] == [1, 2]
    assert cards[1].candidate == 7 and cards[1].rel_score == pytest.approx(0.84)
    assert find_cards([], 1000.0) == []


# --------------------------------------------------------------------------- pipeline

@pytest.mark.parametrize("cols,rows,tilt", [(2, 1, 0.0), (2, 2, 3.0)])
def test_several_cards_are_listed(cols, rows, tilt):
    img, quads = layout(cols, rows, tilt=tilt)
    r = run(img)
    assert len(r.cards) == cols * rows
    assert "multiple_cards" in r.analysis.codes
    rec = r.to_json()
    assert rec["card"] == 1 and len(rec["cards"]) == cols * rows
    # every true card is matched by one listed card (centres within 3 % of the card width)
    centres = [np.mean(c["quad"], axis=0) for c in rec["cards"]]
    for q in quads:
        d = min(np.linalg.norm(c - q.mean(0)) for c in centres)
        assert d < 0.03 * np.linalg.norm(q[1] - q[0]), d


def test_single_mode_lists_only_the_primary():
    img, _ = layout(2, 1)
    many, one = run(img), run(img, single=True)
    assert len(one.cards) == 1 and "multiple_cards" not in one.analysis.codes
    np.testing.assert_allclose(one.quad, many.quad)  # the primary card is the same either way


def test_single_card_scenes_list_one_card():
    rng = np.random.default_rng(7)
    card = fake_card()
    for _ in range(3):
        scene = make_scene(card, rng, (900, 1200), difficulty=0.6)
        r = run(scene.image)
        assert len(r.cards) == 1, [k.source for k in r.cards]
        assert "multiple_cards" not in r.analysis.codes


# --------------------------------------------------------------------------- masked pass (plan 21)

def detection_stage(bgr: np.ndarray):
    work = loaded(bgr).work
    sig = compute_signals(work)
    h, w = sig.mag.shape
    return sig, generate_candidates(sig), math.hypot(w, h), w / bgr.shape[1]


def test_masked_candidates_leave_the_found_card_out():
    img, quads = layout(2, 1)
    sig, cands, diag, scale = detection_stage(img)
    first = primary_card(cands)
    extra = masked_candidates(sig, first, diag)
    assert extra and all(c.source.startswith("mask:") for c in extra)
    # nothing inside the masked card, and the other card is among the new candidates
    assert all(overlap(c.quad, first[0].quad) < 0.5 for c in extra)
    other = quads[1 - nearest(quads, first[0].quad / scale)] * scale
    assert any(overlap(c.quad, other) > 0.9 and overlap(other, c.quad) > 0.9 for c in extra)


def test_masked_pass_only_appends_candidates():
    img, _ = layout(2, 1)
    sig, cands, diag, _ = detection_stage(img)
    before = [c.quad.copy() for c in cands]
    cards = find_cards(cands, diag, sig, "always")
    assert len(cards) == 2
    # both cards masked: little or nothing left to append, but the existing candidates stay as they were
    assert len(cands) >= len(before) and all(np.array_equal(a, c.quad) for a, c in zip(before, cands))
    assert all(k.candidate < len(cands) for k in cards)
    with pytest.raises(ValueError):
        find_cards(cands, diag, sig, "sometimes")


@pytest.mark.parametrize("skip, runs", [(frozenset(), True), (frozenset({"inner_card"}), False),
                                        (frozenset({"inner_pass"}), False), (frozenset({"bend"}), True)])
def test_skip_reaches_the_further_cards_inner_rule(monkeypatch, skip, runs):
    """Plan 25: the ablation's "inner_card" / "inner_pass" switch off `inner_cards` (every further card) too."""
    import card_straightener.cards as cards_mod
    calls = []
    monkeypatch.setattr(cards_mod, "inner_cards", lambda *a: calls.append(a))
    img, _ = layout(2, 1)
    sig, cands, diag, _ = detection_stage(img)
    assert len(find_cards(cands, diag, sig, "off", skip=skip)) == 2
    assert len(find_cards(cands, diag, sig, "always", skip=skip)) == 2
    assert len(calls) == (2 if runs else 0)


def test_pipeline_passes_the_skip_to_the_card_list(monkeypatch):
    import card_straightener.pipeline as pipeline_mod
    seen = []
    real = pipeline_mod.find_cards
    monkeypatch.setattr(pipeline_mod, "find_cards", lambda *a: seen.append(a[-1]) or real(*a))
    img, _ = layout(2, 1)
    run(img, skip=frozenset({"inner_card"}))
    assert seen == [frozenset({"inner_card"})]


def test_forced_masked_pass_adds_nothing_on_single_cards():
    rng = np.random.default_rng(7)
    card = fake_card()
    for _ in range(3):
        scene = make_scene(card, rng, (900, 1200), difficulty=0.6)
        r = run(scene.image, masked_pass="always")
        assert len(r.cards) == 1, [k.source for k in r.cards]


def test_mask_rounds_are_recorded_and_drawn():
    from card_straightener.debug import cards_image
    from card_straightener.layers import available_layers, render_layer

    img, _ = layout(2, 1)
    r = run(img)  # auto: two cards found, so the masked pass runs
    assert [k.found_in for k in r.cards] == [0, 0]
    assert r.mask_rounds and r.mask_rounds[0].round == 1 and r.mask_rounds[0].masked == [1, 2]
    assert r.mask_rounds[-1].added == []  # the last round found nothing
    rec = r.to_json()
    assert rec["mask_rounds"][0]["masked"] == [1, 2] and [c["round"] for c in rec["cards"]] == [0, 0]
    assert "cards" in available_layers(r)
    layer = render_layer(r, "cards")
    assert layer.ndim == 3 and layer.shape[2] == 4 and layer[..., 3].any()
    assert cards_image(r) is not None

    off = run(img, masked_pass="off")
    assert off.mask_rounds == [] and "cards" in available_layers(off)  # still two cards to show
    single = run(make_scene(fake_card(), np.random.default_rng(7), (900, 1200), difficulty=0.6).image)
    assert "cards" not in available_layers(single) and cards_image(single) is None


def test_cli_masked_pass_needs_the_card_list(tmp_path):
    out = subprocess.run([sys.executable, "-m", "card_straightener.cli.extract", "--single", "--masked-pass", "always",
                          str(tmp_path / "x.jpg"), "-o", str(tmp_path)], capture_output=True, text=True)
    assert out.returncode == 2 and "--masked-pass needs the card list" in out.stderr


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
    from test_picker_bridge import load_server_module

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
