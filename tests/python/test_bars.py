"""The bar at the top of Trainer and Energy cards: the known drawings compared with themselves, and pictures without a bar."""

import cv2
import numpy as np
import pytest

from card_straightener import bars
from card_straightener.bundle import package_zip
from card_straightener.icons import SIZE, Icon


def with_bar(monkeypatch, name, i, dx=0, dy=0):
    """An empty card whose edge map is the i-th drawing of a design at its place, moved by dx, dy."""
    edges = np.zeros(SIZE[::-1], np.float32)
    x0, y0, x1, y1 = bars.DESIGNS[name].box
    edges[y0 + dy:y1 + dy, x0 + dx:x1 + dx] = bars.known(name).templates[i]
    monkeypatch.setattr(bars, "edge_map", lambda card: edges)
    return np.full((*SIZE[::-1], 3), 200, np.uint8)


@pytest.mark.parametrize("name", bars.DESIGNS)
def test_every_drawing_is_recognised_as_itself(monkeypatch, name):
    k, design = bars.known(name), bars.DESIGNS[name]
    for i, kind in enumerate(k.kinds):
        icon, found = bars.find(with_bar(monkeypatch, name, i), design.eras[0], design.category)
        assert found == name and icon.score > 0.95
        assert icon.name in (design.category, f"{design.category}, {kind}")  # no other kind; one that is hardly different may stay open


def test_the_place_follows_the_bar(monkeypatch):
    x0, y0, x1, y1 = bars.DESIGNS["Trainer sm"].box
    icon, _ = bars.find(with_bar(monkeypatch, "Trainer sm", 0, dx=3, dy=4), "sm", "Trainer")
    assert np.allclose([icon.x * SIZE[0], icon.y * SIZE[1], icon.w * SIZE[0], icon.h * SIZE[1]], [x0 + 3, y0 + 4, x1 - x0, y1 - y0])


@pytest.mark.parametrize("angle", bars.TILTS)
def test_a_bar_that_is_turned_a_little(monkeypatch, angle):
    card = with_bar(monkeypatch, "Trainer sm", 0)
    m = cv2.getRotationMatrix2D((SIZE[0] / 2, SIZE[1] / 2), angle, 1)
    turned = cv2.warpAffine(bars.edge_map(card), m, SIZE)
    monkeypatch.setattr(bars, "edge_map", lambda card: turned)
    x0, y0, x1, y1 = bars.DESIGNS["Trainer sm"].box
    score, _, _, (left, top, w, h) = bars.compare(card, ["Trainer sm"], bars.TILTS)
    x, y = m @ ((x0 + x1) / 2, (y0 + y1) / 2, 1)
    assert score > bars.compare(card, ["Trainer sm"])[0] + 0.1
    assert np.allclose([(left + w / 2) * SIZE[0], (top + h / 2) * SIZE[1]], [x, y], atol=2)


def test_a_bar_of_another_era_is_found(monkeypatch):
    """XY Evolutions looks like the first sets."""
    assert bars.find(with_bar(monkeypatch, "Trainer base", 0), "sv", "Trainer")[1] in ("Trainer base", "Trainer evolutions")


@pytest.mark.parametrize("kind, bgr", [("Supporter", (40, 100, 240)), ("Stadium", (60, 170, 40)), ("Item", (220, 130, 30))])
def test_the_colour_tells_the_kind(kind, bgr):
    design = bars.DESIGNS["Trainer sm"]
    x0, y0, x1, y1 = design.box
    place = (x0 / SIZE[0], y0 / SIZE[1], (x1 - x0) / SIZE[0], (y1 - y0) / SIZE[1])
    card = np.full((*SIZE[::-1], 3), 215, np.uint8)
    assert bars.colored(card, design, place) == ""
    a, b, c, d = (round(v * SIZE[0] / bars.FULL[0]) for v in design.colored)
    card[b + 4:d - 4, a + 10:c - 10] = bgr
    assert bars.colored(card, design, place) == kind


def with_word(name, word):
    """A grey card with one of the small words at its place, and the place of the bar that belongs to it."""
    card = np.full((*bars.TWICE[::-1], 3), 150, np.float32)
    left, top = (round(v * bars.TWICE[0] / bars.FULL[0]) + d for v, d in zip(bars.DESIGNS[name].word[:2], word.at))
    h, w = word.strokes.shape
    card[top:top + h, left:left + w] += word.strokes[..., None]
    x0, y0, x1, y1 = bars.DESIGNS[name].box
    return np.clip(card, 0, 255).astype(np.uint8), (x0 / SIZE[0], y0 / SIZE[1], (x1 - x0) / SIZE[0], (y1 - y0) / SIZE[1]), (left, top, w, h)


@pytest.mark.parametrize("name", [n for n, d in bars.DESIGNS.items() if d.word])
def test_the_small_word_tells_the_kind(name):
    assert bars.words(name)
    for word in bars.words(name):
        card, place, at = with_word(name, word)
        kind = bars.written(card, name, place)
        if not word.kind:  # such as the second "Trainer" of Diamond & Pearl
            assert kind is None
            continue
        assert kind.name == word.kind and kind.score > 0.8
        assert np.allclose([kind.x * bars.TWICE[0], kind.y * bars.TWICE[1], kind.w * bars.TWICE[0], kind.h * bars.TWICE[1]], at, atol=4)  # the same word in two languages may be cut a little differently


def test_a_kind_beside_the_name_is_an_entry_of_its_own():
    """In the first sets it is printed below the bar, later in it."""
    for name, outside in (("Trainer base", True), ("Trainer ex", False)):
        word = next(w for w in bars.words(name) if w.kind == "Stadium")
        card, place, _ = with_word(name, word)
        kind = bars.beside(card, Icon("Trainer", *place, 0.9), name)
        assert (kind is not None and kind.name == "Stadium") if outside else kind is None


@pytest.mark.parametrize("name", [n for n, d in bars.DESIGNS.items() if d.word])
def test_no_word_on_an_empty_or_a_noisy_card(name):
    place = with_word(name, bars.words(name)[0])[1]
    noise = np.random.default_rng(1).integers(0, 255, (825, 600, 3), np.uint8)
    for card in (np.full((825, 600, 3), 200, np.uint8), noise, cv2.GaussianBlur(noise, (0, 0), 3)):
        assert bars.written(card, name, place) is None


@pytest.mark.parametrize("size", [SIZE, bars.FULL])
def test_no_bar_on_an_empty_or_a_noisy_card(size):
    w, h = size
    noise = np.random.default_rng(1).integers(0, 255, (h, w, 3), np.uint8)
    for card in (np.full((h, w, 3), 200, np.uint8), noise, cv2.GaussianBlur(noise, (0, 0), 5)):
        for category in ("Trainer", "Energy"):
            assert bars.find(card, "sm", category) is None


def test_the_data_holds_edges_and_no_pictures():
    with np.load(bars.DATA) as d:
        assert {k.split("/")[0] for k in d.files} == set(bars.DESIGNS)
        for name in bars.DESIGNS:
            x0, y0, x1, y1 = bars.DESIGNS[name].box
            edges = d[f"{name}/edges"]
            assert edges.shape == (len(d[f"{name}/kinds"]), y1 - y0, x1 - x0) and edges.max() <= 60
            assert all(w.strokes.shape[0] <= 24 for w in bars.words(name))  # a row of letters


def test_the_browser_gets_the_data():
    import io
    import zipfile

    assert any(n.endswith("bars.npz") for n in zipfile.ZipFile(io.BytesIO(package_zip())).namelist())
