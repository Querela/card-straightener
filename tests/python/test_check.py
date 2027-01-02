"""The choice between several finished outlines by the known designs (check.py, plan 59)."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from card_straightener import art, check, cutoff, fields, finder, models, pipeline, prints
from card_straightener.cards import primary_card, with_finder_outlines
from card_straightener.candidates import score_quad
from card_straightener.finder import Found
from card_straightener.imageio import LoadedImage, from_pixels, load_image
from card_straightener.pipeline import Options, corner_error, detect, process_image
from card_straightener.signals import compute_signals
from card_straightener.steps import CheckRecord
from card_straightener.synth import make_scene
from test_card_straightener import fake_card


@pytest.fixture(scope="module")
def scene(tmp_path_factory) -> tuple[LoadedImage, np.ndarray]:
    s = make_scene(fake_card(), np.random.default_rng(3), (900, 1200), difficulty=0.3)
    p = Path(tmp_path_factory.mktemp("check")) / "scene.png"
    cv2.imwrite(str(p), s.image)
    return load_image(p), s.quad


@pytest.fixture
def known(monkeypatch):
    """The synthetic card is the only known design."""
    v = art.edge_vector(fake_card()[..., :3])
    monkeypatch.setattr(prints, "designs", lambda: v[None])


@pytest.fixture
def no_models(monkeypatch):
    monkeypatch.setattr(models, "available", lambda name: False)


def grown(quad: np.ndarray, share: float) -> np.ndarray:
    return quad.mean(0) + (quad - quad.mean(0)) * share


def decide(before: float, *others: float) -> tuple[float, CheckRecord, list[float]]:
    """Outlines that are only their similarity; the last list: which ones were finished."""
    record, done = CheckRecord(), []
    out = check.best_outline(before, ((str(i), o) for i, o in enumerate(others)), lambda o: done.append(o) or o, lambda o: o, record)
    return out, record, done


def test_only_a_clearly_more_similar_outline_is_taken():
    out, record, done = decide(0.30, 0.33, 0.45)
    assert out == 0.45 and record.chosen == 2 and done == [0.45] and not record.reason
    assert record.to_json() == {"similarity": {"normal": 0.3, "0": 0.33, "1": 0.45}, "chosen": "1", "reason": ""}


def test_the_next_one_is_finished_if_that_spoils_the_best():
    record = CheckRecord()
    out = check.best_outline(0.2, [("print", 0.46), ("finder", 0.44)], lambda o: 0.27 if o == 0.46 else o, lambda o: o, record)
    assert out == 0.44 and record.tried[record.chosen].name == "finder"


@pytest.mark.parametrize("finder, lines, chosen", [(0.44, 0.47, "finder"), (0.44, 0.50, check.LINES), (None, 0.24, "normal")])
def test_an_outline_from_three_lines_has_to_beat_all_others(finder, lines, chosen):
    record = CheckRecord()
    others = ([("finder", finder)] if finder else []) + [(check.LINES, lines)]
    check.best_outline(0.2, others, lambda o: o, lambda o: o, record)
    assert record.tried[record.chosen].name == chosen and len(record.tried) == len(others) + 1


@pytest.mark.parametrize("before, others, reason", [
    (0.40, [0.42], "clearly more"),  # about as good
    (0.10, [0.20], "no known design"),  # a custom card: all are unlike every design
    (0.40, [], "no other"),
])
def test_else_the_normal_outline_stays(before, others, reason):
    out, record, _ = decide(before, *others)
    assert out == before and record.chosen == 0 and reason in record.reason


def test_a_side_inside_the_photo_is_no_cut(scene, monkeypatch):
    image, truth = scene
    w, h = image.size
    right = int(np.argmax([(truth[k] + truth[(k + 1) % 4])[0] for k in range(4)]))
    middle = truth[[right, (right + 1) % 4]].mean(0)[0]
    assert not cutoff.outside(truth, right, (w, h))
    assert cutoff.outside(truth, right, (int(middle) - 5, h))
    # proposed as cut off, but the print moves the side back into the photo
    sig = compute_signals(image.work)
    c = score_quad(image.to_work(truth), sig, "cut")
    monkeypatch.setattr(cutoff, "completed", lambda quads, sig: [(c, right)])
    monkeypatch.setattr(prints, "side_by_print", lambda bgr, q, side: (q, 0.5))
    monkeypatch.setattr(prints, "moved_to_print", lambda bgr, q, partly: (c.quad, 0.5))
    assert cutoff.best_completed([c.quad], image.work, sig) is None


@pytest.mark.parametrize("side", range(4))
def test_a_cut_card_is_found_from_three_lines(scene, side):
    """Without any outline to start from but a rough one; each side of the photo in turn. It is only a
    start: the ratio alone places the missing side, and the print corrects it afterwards."""
    photo, truth = scene
    x0, y0 = truth.min(0)
    x1, y1 = truth.max(0)
    d = 0.08 * (x1 - x0)
    w, h = photo.size
    left, top, right, bottom = [(0, int(y0 + d), w, h), (0, 0, int(x1 - d), h), (0, 0, w, int(y1 - d)), (int(x0 + d), 0, w, h)][side]
    image = from_pixels(photo.bgr[top:bottom, left:right, ::-1], name="cut.png")
    card = image.to_work(truth - (left, top))
    found = cutoff.from_lines(compute_signals(image.work), grown(card, 0.8))
    best = min(found, key=lambda f: corner_error(f[0].quad, card))
    assert corner_error(best[0].quad, card) < 0.05 and best[0].source == "cut:lines"
    assert pipeline.cut_by_print(dataclasses.replace(best[0], terms=best[0].terms | {"print": 0.5}))


def test_three_lines_of_another_card_are_left_alone(scene):
    image, _ = scene
    corner = np.array([[0, 0], [20, 0], [20, 28], [0, 28]], float)
    assert cutoff.from_lines(compute_signals(image.work), corner) == []


def test_missing_share_is_the_area_outside_the_photo():
    card = np.array([[0.1, 0.0], [600.2, 0.1], [600.0, 880.0], [0.0, 880.1]])
    assert cutoff.missing_share(card, (600, 800)) == pytest.approx(80 / 880, abs=0.001)
    assert cutoff.missing_share(card, (601, 881)) == pytest.approx(0.0, abs=1e-6)


def test_a_bend_that_spoils_the_print_is_left_out(monkeypatch):
    plain, bowed = SimpleNamespace(like=0.44, border_notes=[]), SimpleNamespace(like=0.27, border_notes=[])
    monkeypatch.setattr(pipeline, "looks_known", lambda bgr, o, opts: o.like)
    monkeypatch.setattr(pipeline, "bent", lambda det, o, timings, snapped=True: bowed)
    det = SimpleNamespace(image=SimpleNamespace(bgr=None), options=None)
    assert pipeline.bent_unspoiled(det, plain, {}) is plain
    bowed.like = 0.42  # about the same: the bend stays
    assert pipeline.bent_unspoiled(det, plain, {}) is bowed


def test_a_cut_side_is_placed_by_the_visible_print(scene, known):
    """A visible side that starts wrong is corrected as well, and what lies outside the photo does not count."""
    image, truth = scene
    edge = int(truth[:, 0].max() - 0.06 * np.ptp(truth[:, 0]))
    photo = image.bgr[:, :edge]
    wrong = truth.copy()
    wrong[1] += (0.03 * np.ptp(truth[:, 0]), 0.04 * np.ptp(truth[:, 0]))
    moved, fits = prints.moved_to_print(photo, wrong, partly=True)
    assert corner_error(moved, truth) < 0.4 * corner_error(wrong, truth)
    assert fits > prints.similarity(photo, wrong, partly=True)


def test_nothing_more_is_made_than_needed():
    def never():
        raise AssertionError("asked for")
        yield

    assert check.best_outline(0.7, never(), lambda o: o, lambda o: o, CheckRecord()) == 0.7

    def one_is_enough():
        yield "finder", 0.8
        raise AssertionError("asked for")

    assert check.best_outline(0.2, one_is_enough(), lambda o: o, lambda o: o, CheckRecord()) == 0.8


def test_the_finished_outline_counts_not_the_first_impression():
    out, record = check.best_outline(0.4, [("a", 0.5)], lambda o: 0.41, lambda o: o, r := CheckRecord()), r
    assert out == 0.4 and record.chosen == 0


def test_a_wrong_normal_outline_gives_way(scene, known, no_models, monkeypatch):
    image, truth = scene
    found = pipeline.generate_candidates
    sig_quad = image.to_work(truth)

    def inner_first(sig, skip=frozenset()):
        wrong = score_quad(grown(sig_quad, 0.8), sig, "wrong")
        others = found(sig, skip)
        wrong.score = 1.5 * others[0].score
        return [wrong, *others]

    monkeypatch.setattr(pipeline, "generate_candidates", inner_first)
    off = process_image(image, Options(classify=False, check=False))
    on = process_image(image, Options(classify=False, check=True))
    assert corner_error(on.quad, truth) < 0.01 < corner_error(off.quad, truth), on.steps.check.to_json()
    assert on.steps.to_json()["check"]["chosen"] == "print" and on.decisions


def test_a_right_outline_is_the_same_with_and_without(scene, known, no_models):
    image, _ = scene
    off, on = (process_image(image, Options(classify=False, check=c)) for c in (False, True))
    assert np.array_equal(off.quad, on.quad) and off.bend == on.bend and np.array_equal(off.output, on.output)


def test_trusting_options_are_not_checked(scene, known, no_models):
    image, _ = scene
    assert process_image(image, Options(classify=False, check=True, official=True)).steps.check is None


@pytest.mark.parametrize("broken", ["missing", "damaged"])
def test_without_the_designs_it_works_as_before(scene, no_models, monkeypatch, tmp_path, broken):
    image, _ = scene
    file = tmp_path / "eras.npz"
    if broken == "damaged":
        file.write_bytes(b"no zip file")
    monkeypatch.setattr(fields, "DATA", file)
    prints.designs.cache_clear()
    try:
        off = process_image(image, Options(classify=False, check=False))
        for o in ({"check": True}, {"official": True}):
            r = process_image(image, Options(classify=False, **o))
            assert np.array_equal(r.quad, off.quad) and r.steps.check is None
            note = next(w for w in r.analysis.warnings if w["code"] == "check_unavailable")
            assert "eras.npz" in note["message"] and "install" in note["message"]
    finally:
        prints.designs.cache_clear()


def test_without_the_finder_a_note_says_how_to_get_it(scene, known, no_models):
    image, _ = scene
    codes = {c: process_image(image, Options(classify=False, check=c)).analysis for c in (False, True)}
    assert "check_limited" not in codes[False].codes
    note = next(w for w in codes[True].warnings if w["code"] == "check_limited")
    assert note["severity"] == "info" and "models finder" in note["message"]


def test_a_failing_finder_does_not_stop_it(scene, known, monkeypatch):
    image, _ = scene
    monkeypatch.setattr(models, "available", lambda name: name == "finder")

    def fails(_img):
        raise models.ModelFailed("finder", "broken")

    monkeypatch.setattr(finder, "find", fails)
    assert process_image(image, Options(classify=False, check=True)).steps.check is not None


def test_the_finders_outlines_join_the_card_list(scene):
    image, truth = scene
    sig, quad = compute_signals(image.work), image.to_work(truth)
    same, inner, away = Found(quad + 1, 0.9), Found(grown(quad, 0.8), 0.9), Found(quad * 0.1, 0.9)
    left, right = (np.stack([quad[0] * (1 - a) + quad[1] * a, quad[0] * (1 - b) + quad[1] * b, quad[3] * (1 - b) + quad[2] * b,
                             quad[3] * (1 - a) + quad[2] * a]) for a, b in ((0.0, 0.48), (0.52, 1.0)))

    def cards(*found: Found, like=lambda q: 0.0):
        cands = [score_quad(quad, sig, "first")]
        return with_finder_outlines(primary_card(cands), cands, sig, list(found), like), cands

    assert [(k.rank, k.other) for k in cards(same)[0]] == [(1, None)]  # says nothing new
    listed, cands = cards(inner)
    assert len(listed) == 1 and cands[listed[0].other].source == "finder"  # a second opinion
    listed, _ = cards(same, away)
    assert [(k.rank, k.source) for k in listed] == [(1, "first"), (2, "finder")]  # one more card
    # A rectangle around two cards gives way only if the designs know one of them.
    two = Found(left, 0.9), Found(right, 0.9)
    assert len(cards(*two)[0]) == 1
    listed, _ = cards(*two, like=lambda q: 0.5 if q is left else 0.1)
    assert [k.rank for k in listed] == [1, 2] and all(k.source == "finder" for k in listed)


def test_a_card_only_the_finder_sees_is_found(scene, known, monkeypatch):
    image, truth = scene
    monkeypatch.setattr(pipeline, "generate_candidates", lambda sig, skip=frozenset(): [])
    found = [Found(image.to_work(truth), 0.9)]
    det = detect(image, Options(classify=False, check=True), found=found)
    assert len(det.cards) == 1 and dataclasses.asdict(det.cards[0])["source"] == "finder"


def test_a_hint_tells_known_from_unknown_cards(monkeypatch):

    from card_straightener import identity
    from card_straightener.analysis import Analysis

    monkeypatch.setattr(identity, "available", lambda: True)
    monkeypatch.setattr(identity, "name_of", lambda card, language: "Mimikyu")
    card = np.zeros((20, 14, 3), np.uint8)
    for likeness, code in ((0.9, ["known_card"]), (0.66, []), (0.4, ["maybe_custom"])):
        monkeypatch.setattr(identity, "by_picture", lambda c, likeness=likeness: SimpleNamespace(card=SimpleNamespace(id="sm9-245"), likeness=likeness))
        a = Analysis()
        pipeline.note_known(a, card, {})
        assert a.codes == code and a.metrics["known_card"]["likeness"] == likeness
    a = Analysis()
    monkeypatch.setattr(identity, "available", lambda: False)
    pipeline.note_known(a, card, {})
    assert not a.warnings
