"""Tests for the line art (src/card_straightener/lineart/) on drawn pictures; no model is needed."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import fields, replace
from pathlib import Path
from xml.etree import ElementTree

import cv2
import numpy as np
import pytest

from card_straightener import art, edge_model, layout, models, stamps
from card_straightener.art import CardLayout
from card_straightener.fields import Field
from card_straightener.icons import Icon
from card_straightener.info import CardInfo
from card_straightener.layout import TextBox
from card_straightener.lineart import PRESETS, Lineart, LineartOptions, Mark, click, color_names, icons, numbers, pens, pictures, planes, preset, shading, steps, upscale, vector
from card_straightener.lineart import lines as ln
from card_straightener.lineart import subject as subject_mask
from card_straightener.lineart.flatten import flatten
from card_straightener.lineart.options import GREYS, from_json
from card_straightener.lineart.render import roles
from card_straightener.lineart.text import fill, letters

WHOLE = (0.0, 0.0, 1.0, 1.0)


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    monkeypatch.setattr(models, "available", lambda name: False)


def make_card() -> np.ndarray:
    """A yellow head with a drawn outline, eyes and a mouth on blue."""
    img = np.full((880, 630, 3), (200, 120, 40), np.uint8)
    cv2.circle(img, (315, 400), 180, (90, 220, 250), -1, cv2.LINE_AA)
    cv2.circle(img, (315, 400), 180, (20, 20, 20), 6, cv2.LINE_AA)
    for x in (250, 380):
        cv2.circle(img, (x, 360), 9, (30, 30, 30), -1, cv2.LINE_AA)
    return img


@pytest.fixture
def card() -> np.ndarray:
    return make_card()


def pieces(mask: np.ndarray) -> int:
    return cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)[0] - 1


def test_a_drawn_outline_gives_one_line(card):
    """An edge detector would mark both sides of it."""
    lines = Lineart(card).run(LineartOptions(window=WHOLE, text_fill=0)).lines
    s = 1024 / 880
    row = lines[round(470 * s)]  # below the eyes
    crossings = np.flatnonzero(np.diff(np.pad(row, 1).astype(int)) == 1)
    assert len(crossings) == 2
    half = np.sqrt(180 ** 2 - 70 ** 2)
    assert np.allclose(crossings, [(315 - half) * s, (315 + half) * s], atol=5)


# All values, as kept drawings have them: another default is no other drawing.
KEPT = {"size": 1024, "window": None, "subject_only": False, "upscale": None, "overflow": False, "text_fill": 100, "artwork_text": False, "find_subject": True,
        "remove_stamps": False, "remove_icons": False, "marks": [], "detail_subject": 50, "detail_background": 50, "edges": 100, "drawing": 0, "ink": None, "borders": None,
        "shortest": 100, "gap": 6, "colors": 14, "smoothing": 4, "min_area": 800, "small_details": 50, "join_colors": 0, "tones": 4, "tone_area": 1600, "tone_from": "lightness", "study_tones": 4, "study_tone_area": 1600, "study_tone_from": "lightness", "study_names": True, "study_hidden": (), "study_planes": 4, "study_plane_depth": 60, "study_plane_simplify": 50, "study_plane_area": 2, "study_plane_subject": True,
        "study_shape_from": "planes", "study_shape_polygons": False, "study_shape_area": 1.5, "study_lines": 8, "study_line_smooth": 50, "study_line_length": 8, "tones_as_colors": False,
        "light": 60, "light_base": "lines", "light_look": "areas", "light_on_colors": False, "light_on_numbers": False, "painted": False, "numbered": True, "color_names": False, "pens": [], "pens_only": False,
        "compare_pens": True, "poor_match": 9, "width": 100, "width_outline": 5, "width_inner": 3, "width_background": 2}


def test_the_same_settings_still_give_the_same_drawing(card, monkeypatch):
    """Else the pages must say so for kept drawings: raise OUTPUT.lineart in src/web/lib/maker.js, then run this with RENEW_OUTPUT=1.
    OpenCV may differ slightly between processors, so a few pixels may; the picture is mostly white, and a changed step moves 0.05 % or more."""
    root = Path(__file__).resolve().parents[2]
    number = re.search(r"OUTPUT = .*lineart: (\d+)", (root / "src/web/lib/maker.js").read_text(encoding="utf-8")).group(1)
    reference = root / "tests" / "fixtures" / f"output-lineart-{number}.png"
    cv2.ellipse(card, (315, 640), (140, 70), 20, 0, 360, (60, 60, 200), -1, cv2.LINE_AA)
    for k in range(6):
        cv2.line(card, (40 + 90 * k, 40), (90 + 90 * k, 160), (30, 30 * k, 250 - 30 * k), 5 + 2 * k, cv2.LINE_AA)
    monkeypatch.setattr(steps.sj, "available", lambda: ("subject",))
    monkeypatch.setattr(steps.sj, "find", lambda art, _: cv2.circle(np.zeros(art.shape[:2], np.uint8), (366, 465), 210, 1, -1))  # the head, for the outline
    assert set(KEPT) == {f.name for f in fields(LineartOptions)}
    r = Lineart(card).run(from_json(KEPT), colors=True)
    shown = [r.image, cv2.cvtColor(r.colors, cv2.COLOR_BGR2GRAY), cv2.cvtColor(numbers.picture(r.numbers(), r.options.px(1), None), cv2.COLOR_BGR2GRAY)]
    now = np.hstack([cv2.resize(p, (512, 716), interpolation=cv2.INTER_AREA) for p in shown])
    if os.environ.get("RENEW_OUTPUT"):
        cv2.imwrite(str(reference), now)
    assert reference.exists(), "no reference for this output number: run this test with RENEW_OUTPUT=1"
    then = cv2.imread(str(reference), cv2.IMREAD_GRAYSCALE)
    share = float((cv2.absdiff(now, then) > 16).mean())
    assert share <= 0.0002, f"another drawing than before ({share:.3%} of the pixels). If that is on purpose, raise OUTPUT.lineart, then RENEW_OUTPUT=1"


def test_result_is_black_on_white_and_repeatable(card):
    a, b = (Lineart(card).run(LineartOptions(), colors=True) for _ in range(2))
    assert a.image.shape[0] == 2048 and a.image.dtype == np.uint8 and a.image.ndim == 2
    assert a.image.min() == 0 and np.median(a.image) == 255
    assert np.array_equal(a.image, b.image) and np.array_equal(a.colors, b.colors)
    assert a.sources == ["ink", "borders"]


def test_a_late_setting_recomputes_only_what_follows(card):
    lineart = Lineart(card)
    o = LineartOptions()
    first = lineart.run(o)
    assert "art" in lineart.computed and "flat" in lineart.computed
    again = lineart.run(o)
    assert lineart.computed == [] and np.array_equal(first.image, again.image)
    lineart.run(replace(o, width=200))
    assert lineart.computed == ["image"]
    lineart.run(replace(o, detail_subject=80))
    assert not {"art", "ink", "flat"} & set(lineart.computed)
    changed = lineart.run(replace(o, colors=5))
    assert "flat" in lineart.computed and "ink" not in lineart.computed
    assert np.array_equal(changed.image, Lineart(card).run(replace(o, colors=5)).image)


def test_flat_areas_cover_the_picture_and_are_connected(card):
    areas, flat = flatten(card, 8, 2, 400, 50)
    assert flat.shape == card.shape
    assert np.array_equal(np.unique(areas), np.arange(areas.max() + 1))
    for i in range(areas.max() + 1):
        n = cv2.connectedComponents((areas == i).astype(np.uint8), connectivity=4)[0] - 1
        assert n == 1


def test_small_details_that_stand_out_stay(card):
    """The eyes have about 250 px each, the smallest area is 1000 px."""
    def eye(details: float) -> int:
        return int(flatten(card, 8, 2, 1000, details)[1][360, 250].max())
    assert eye(0) > 150  # gone: the colour of the head
    assert eye(50) < 80  # still dark


def test_detail_setting_draws_more(card):
    noisy = np.clip(card + np.random.default_rng(1).normal(0, 1, (88, 63, 3)).repeat(10, 0).repeat(10, 1) * 14, 0, 255).astype(np.uint8)
    counts = [int(Lineart(noisy).run(LineartOptions(detail_subject=d)).lines.sum()) for d in (0, 50, 100)]
    assert counts[0] < counts[1] < counts[2]


def test_letters_are_filled_and_the_rest_stays():
    img = np.full((880, 630, 3), (200, 120, 40), np.uint8)
    cv2.circle(img, (120, 300), 30, (60, 60, 200), -1)
    clean = img.copy()
    cv2.putText(img, "Some card text", (150, 610), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 3, cv2.LINE_AA)
    box = TextBox(150 / 630, 580 / 880, 320 / 630, 32 / 880)
    hole = letters(img, [box], WHOLE, 7)
    assert hole[300, 120] == 0 and hole.any()
    assert np.abs(fill(img, hole).astype(int) - clean).max() <= 6


def test_text_is_filled_before_the_lines_are_computed(card, monkeypatch):
    img = card.copy()
    cv2.putText(img, "Some card text", (150, 710), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (255, 255, 255), 3, cv2.LINE_AA)
    box = TextBox(150 / 630, 680 / 880, 320 / 630, 32 / 880)
    monkeypatch.setattr(layout, "available", lambda: True)
    monkeypatch.setattr(layout, "detect_text", lambda bgr: ([box], 0.1))
    band = slice(round(660 / 880 * 1024), round(730 / 880 * 1024))
    drawn = {t: int(Lineart(img).run(LineartOptions(window=WHOLE, text_fill=t, borders=100)).lines[band].sum()) for t in (0, 100)}
    assert drawn[0] > 200 and drawn[100] == 0


def framed_card(k: int) -> np.ndarray:
    """A grey card with the frame edges of layout `k`, drawn from its template."""
    with np.load(art.DATA) as d:
        w, h = art.SIZE
        x, y = d["edges"][k].reshape(2, h, w).astype(np.float32)
    img = np.full((336, 244), 0, np.float32)
    for part in (x, y):
        img = np.maximum(img, cv2.resize(part, (244, 336)))
    strong = (img > np.percentile(img, 82)).astype(np.uint8) * 200
    return cv2.cvtColor(strong, cv2.COLOR_GRAY2BGR)


def test_the_art_window_comes_from_the_layout():
    """Layout 0: the modern Pokémon card with a window."""
    found = art.recognise(framed_card(0))
    assert found is not None and found.window is not None
    x0, y0, x1, y1 = found.window
    assert x0 < 0.12 and 0.08 < y0 < 0.15 and x1 > 0.88 and 0.42 < y1 < 0.52
    r = Lineart(framed_card(0)).run(LineartOptions(window="art"))
    assert r.window == found.window and r.to_json()["layout"] == "art window"
    assert Lineart(framed_card(0)).run(LineartOptions()).window == WHOLE  # the default is the full card


def test_on_the_full_card_the_art_says_what_the_subject_is(monkeypatch):
    use_models(monkeypatch, "subject")
    seen = []

    def run(name, index, x):
        seen.append(x)
        m = np.zeros((320, 320), np.float32)
        m[100:220, 100:220] = 1
        return m[None, None]
    monkeypatch.setattr(models, "run", run)
    img = framed_card(0)
    x0, y0, x1, y1 = art.recognise(img).window
    mask = Lineart(img).run(LineartOptions()).subject
    ys, xs = np.nonzero(mask)
    h, w = mask.shape
    assert x0 * w < xs.min() < xs.max() < x1 * w and y0 * h < ys.min()
    inner = np.zeros_like(mask)
    inner[round(y0 * h):round(y1 * h), round(x0 * w):round(x1 * w)] = 1
    assert (mask & inner).sum() > 0.9 * mask.sum()


def test_the_window_moves_to_the_frame_of_this_card():
    """The template is an average; the drawn frame lies up to 1.5 % beside it."""
    img = np.full((880, 630, 3), (60, 160, 160), np.uint8)
    img[95:418, 60:577] = (150, 60, 40)  # the art
    x0, y0, x1, y1 = art.refine(img, (0.09, 0.12, 0.905, 0.468))
    assert np.allclose((x0 * 630, y0 * 880, x1 * 630, y1 * 880), (60, 95, 577, 418), atol=1.3)


def test_a_side_without_a_line_stays():
    img = np.full((880, 630, 3), 128, np.uint8)
    window = (0.1, 0.1, 0.9, 0.5)
    assert np.allclose(art.refine(img, window), window, atol=0.002)


def test_a_reprint_in_a_new_border_keeps_its_old_layout():
    old = framed_card(0)
    d = 5  # 2 % of the width
    small = cv2.resize(old, (244 - 2 * d, 336 - 2 * d), interpolation=cv2.INTER_AREA)
    new = cv2.copyMakeBorder(small, d, d, d, d, cv2.BORDER_CONSTANT, value=(40, 170, 210))
    plain, found = art.recognise(old), art.recognise(new)
    assert plain and found and plain.inset == 0 and found.inset == pytest.approx(0.02, abs=0.005)
    assert np.allclose(found.window, plain.window, atol=0.02)


def test_an_unknown_layout_is_drawn_without_its_border(card):
    r = Lineart(card).run(LineartOptions(window="art"))
    assert r.layout is None and r.window == (0.035, 0.03, 0.965, 0.97)


def test_lettering_in_the_artwork_is_not_printed_text():
    text = np.zeros((30, 21), np.float32)
    text[18:27] = 0.8  # the attacks
    known = art.CardLayout(None, text, 0.7)
    assert known.prints(TextBox(0.1, 0.65, 0.7, 0.03))
    assert not known.prints(TextBox(0.1, 0.30, 0.7, 0.03))  # in the art
    assert not known.prints(TextBox(0.1, 0.65, 0.7, 0.12))  # too large
    row = CardLayout(None, np.eye(30, dtype=np.float32)[20][:, None].repeat(21, 1), 1.0)
    assert row.prints(TextBox(0.1, 0.64, 0.5, 0.02))  # small text just above the zone
    assert not row.prints(TextBox(0.1, 0.62, 0.5, 0.04))


def test_a_failing_model_falls_back_to_the_classic_sources(card, monkeypatch):
    def fails(img):
        raise models.ModelFailed("no")
    monkeypatch.setattr(models, "available", lambda name: name == "edges")
    monkeypatch.setattr(edge_model, "edge_probability", fails)
    assert Lineart(card).run(LineartOptions()).sources == ["ink", "borders"]


def test_learned_edges_replace_the_classic_sources(card, monkeypatch):
    monkeypatch.setattr(models, "available", lambda name: name == "edges")
    monkeypatch.setattr(edge_model, "edge_probability", lambda img: np.where(cv2.Canny(img, 50, 150) > 0, 1, 0.44).astype(np.float32))
    assert Lineart(card).run(LineartOptions()).sources == ["edges"]
    assert Lineart(card).run(LineartOptions(ink=100)).sources == ["edges", "ink"]


def test_everything_switched_off_gives_a_white_page(card):
    r = Lineart(card).run(LineartOptions(edges=0, ink=0, borders=0))
    assert r.sources == [] and r.image.min() == 255


def test_thin_keeps_the_pieces():
    m = np.zeros((60, 60), np.uint8)
    cv2.line(m, (5, 5), (50, 5), 1, 5)
    cv2.circle(m, (30, 35), 15, 1, 4)
    t = ln.thin(m)
    assert pieces(t) == 2 and t.sum() < m.sum() / 2


def test_close_gaps_joins_near_ends_only():
    m = np.zeros((40, 100), np.uint8)
    m[20, 5:40] = m[20, 45:70] = m[20, 90:98] = 1
    assert pieces(ln.close_gaps(m, 6)) == 2
    assert np.array_equal(ln.close_gaps(m, 0), m)


def test_presets_and_bad_settings():
    assert preset("balanced") == LineartOptions()
    for name in PRESETS:
        assert preset(name, width=150, ink=None).width == 150
    for bad in ({"size": 10}, {"window": "x"}, {"text_fill": 101}, {"window": (0.5, 0, 0.5, 1)}, {"no_such": 1}):
        with pytest.raises(ValueError):
            preset("simple", **bad)


def test_command_writes_the_files(card, tmp_path, monkeypatch, capsys):
    from card_straightener.cli import lineart as cli

    cv2.imwrite(str(tmp_path / "card.png"), card)
    (tmp_path / "broken.png").write_bytes(b"no picture")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["lineart", str(tmp_path / "card.png"), str(tmp_path / "broken.png"), "-o", str(out),
                                      "--size", "400", "--colors-image", "--grid", "--debug"])
    assert cli.main() == 1  # the broken file is reported, the other one still written
    assert {f.name for f in out.iterdir()} == {"card.png", "card.colors.png", "card.steps.jpg", "grid.jpg"}
    assert max(cv2.imread(str(out / "card.png")).shape) == 800
    monkeypatch.setattr(sys, "argv", ["lineart", str(tmp_path / "card.png"), "--size", "5"])
    assert cli.main() == 2 and "size" in capsys.readouterr().err


def test_art_command_cuts_the_window(tmp_path, monkeypatch, capsys):
    from card_straightener.cli import art as cli

    img = framed_card(0)
    cv2.imwrite(str(tmp_path / "card.png"), img)
    monkeypatch.setattr(sys, "argv", ["art", str(tmp_path / "card.png"), "-o", str(tmp_path / "out"), "--json"])
    assert cli.main() == 0
    record = json.loads(capsys.readouterr().out)
    x0, y0, x1, y1 = record["window"]
    h, w = cv2.imread(record["output"]).shape[:2]
    assert record["layout"] == "art window" and record["window"] == [round(v, 4) for v in art.art_window(img)]
    assert abs(w - (x1 - x0) * 244) <= 1 and abs(h - (y1 - y0) * 336) <= 1


# ---------------------------------------------------------------------------- subject and marks


def use_models(monkeypatch, *names):
    monkeypatch.setattr(models, "available", lambda name: name in names)


def test_the_background_has_its_own_detail_and_width(card, monkeypatch):
    use_models(monkeypatch, "subject")
    mask = np.zeros((320, 320), np.float32)
    mask[80:240, 80:240] = 1
    monkeypatch.setattr(models, "run", lambda name, index, x: mask[None, None])
    art_ = Lineart(card)
    r = art_.run(LineartOptions())
    assert r.subject is not None and 0.2 < r.subject.mean() < 0.3
    alone = art_.run(LineartOptions(subject_only=True))
    assert "subject" not in art_.computed  # the mask does not depend on what is drawn
    far = cv2.dilate(r.subject, ln.ellipse(41)) == 0
    assert not alone.lines[far].any()
    assert Lineart(card).run(LineartOptions(find_subject=False)).subject is None


def test_only_lines_along_the_border_are_the_outline():
    subject, lines = np.zeros((200, 200), np.uint8), np.zeros((200, 200), np.uint8)
    subject[:, 100:] = 1
    lines[:, 101] = 1
    lines[60, 110:180] = 1  # ends in the band, but across the border
    outline, inner, _ = roles(lines, subject)
    assert outline[100:180, 101].all()
    assert not outline[60, 118:].any() and inner[60, 118:180].all()


def test_an_unclear_subject_is_none():
    assert subject_mask.clean(np.ones((50, 50), np.uint8)) is None
    assert subject_mask.clean(np.zeros((50, 50), np.uint8)) is None


def test_marks_change_the_subject_and_the_picture(card, monkeypatch):
    use_models(monkeypatch, "click")
    monkeypatch.setattr(click, "embed", lambda img: [])

    def square(embedding, shape, x, y, size):
        m = np.zeros(shape, np.uint8)
        h, w = shape
        m[int(y * h) - 60:int(y * h) + 60, int(x * w) - 60:int(x * w) + 60] = 1
        return m
    monkeypatch.setattr(click, "object_at", square)
    art_ = Lineart(card)
    plain = art_.run(LineartOptions())
    cameo = art_.run(LineartOptions(marks=(Mark("subject", 0.5, 0.5),)))
    assert plain.subject is None and cameo.subject.sum() == 120 * 120
    both = art_.run(LineartOptions(marks=(Mark("subject", 0.5, 0.5), Mark("background", 0.5, 0.5))))
    assert not both.subject.any()
    gone = art_.run(LineartOptions(marks=(Mark("remove", 0.5, 0.5),)))
    assert np.array_equal(cameo.art, plain.art) and not np.array_equal(gone.art, plain.art)
    outside = art_.run(LineartOptions(window=(0, 0, 0.4, 0.4), marks=(Mark("subject", 0.9, 0.9),)))
    assert outside.subject is None


def test_a_click_takes_the_piece_at_the_point(monkeypatch):
    found = np.full((3, 256, 256), -1.0, np.float32)
    for i, half in enumerate((60, 10, 30)):  # not ordered by size
        found[i, 128 - half:128 + half, 128 - half:128 + half] = 1
    found[1, 240:250, 240:250] = 1  # a speck elsewhere
    monkeypatch.setattr(models, "run_named", lambda *a: [np.array([[[0.5, 0.9, 0.6]]]), found[None, None]])
    area = {s: click.object_at([None, None], (512, 512), 0.5, 0.5, s).mean() for s in ("auto", "small", "medium", "large")}
    assert area["auto"] == area["small"] < area["medium"] < area["large"]
    assert click.object_at([None, None], (512, 512), 0.5, 0.5)[485, 485] == 0


def test_bad_marks():
    for bad in (("stamp", 0.5, 0.5), ("remove", 1.5, 0.5), ("remove", 0.5, 0.5, "huge")):
        with pytest.raises(ValueError):
            Mark(*bad)


# ---------------------------------------------------------------------------- stamps


def test_known_stamps_are_complete():
    names = {n for n, _, _ in stamps.known()}
    assert len(names) == 35 and {"Pikachu", "Pokémon League", "Play! Pokémon", "Winner", "Battle Road", "Prerelease", "Pokémon Center", "EB Games"} <= names
    assert set(stamps.limits()) == names and all(0.3 < v <= stamps.SURE for v in stamps.limits().values())
    for _, edges, mask in stamps.known():
        assert set(np.unique(mask)) == {0, 1}
        assert mask.shape[0] == pytest.approx(3 * edges.shape[0], abs=1) and mask.shape[1] == pytest.approx(3 * edges.shape[1], abs=1)


@pytest.mark.parametrize("name", ["Lost Origin", "Pokémon League", "World Championships", "Snowflake", "Prerelease"])
def test_agreement_is_best_at_the_stamp(name):
    edges = next(e for n, e, _ in stamps.known() if n == name)
    noise = np.random.default_rng(1).uniform(0, 30, (337, 245)).astype(np.float32)
    h, w = edges.shape
    noise[140:140 + h, 150:150 + w][edges > 0] = 0.8 * edges[edges > 0] + 5
    r = stamps.agreement(noise, edges)
    assert np.unravel_index(r.argmax(), r.shape) == (140, 150) and r.max() > 0.95


def test_a_stamp_close_to_its_limit_is_also_compared_at_the_other_height():
    edges = next(e for n, e, _ in stamps.known() if n == "GameStop")
    seen = [np.zeros((342, 245), np.float32), np.zeros((337, 245), np.float32)]
    h, w = edges.shape
    seen[1][150:150 + h, 60:60 + w] = edges
    assert stamps.best(seen, edges, 0.1)[0] > 0.95  # an empty card agrees 0
    assert stamps.best(seen, edges, 0.7)[0] == 0


def test_plain_cards_have_no_stamp(card):
    assert stamps.find(card) == []
    assert stamps.find(np.full((674, 490, 3), 200, np.uint8)) == []


def test_stamps_are_removed_only_on_request(card, monkeypatch):
    mask = np.ones((30, 30), np.uint8)
    monkeypatch.setattr(stamps, "find", lambda bgr: [stamps.Stamp("Test", 0.4, 0.4, 0.2, 0.2, mask, 1.0)])
    art_ = Lineart(card)
    plain, gone = art_.run(LineartOptions()), art_.run(LineartOptions(remove_stamps=True))
    assert plain.stamps == [] and gone.stamps == ["Test"]
    assert not np.array_equal(plain.art, gone.art)
    outside = stamps.draw(stamps.find(card), (100, 100), (0.7, 0.7, 1, 1))
    assert not outside.any()


def test_icons_are_removed_only_on_request(card, monkeypatch):
    known = CardInfo(None, None, {"type": Icon("Fire", 0.4, 0.4, 0.2, 0.1, 1.0)}, [], fields={"set": Field("set", 0.1, 0.8, 0.1, 0.05), "name": Field("name", 0.1, 0.1, 0.5, 0.05)})
    monkeypatch.setattr(steps, "inspect", lambda bgr: known)
    art_ = Lineart(card)
    plain, gone = art_.run(LineartOptions()), art_.run(LineartOptions(remove_icons=True))
    assert plain.icons == [] and gone.icons == gone.to_json()["icons"] == ["Fire", "set"]
    assert not np.array_equal(plain.art, gone.art)
    filled = icons.mask(card, known, (200, 100), (0, 0, 1, 1))
    assert filled[90, 50] and filled[165, 15] and not filled[25, 30]  # not the name, which is text
    assert not icons.mask(card, known, (100, 100), (0.7, 0, 1, 0.3)).any()  # outside of the picture


def test_costs_are_the_discs_beside_the_attacks():
    card_ = np.full((825, 600, 3), 150, np.uint8)
    known = CardInfo(None, None, {}, [], fields={"attacks": Field("attacks", 0.06, 0.5, 0.88, 0.3)})
    assert icons.costs(card_, known) == []
    for x, y in ((55, 470), (89, 470), (55, 600), (400, 470)):  # the last one is no cost
        cv2.circle(card_, (x, y), 15, (40, 40, 220), -1, cv2.LINE_AA)
    found = sorted((round(y * 838 / 100), round(x * 600)) for x, y, _ in icons.costs(card_, known))
    assert len(found) == 3 and max(x for _, x in found) < 95
    assert icons.costs(card_, CardInfo(None, None, {}, [])) == []


# ---------------------------------------------------------------------------- upscaler, drawing, overflow


def test_upscaling_joins_its_tiles(monkeypatch):
    def nearest(name, index, x):
        assert x.shape == (1, 3, 256, 256)
        return x.repeat(4, axis=2).repeat(4, axis=3)
    monkeypatch.setattr(models, "run", nearest)
    img = np.random.default_rng(1).integers(0, 256, (300, 250, 3), np.uint8)
    assert np.array_equal(upscale.upscale(img), img.repeat(4, axis=0).repeat(4, axis=1))


def test_only_small_scans_are_upscaled_by_default(card, monkeypatch):
    use_models(monkeypatch, "upscale")
    used = []
    monkeypatch.setattr(upscale, "upscale", lambda img: used.append(1) or cv2.resize(img, None, fx=4, fy=4))
    Lineart(card).art(LineartOptions(upscale=False))
    assert not used
    Lineart(card).art(LineartOptions(upscale=True))
    assert len(used) == 1
    large = cv2.resize(card, None, fx=4, fy=4)
    Lineart(large).art(LineartOptions())
    assert len(used) == 1
    Lineart(cv2.resize(card, (150, 200))).art(LineartOptions())
    assert len(used) == 2


def test_the_drawing_model_is_a_source_of_its_own(card, monkeypatch):
    use_models(monkeypatch, "drawing")
    monkeypatch.setattr(models, "run", lambda name, index, x: np.ones((1, 1, *x.shape[2:]), np.float32))
    assert "drawing" not in Lineart(card).run(LineartOptions()).sources
    r = Lineart(card).run(LineartOptions(drawing=100))
    assert r.sources == ["drawing"] and not r.lines.any()  # the model's white page


def test_one_model_that_marks_everything_does_not_spoil_the_other(monkeypatch):
    square = np.zeros((90, 90), np.float32)
    square[30:60, 30:60] = 1
    monkeypatch.setattr(subject_mask, "_compact", lambda img: square)
    monkeypatch.setattr(subject_mask, "_figure", lambda img: np.ones((90, 90), np.float32))
    found = subject_mask.find(np.zeros((90, 90, 3), np.uint8), ("subject", "figure"))
    assert found is not None and found.sum() == 900


def test_overflow_draws_the_subject_outside_the_window(card, monkeypatch):
    use_models(monkeypatch, "subject")

    def masks(view_mask):
        def find(img, names):
            m = np.zeros(img.shape[:2], np.uint8)
            h, w = m.shape
            if h == w == 1024:  # the larger view
                return view_mask(m, h, w)
            m[h // 4:, w // 4:w // 2] = 1  # the window alone: the subject goes down to its edge
            return m
        return find

    def column(m, h, w):  # goes on below the window
        m[h // 3:h - 20, w // 3:w // 2] = 1
        return m

    def frame(m, h, w):
        m[:] = 1
        return m
    square = cv2.resize(card, (400, 400))
    o = LineartOptions(window=(0.2, 0.2, 0.8, 0.8), overflow=True)
    below = slice(round(1024 * (0.62 / 0.84 + 0.13)), None)
    monkeypatch.setattr(subject_mask, "find", masks(column))
    assert Lineart(square).run(o).subject[below].any()
    monkeypatch.setattr(subject_mask, "find", masks(frame))
    r = Lineart(square).run(o, colors=True)
    assert not r.subject[below].any()
    assert (r.flat[:20] == 255).all()  # nothing outside of the window


# ---------------------------------------------------------------------------- SVG, colour by numbers


def drawn_paths(paths: list[vector.Path], shape: tuple[int, int]) -> np.ndarray:
    out = np.zeros(shape, np.uint8)
    for p in paths:
        cv2.polylines(out, [np.rint(p.points - (0 if p.pair != (-1, -1) else 0.5)).astype(np.int32)], p.closed, 1, 1)
    return out


def test_traced_lines_follow_the_drawing(card):
    lines = Lineart(card).run(LineartOptions()).lines
    paths = vector.trace_lines(lines)
    drawn = drawn_paths(paths, lines.shape)
    near = cv2.dilate(lines, ln.ellipse(5))
    assert drawn[near == 0].sum() == 0  # nothing where no line is
    assert (cv2.dilate(drawn, ln.ellipse(7))[lines > 0]).mean() > 0.99  # and no line is missing


def test_a_ring_is_one_closed_path_and_a_cross_four_open_ones():
    ring = np.zeros((80, 80), np.uint8)
    cv2.circle(ring, (40, 40), 25, 1, 1)
    paths = vector.trace_lines(ln.thin(ring))
    assert [p.closed for p in paths] == [True]
    assert np.abs(np.hypot(*(paths[0].points - 40.5).T) - 25).max() < 1.5
    cross = np.zeros((80, 80), np.uint8)
    cross[40, 10:70] = cross[10:70, 40] = 1
    paths = vector.trace_lines(cross)
    assert len(paths) == 4 and not any(p.closed for p in paths)


def test_borders_are_traced_once_and_close_every_area(card):
    r = Lineart(card).run(LineartOptions(), colors=True)
    borders = vector.trace_borders(r.areas)
    assert {a for b in borders for a in b.pair} == set(range(-1, r.areas.max() + 1))
    shapes = vector.area_paths(borders)
    assert set(shapes) == set(range(r.areas.max() + 1))
    assert all(d.count("M") == d.count("Z") for d in shapes.values())


def test_borders_meet_exactly_where_three_areas_do():
    areas = np.zeros((60, 80), np.int32)
    areas[:, 40:] = 1
    areas[30:, 20:60] = 2
    ends: dict = {}
    for b in vector.trace_borders(areas):
        if not b.closed:
            for p in (b.points[0], b.points[-1]):
                ends[tuple(p)] = ends.get(tuple(p), 0) + 1
    assert ends and min(ends.values()) >= 3


def test_svg_has_the_size_of_the_png_and_its_groups(card):
    r = Lineart(card).run(LineartOptions(), colors=True)
    root = ElementTree.fromstring(r.svg(dpi=300, colors=True))
    assert float(root.get("width")[:-2]) == pytest.approx(r.image.shape[1] / 300 * 25.4, abs=0.02)
    ids = {e.get("id") for e in root.iter() if e.get("id")}
    assert ids == {"colours", "subject"}  # without a subject model all lines are the subject's
    assert "colours" not in r.svg()


def test_every_area_has_its_number(card):
    r = Lineart(card).run(LineartOptions(colors=8), colors=True)
    n = r.numbers()
    count = n.areas.max() + 1
    assert set(np.unique(n.areas)) == set(range(count)) and len(n.color) == count
    assert [a for a, *_ in sorted(n.places)] == list(range(count))
    beside = {a: (x, y) for a, _, _, x, y in n.leaders}
    for a, x, y, size in n.places:
        x, y = beside.get(a, (x, y))
        assert n.areas[int(y), int(x)] == a and size > 0
    # neighbours never have the same number
    for a, b in ((n.areas[1:], n.areas[:-1]), (n.areas[:, 1:], n.areas[:, :-1])):
        other = a != b
        assert (n.color[a[other]] != n.color[b[other]]).all()
    assert n.color.max() + 1 <= len(n.palette) <= 8
    assert Lineart(card).run(LineartOptions(colors=8), colors=True).numbers().places == n.places


@pytest.mark.parametrize("pens", [False, True])
def test_numbers_when_areas_lie_outside_of_the_window(monkeypatch, pens):
    use_models(monkeypatch, "subject")
    monkeypatch.setattr(subject_mask, "find", lambda img, names: np.zeros(img.shape[:2], np.uint8))
    img = np.full((400, 400, 3), (200, 120, 40), np.uint8)
    cv2.circle(img, (200, 200), 60, (90, 220, 250), -1)
    for x, color in ((20, (0, 0, 220)), (380, (0, 200, 0))):  # these vanish with what is outside
        cv2.circle(img, (x, 200), 15, color, -1)
    r = Lineart(img).run(LineartOptions(window=(0.2, 0.2, 0.8, 0.8), overflow=True, pens=PENS if pens else (), pens_only=pens), colors=True)
    assert set(np.unique(r.areas)) == set(range(r.areas.max() + 1))
    n = r.numbers()
    middle = tuple(v // 2 for v in n.areas.shape)
    if not pens:  # the areas have the colours that they show
        assert np.abs(n.palette[n.color[n.areas[middle]]].astype(int) - (90, 220, 250)).max() < 12
    assert "<svg" in r.svg(colors=True)


def test_numbers_as_svg_and_png(card):
    n = Lineart(card).run(LineartOptions(), colors=True).numbers()
    root = ElementTree.fromstring(numbers.svg(n))
    group = {e.get("id"): e for e in root.iter() if e.get("id")}
    assert len(group["numbers"]) == len(n.places)
    page = numbers.picture(n)
    assert page.shape[1] == 2 * n.areas.shape[1] and page.shape[0] > 2 * n.areas.shape[0]


def test_names_in_the_legend(card):
    r = Lineart(card).run(LineartOptions(color_names=True), colors=True)
    n = r.numbers()
    used = {int(n.color[a]) for a, *_ in n.places}
    group = {e.get("id"): e for e in ElementTree.fromstring(numbers.svg(n, legend=r.legend())).iter() if e.get("id")}
    texts = [e.text for e in group["legend"] if e.tag.endswith("text")]
    assert len(texts) == 2 * len(used) and texts[::2] == [str(k + 1) for k in sorted(used)] and set(texts[1::2]) <= set(color_names.NAMES)
    assert numbers.picture(n, legend=r.legend()).shape[1] == numbers.picture(n).shape[1]


def test_colour_names():
    primary = np.array([[36, 28, 208], [255, 255, 255], [20, 20, 20], [200, 104, 36]], np.uint8)
    assert color_names.names(primary) == ["red", "white", "black", "blue"]
    shades = color_names.names(np.array([[36, 28, 208], [40, 36, 200], [72, 56, 214]], np.uint8))
    assert shades[0] == "red" and "light red" in shades
    assert max(map(len, color_names.NAMES)) <= 16  # room in the legend


def test_a_small_striking_colour_keeps_its_number():
    """Red eyes in a picture of many greys and browns, with few colours."""
    flat = np.zeros((400, 400, 3), np.uint8)
    for i in range(10):
        flat[:, 40 * i:40 * i + 40] = (25 * i, 22 * i + 12, 20 * i + 30)
    flat[100:140, 100:140] = (40, 50, 215)  # 1 %
    areas = np.arange(10)[None].repeat(400, 0).repeat(40, 1)
    areas[100:140, 100:140] = 10
    n = numbers.make(areas.astype(np.int32), flat, 6)
    assert len(n.palette) <= 6
    assert np.abs(n.palette[n.color[n.areas[120, 120]]].astype(int) - (40, 50, 215)).max() <= 6


def test_a_small_area_has_its_number_beside_it():
    """Nothing is filled in: a pupil keeps its outline, its number stands in the eye with a line to it."""
    flat = np.full((300, 300, 3), (200, 220, 240), np.uint8)
    cv2.circle(flat, (150, 150), 60, (40, 40, 220), -1)
    cv2.circle(flat, (150, 150), 4, (20, 20, 20), -1)
    cv2.rectangle(flat, (20, 20), (60, 22), (20, 20, 20), -1)  # too narrow for a pen
    areas = np.unique(flat.reshape(-1, 3), axis=0, return_inverse=True)[1].reshape(300, 300)
    areas = numbers._connected(areas)[0]
    n = numbers.make(areas, flat, 6)
    assert len(n.places) == 3 and len(n.leaders) == 1
    a, x0, y0, x1, y1 = n.leaders[0]
    assert abs(x1 - 150) < 2 and abs(y1 - 150) < 2
    u, v = next((x, y) for b, x, y, _ in n.places if b == a)
    assert 6 < np.hypot(u - 150, v - 150) < 50  # in the eye
    page = numbers.picture(n)[:600]
    assert np.ptp(page.astype(int), axis=2).max() == 0  # no colour on the page
    ids = [e.get("id") for e in ElementTree.fromstring(numbers.svg(n)).iter()]
    assert "leaders" in ids and "printed" not in ids


def test_numbers_need_the_flat_colours(card):
    r = Lineart(card).run(LineartOptions(edges=100, ink=100, borders=0))
    with pytest.raises(ValueError):
        r.numbers()


# ---- pens (plan 31) ----

PENS = pens.pens_from_json([  # invented
    {"code": "B1", "hex": "2878c8", "name": "blue & sea"}, {"code": "B2", "hex": "3080d0"}, {"code": "Y1", "hex": "#FADC5A"},
    {"code": "G9", "hex": "808080"}, {"code": "R5", "hex": "c01818"}])


def test_colour_difference_against_the_published_pairs():
    """From the supplement of Sharma, Wu, Dalal 2005: greys, blues, hues around 0 and 180 degrees."""
    pairs = np.array([
        [50, 2.6772, -79.7751, 50, 0, -82.7485, 2.0425], [50, -1.3802, -84.2814, 50, 0, -82.7485, 1.0], [50, 0, 0, 50, -1, 2, 2.3669],
        [50, 2.49, -0.001, 50, -2.49, 0.0009, 7.1792], [50, 2.49, -0.001, 50, -2.49, 0.0011, 7.2195], [50, -0.001, 2.49, 50, 0.0009, -2.49, 4.8045],
        [50, 2.5, 0, 50, 0, -2.5, 4.3065], [50, 2.5, 0, 73, 25, -18, 27.1492], [50, 2.5, 0, 56, -27, -3, 31.9030],
        [60.2574, -34.0099, 36.2677, 60.4626, -34.1751, 39.4387, 1.2644], [63.0109, -31.0961, -5.8663, 62.8187, -29.7946, -4.0864, 1.2630],
        [22.7233, 20.0904, -46.694, 23.0331, 14.973, -42.5619, 2.0373], [90.8027, -2.0831, 1.441, 91.1528, -1.6435, 0.0447, 1.4441], [2.0776, 0.0795, -1.135, 0.9033, -0.0636, -0.5514, 0.9082]])
    assert np.allclose(pens.difference(pairs[:, :3], pairs[:, 3:6]), pairs[:, 6], atol=1e-4)
    assert np.allclose(pens.difference(pairs[:, 3:6], pairs[:, :3]), pairs[:, 6], atol=1e-4)


def test_naming_the_pens_keeps_the_drawing(card):
    plain, r = (Lineart(card).run(LineartOptions(pens=p, poor_match=8), colors=True) for p in ((), PENS))
    assert np.array_equal(plain.numbers().areas, r.numbers().areas) and np.array_equal(plain.numbers().palette, r.numbers().palette)
    assert plain.legend() is None and r.legend().boxes.shape == (len(r.legend().texts), 2, 3)
    assert np.array_equal(r.legend().boxes[:, 0], r.numbers().palette)  # the card beside the pen
    alone = Lineart(card).run(LineartOptions(pens=PENS, compare_pens=False), colors=True).legend()
    assert np.array_equal(alone.boxes[:, 0], r.legend().boxes[:, 1])
    rows = {c["pen"]: c for c in r.legend_json()["colors"]}
    assert not rows["B1"]["poor"] and not rows["Y1"]["poor"]
    dark = [c for c in rows.values() if c["poor"]]
    assert dark and all(int(c["color"][:2], 16) < 0x60 for c in dark)  # the black outline: no pen is dark
    assert "blue &amp; sea" in numbers.svg(r.numbers(), legend=r.legend())


def test_painting_with_the_pens_only(card):
    r = Lineart(card).run(LineartOptions(pens=PENS, pens_only=True, poor_match=8), colors=True)
    n = r.numbers()
    assert {tuple(c) for c in n.palette.tolist()} <= {tuple(c) for c in pens.colors(PENS).tolist()}
    assert [a for a, *_ in sorted(n.places)] == list(range(n.areas.max() + 1))
    for a, b in ((n.areas[1:], n.areas[:-1]), (n.areas[:, 1:], n.areas[:, :-1])):
        assert (n.color[a[a != b]] != n.color[b[a != b]]).all()
    assert np.array_equal(r.legend().boxes[:, 1], n.palette) and n.share.sum() == pytest.approx(1)


def test_joined_scraps_do_not_spoil_a_match():
    """A thin silver rim joins the black beside it; the black pen is still a good match."""
    flat = np.full((300, 300, 3), (90, 220, 250), np.uint8)
    flat[:, :60] = 20
    flat[:, :8] = 230
    areas = np.zeros((300, 300), np.int32)
    areas[:, :60], areas[:, :8] = 1, 2
    black = pens.Pen("K", "141414")
    n = numbers.make(areas, flat, 6, pens=(*PENS, black, pens.Pen("W", "e6e6e6")))
    assert len(n.color) == 2 and numbers.matches(n, ())[2].max() < 6


def test_poor_matches_are_marked_on_the_page(card):
    r = Lineart(card).run(LineartOptions(pens=PENS[2:3]), colors=True)  # only a yellow
    page, marks = pictures.picture(r, "numbers"), pictures.picture(r, "poor")
    assert page.shape == marks.shape and "poor" in pictures.names(r)
    h = 2 * r.numbers().areas.shape[0]
    assert not marks[h:].any() and marks[20, 20, 3] > 0  # the blue around it
    assert marks[h // 2 - 40, page.shape[1] // 2, 3] == 0  # the yellow head
    assert r.legend_json()["poor_share"] > 0.4 and any(t.endswith("?") for t in r.legend().texts)
    assert "poor" not in pictures.names(Lineart(card).run(LineartOptions(), colors=True))


@pytest.mark.parametrize("change", [{}, {"pens": PENS}, {"pens": PENS, "compare_pens": False}, {"pens": PENS, "pens_only": True}, {"color_names": True}])
def test_painted_areas_have_the_colour_of_the_legend(card, change):
    r = Lineart(card).run(LineartOptions(painted=True, numbered=False, **change), colors=True)
    n, page = r.numbers(), cv2.cvtColor(pictures.picture(r, "numbers"), cv2.COLOR_RGBA2BGR)
    paint = r.legend().boxes[:, -1] if "pens" in change else n.palette
    if "pens" in change:
        assert {tuple(c) for c in paint.tolist()} <= {tuple(c) for c in pens.colors(PENS).tolist()}
    leaders = {a: (x, y) for a, _, _, x, y in n.leaders}
    for a, x, y, _ in n.places:
        x, y = leaders.get(a, (x, y))
        assert np.array_equal(page[int(2 * y), int(2 * x)], paint[n.color[a]])
    # the borders are darker than what is on both sides, not grey
    row = page[2 * n.areas.shape[0] // 2]
    assert row.astype(int).sum(1).min() < paint.astype(int).sum(1).min() * 0.7 + 1


def test_the_numbers_can_be_left_out(card):
    r = Lineart(card).run(LineartOptions(numbered=False), colors=True)
    root = ElementTree.fromstring(pictures.svg(r, "numbers"))
    ids = {e.get("id") for e in root.iter()}
    assert "borders" in ids and not ids & {"numbers", "leaders"} and not [e for e in root.iter() if e.tag.endswith("text")]
    h = 2 * r.numbers().areas.shape[0]
    assert set(np.unique(numbers.picture(r.numbers(), numbered=False)[:h])) >= {150, 255}
    assert numbers.picture(r.numbers(), numbered=False)[:h].min() >= 149  # only borders


def test_without_numbers_a_pen_is_listed_once(card):
    few = PENS[2:4]  # two pens for more colours
    def texts(**change) -> list[str]:
        r = Lineart(card).run(LineartOptions(pens=few, poor_match=50, **change), colors=True)
        group = {e.get("id"): e for e in ElementTree.fromstring(pictures.svg(r, "numbers")).iter() if e.get("id")}
        return [e.text for e in group["legend"] if e.tag.endswith("text")]
    listed = texts(compare_pens=False)[1::2]
    assert len(listed) > len(set(listed)) == 2
    assert sorted(texts(compare_pens=False, numbered=False)) == sorted(set(listed))
    assert texts(numbered=False) == listed  # the card's colours beside them differ


def test_marks_fit_every_kind_of_page(card):
    art = Lineart(card)
    for painted in (False, True):
        for numbered in (False, True):
            r = art.run(LineartOptions(pens=PENS[2:3], painted=painted, numbered=numbered, compare_pens=False), colors=True)
            assert pictures.picture(r, "numbers").shape == pictures.picture(r, "poor").shape


def test_the_solution_in_the_svg_is_hidden_until_painted(card):
    for painted in (False, True):
        r = Lineart(card).run(LineartOptions(pens=PENS, painted=painted), colors=True)
        root = ElementTree.fromstring(pictures.svg(r, "numbers"))
        hidden = [g for e in root.iter() if e.get("display") == "none" for g in e.iter() if g.get("id") == "colours"]
        assert bool(hidden) is not painted
        fills = {e.get("fill") for g in root.iter() if g.get("id") == "colours" for e in g}
        assert fills <= {f"#{p.hex}" for p in PENS}


def test_numbers_can_be_read_on_every_colour():
    """The number of a dark pupil stands in the light eye around it; the end of its line in the pupil."""
    flat = np.full((300, 300, 3), (20, 20, 20), np.uint8)
    cv2.circle(flat, (150, 150), 60, (200, 230, 240), -1)
    cv2.circle(flat, (150, 150), 4, (20, 20, 160), -1)
    areas = numbers._connected(np.unique(flat.reshape(-1, 3), axis=0, return_inverse=True)[1].reshape(300, 300))[0]
    n = numbers.make(areas, flat, 6)
    ink, dot = numbers._inks(n, n.palette)
    pupil, eye, around = (int(n.areas[150, x]) for x in (150, 110, 10))
    assert (ink[pupil], ink[eye], ink[around], dot[pupil]) == (numbers.ON_LIGHT, numbers.ON_LIGHT, numbers.ON_DARK, numbers.ON_DARK)


def test_the_areas_are_computed_once_for_all_pictures(card):
    art = Lineart(card)
    first = art.run(LineartOptions(pens=PENS), colors=True).numbers()
    assert art.run(LineartOptions(pens=PENS[1:], poor_match=20), colors=True).numbers() is first
    assert art.run(LineartOptions(pens=PENS, painted=True, numbered=False), colors=True).numbers() is first
    assert art.run(LineartOptions(pens=PENS, pens_only=True), colors=True).numbers() is not first


def test_lines_enclose_planes_across_small_gaps():
    lines = np.zeros((200, 300), np.uint8)
    cv2.rectangle(lines, (50, 50), (150, 150), 1, 1)
    lines[95:105, 150] = 0  # a gap
    plane = planes.planes(lines, None)
    assert plane.max() == 1 and plane[100, 100] != plane[100, 250] and plane[100, 140] == plane[100, 60]
    lines[60:140, 150] = 0  # too wide: open
    assert planes.planes(lines, None).max() == 0
    subject = np.zeros_like(lines)
    subject[50:151, 50:151] = 1  # its edge closes it
    plane = planes.planes(lines, subject)
    assert plane.max() == 1 and plane[100, 100] != plane[100, 250]
    assert planes.planes(np.zeros_like(lines), None).max() == 0


def test_planes_end_at_the_lines():
    lines = np.zeros((300, 300), np.uint8)
    cv2.ellipse(lines, (150, 150), (100, 60), 30, 0, 360, 1, 1)
    inside = cv2.connectedComponents(1 - lines, connectivity=4)[1]
    inside = inside == inside[150, 150]
    lines[:, 20] = 1  # a narrow plane beside a wide one
    plane = planes.planes(lines, None)
    free = lines == 0
    assert plane.max() == 2
    assert np.array_equal((plane == plane[150, 150])[free], inside[free])
    assert len(np.unique(plane[:, :20])) == 1 and plane[0, 0] != plane[0, 25]


def test_colours_join_under_the_lines_too(card):
    card[700:, :300] = (212, 135, 58)  # shading that no line borders
    art = Lineart(card)
    plain, joined = (art.run(LineartOptions(borders=0, join_colors=v), colors=True) for v in (0, 60))
    assert plain.joined is None and np.array_equal(plain.image, joined.image) and np.array_equal(plain.flat, joined.flat)  # neither the lines nor step 4 change
    assert not np.array_equal(plain.colors, joined.colors)
    assert joined.svg(colors=True) != plain.svg(colors=True) and joined.svg() == plain.svg()
    assert np.array_equal(joined.planes(), plain.planes())


def test_shading_joins_within_a_plane_but_not_across_a_line():
    img = np.zeros((200, 300, 3), np.uint8)
    img[:] = (90, 90, 90)
    img[:, 100:] = (110, 110, 110)  # shading
    img[:, 200:] = (40, 40, 220)  # another colour
    areas = np.repeat(np.repeat([[0, 1, 2]], 200, 0), 100, 1).astype(np.int32)
    plane = np.zeros((200, 300), np.int32)
    plane[100:] = 1
    joined, flat = planes.follow(img, areas, img, plane, 50)
    assert joined[50, 50] == joined[50, 150] != joined[50, 250] and joined[50, 50] != joined[150, 50]
    assert {tuple(c) for c in flat.reshape(-1, 3).tolist()} <= {(90, 90, 90), (110, 110, 110), (40, 40, 220)}  # no mixed colours
    apart = planes.follow(img, areas, img, plane, 1)[0]
    assert apart.max() == 5
    # colour by numbers keeps the border between two planes of one colour, with the same number on both sides
    n = numbers.make(joined, flat, 6, plane=plane)
    above, below = n.areas[50, 50], n.areas[150, 50]
    assert above != below and n.color[above] == n.color[below] and len(n.palette) == 2
    assert numbers.make(joined, flat, 6).areas.max() == 1


@pytest.mark.parametrize("change", [{}, {"pens": PENS, "pens_only": True}, {"window": (0.1, 0.1, 0.9, 0.9), "overflow": True}, {"size": 512}])
def test_colour_by_numbers_can_follow_the_lines(card, change):
    art = Lineart(card)
    n = art.run(LineartOptions(join_colors=60, **change), colors=True).numbers()
    count = n.areas.max() + 1
    assert len(n.color) == count == len(n.places) and n.color.max() < len(n.palette) == len(n.card)
    assert np.isclose(n.share.sum(), 1)


def test_only_following_makes_the_numbers_depend_on_the_lines(card):
    art = Lineart(card)
    plain = art.run(LineartOptions(), colors=True).numbers()
    assert art.run(LineartOptions(shortest=300), colors=True).numbers() is plain
    followed = art.run(LineartOptions(join_colors=60), colors=True).numbers()
    assert followed is not plain
    assert art.run(LineartOptions(join_colors=60, width=200), colors=True).numbers() is followed
    assert art.run(LineartOptions(join_colors=60, shortest=300), colors=True).numbers() is not followed


@pytest.mark.parametrize("data", [
    [], {"name": "x"}, {"colors": [{"code": "a", "hex": "000000"}]}, {"name": "x", "colors": []}, {"name": "x", "colors": [{"code": "a", "hex": "12345"}]},
    {"name": "x", "colors": [{"code": "a", "hex": "000000"}, {"code": "a", "hex": "ffffff"}]}, {"name": "x", "colors": [{"code": 1, "hex": "000000"}]},
    {"name": "x", "colors": [{"code": "a" * 40, "hex": "000000"}]}])
def test_broken_palettes(data):
    with pytest.raises(ValueError):
        pens.palette_from_json(data, "x")


def test_palette_file(tmp_path):
    data = {"name": "Test", "brand": "None", "url": "https://example.org", "colors": [{"code": "A1", "hex": "#AABBCC", "name": "sky"}]}
    (tmp_path / "test.json").write_text(json.dumps(data), encoding="utf-8")
    p = pens.load(tmp_path / "test.json")
    assert p.to_json() == {**data, "id": "test", "colors": [{"code": "A1", "hex": "aabbcc", "name": "sky"}]}
    assert from_json({"pens": p.to_json()["colors"], "pens_only": True}).pens == p.pens
    with pytest.raises(ValueError):
        from_json({"pens": "red"})


# ---------------------------------------------------------------------------- shading


def test_tones_of_a_gradient():
    """As many greys as asked for, in the order of the picture, and no small areas."""
    ramp = np.tile(np.linspace(0, 255, 600).astype(np.uint8), (400, 1))
    noisy = np.clip(ramp + np.random.default_rng(1).normal(0, 6, ramp.shape), 0, 255).astype(np.uint8)
    light = shading.brightness(shading.calm(cv2.cvtColor(noisy, cv2.COLOR_GRAY2BGR)))
    for count in (2, 4, 8):
        areas, picture = shading.tones(light, count, 1600)
        greys = picture[..., 0]
        assert len(np.unique(greys)) == count and greys.min() == shading.DARKEST and greys.max() == shading.LIGHTEST
        assert (np.diff(greys[200].astype(int)) >= 0).all()
        assert np.bincount(areas.ravel()).min() >= 1600


def test_a_picture_with_fewer_tones_than_asked_for():
    plain = np.full((300, 300), 200, np.uint8)
    assert np.unique(shading.tones(plain, 4, 1600)[1]).tolist() == [200]  # a light card does not become dark
    plain[:, :150] = 20
    assert np.unique(shading.tones(plain, 4, 1600)[1]).tolist() == [shading.DARKEST, shading.LIGHTEST]


def test_light_and_shadow_on_a_ball():
    """A ball lit from the upper left on a plain ground: light there, shadow on the other side, nothing beside it."""
    ys, xs = np.mgrid[:500, :500]
    x, y = (xs - 250) / 180, (ys - 250) / 180
    ball = x * x + y * y < 1
    facing = np.where(ball, np.clip(0.85 - 0.3 * (x + y), 0.4, 1.2), 1)
    img = np.full((500, 500, 3), (200, 160, 120), np.uint8)
    img[ball] = np.clip(np.array([60, 90, 200]) * facing[ball][:, None], 0, 255).astype(np.uint8)
    outline = np.zeros((500, 500), np.uint8)
    cv2.circle(outline, (250, 250), 180, 1, 1)
    areas, _ = shading.base(img, *flatten(img, 14, 4, 800, 50), planes.planes(outline, None))
    assert len(np.unique(areas[ball])) <= 3
    light = shading.brightness(shading.calm(img))
    shade = shading.light_shadow(light, areas, 60)
    assert shade[160, 160] == 1 and shade[350, 350] == -1 and shade[250, 250] == 0
    assert not shade[~cv2.dilate(ball.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)].any()
    more, less = (np.count_nonzero(shading.light_shadow(light, areas, s)) for s in (90, 30))
    assert more > np.count_nonzero(shade) > less


@pytest.fixture
def shaded(card) -> np.ndarray:
    """The card with a shadow on the head and on the blue."""
    card[450:560, 230:400] = (65, 158, 180)
    card[700:, :300] = (144, 86, 29)
    return card


def test_shading_changes_nothing_unless_asked_for(shaded):
    art = Lineart(shaded)
    plain = art.run(LineartOptions(), colors=True)
    before = {n: pictures.picture(plain, n) for n in ("result", "colors", "numbers", "flat")}
    other = art.run(LineartOptions(tones=7, tone_area=100, tone_from="red", study_tones=0, light=90, light_base="colors", light_look="hints"), colors=True)
    assert all(np.array_equal(before[n], pictures.picture(other, n)) for n in before)
    assert plain.svg(colors=True) == other.svg(colors=True)
    assert {"calm", "tones", "light", "base colours", "planes"}.isdisjoint(art.computed)  # nothing for what nobody looks at


def test_tones_take_the_place_of_the_colours(shaded):
    art = Lineart(shaded)
    plain, r = (art.run(LineartOptions(tones=3, tones_as_colors=v), colors=True) for v in (False, True))
    assert np.array_equal(plain.image, r.image) and np.array_equal(plain.flat, r.flat)
    greys = {(v, v, v) for v in np.unique(r.tones()).tolist()}
    assert len(greys) <= 3 and {tuple(c) for c in r.filling()[1].reshape(-1, 3)[::97].tolist()} <= greys
    n = r.numbers()
    assert 2 <= len(n.palette) <= 3 and np.ptp(n.palette, axis=1).max() <= 1  # rounded in Lab
    assert "study_tones" not in art.computed
    smooth = art.run(LineartOptions(tones=0, tones_as_colors=True), colors=True)  # continuous: each flat colour as grey
    assert np.array_equal(smooth.filling()[0], plain.areas) and np.ptp(smooth.filling()[1], axis=2).max() == 0
    assert len(np.unique(smooth.tones())) > 3


def test_light_and_shadow_on_the_later_pictures(shaded):
    art, look = Lineart(shaded), lambda **more: LineartOptions(borders=0, light_on_colors=True, **more)
    plain = art.run(LineartOptions(borders=0), colors=True)
    areas, hinted = art.run(look(), colors=True), art.run(look(light_look="hints"), colors=True)
    assert plain.colors is not None and areas.colors is not None and hinted.colors is not None
    assert not np.array_equal(plain.colors, areas.colors) and not np.array_equal(areas.colors, hinted.colors)
    assert areas.light()[2].min() == -1
    drawn = art.run(look(light_base="colors"), colors=True)
    assert np.array_equal(drawn.painting(False)[1], plain.flat)
    for r, hatched in ((areas, False), (hinted, True)):
        text = r.svg(colors=True)
        assert ElementTree.fromstring(text) is not None and ('id="hatching"' in text) == hatched

    page, with_hints = (art.run(LineartOptions(borders=0, light_on_numbers=v), colors=True) for v in (False, True))
    a, b = pictures.picture(page, "numbers"), pictures.picture(with_hints, "numbers")
    assert a.shape == b.shape and not np.array_equal(a, b) and page.numbers() is with_hints.numbers()  # the page is not worked out again
    assert 'id="hatching"' in pictures.svg(with_hints, "numbers") and 'id="hatching"' not in pictures.svg(page, "numbers")


def test_shading_ends_at_the_window(shaded, monkeypatch):
    r = Lineart(shaded).run(LineartOptions(window=(0.2, 0.2, 0.8, 0.8), overflow=True, tones_as_colors=True), colors=True)
    assert r.drawn is not None and (r.drawn == 0).any()
    outside = r.drawn == 0
    assert (r.tones()[outside] == 255).all() and (r.filling()[1][outside] == 255).all() and not r.light()[2][outside].any()


def test_hints_scale_with_the_picture():
    small = np.zeros((200, 200), np.int8)
    small[20:90, 20:180], small[110:180, 20:180] = 1, -1
    large = cv2.resize(small, (400, 400), interpolation=cv2.INTER_NEAREST)
    share = [(shading.hints(s, px)[..., 3] > 0).mean() for s, px in ((small, 1), (large, 2))]
    assert share[0] == pytest.approx(share[1], rel=0.15)


def test_ways_to_turn_colours_into_greys():
    red, blue, yellow, grey = patches = [(40, 40, 220), (220, 60, 40), (60, 220, 240), (120, 120, 120)]
    img = np.array([patches], np.uint8)
    of = {way: dict(zip(patches, shading.brightness(img, way)[0].tolist())) for way in GREYS}
    assert of["lightness"][yellow] > of["lightness"][grey] and of["lightness"][yellow] > of["lightness"][red] > of["lightness"][blue]
    assert of["strong"][red] > of["lightness"][red] + 15 and abs(of["strong"][grey] - of["lightness"][grey]) <= 1  # only colours gain
    assert of["red"][red] == 220 and of["red"][blue] == 40 and of["blue"][blue] == 220 and of["green"][yellow] == 220
    for way in GREYS:  # a grey stays what it is, whichever way
        assert abs(int(shading.grey(img, way)[0, 3, 0]) - 120) <= 1


def test_the_greys_can_come_from_a_filter(shaded):
    """The blue around the yellow head: dark through a red filter, light through a blue one. Light and shadow do not depend on it."""
    art = Lineart(shaded)
    runs = {way: art.run(LineartOptions(tones=2, tones_as_colors=True, tone_from=way), colors=True) for way in ("red", "blue")}
    around, head = (30, 500), (400, 366)
    assert runs["red"].tones()[around][0] < runs["red"].tones()[head][0] and runs["blue"].tones()[around][0] > runs["blue"].tones()[head][0]
    assert not np.array_equal(runs["red"].colors, runs["blue"].colors) and np.array_equal(runs["red"].light()[2], runs["blue"].light()[2])
    assert np.array_equal(runs["red"].tones(study=True), runs["blue"].tones(study=True))  # Analysis has its own
