"""Icons of a card: the known drawings put on an empty card."""

import cv2
import numpy as np
import pytest

from card_straightener import icons, stamps
from card_straightener.bundle import package_zip


def edges_with(kind, i, dx=0, dy=0):
    """Edge map and colours of the kind's region with its i-th template in the middle, moved by dx, dy."""
    k = icons.known(kind)
    _, _, w, h = icons.KINDS[kind].region
    th, tw = k.templates.shape[1:]
    x, y = (w - tw) // 2 + dx, (h - th) // 2 + dy
    edges, lab = np.zeros((h, w), np.float32), np.zeros((h, w, 3), np.float32)
    edges[y:y + th, x:x + tw] = k.templates[i]
    lab[..., 1:] = k.tints[i]
    return edges, lab, (x, y)


@pytest.mark.parametrize("kind", icons.KINDS)
def test_every_drawing_is_recognised_as_itself(kind):
    k = icons.known(kind)
    for i, name in enumerate(k.names):
        edges, lab, _ = edges_with(kind, i)
        found, score, _, _ = icons.compare(kind, k, edges, lab)
        assert found == name and score > 0.99


def test_moved_by_some_pixels():
    k = icons.known("trainer")
    edges, _, at = edges_with("trainer", 0, dx=5, dy=-6)
    found, score, lead, place = icons.compare("trainer", k, edges, None)
    assert found == k.names[0] and score > 0.99 and lead > icons.KINDS["trainer"].lead and place == at


def test_the_colour_counts_for_the_type():
    k = icons.known("type")
    i = k.names.index("Fire")
    edges, lab, _ = edges_with("type", i)
    right = icons.compare("type", k, edges, lab)[1]
    lab[..., 1:] = 60
    assert icons.compare("type", k, edges, lab)[1] < right - 0.2


def test_an_unreadable_digit_gives_no_answer():
    """Stage 1 and Stage 2: in the middle between both drawings there is no lead."""
    k = icons.known("stage")
    one = k.names.index("Stage 1")
    window = k.templates[one]
    assert icons.digit(k, one, window)[0] == "Stage 1" and icons.digit(k, one, window)[1] > icons.DIGIT
    twins = [i for i, n in enumerate(k.names) if n == "Stage 2"]
    both = (window > 0) & (k.templates[twins] > 0)
    nearest = twins[int((np.abs(k.templates[twins] - window) * both).sum((1, 2)).argmin())]
    assert icons.digit(k, one, k.templates[nearest])[0] == "Stage 2"


@pytest.mark.parametrize("size", [(245, 337), (600, 825)])
def test_no_guess_on_an_empty_or_a_noisy_card(size):
    w, h = size
    assert icons.find(np.full((h, w, 3), 200, np.uint8)) == {}
    noise = np.random.default_rng(1).integers(0, 255, (h, w, 3), np.uint8)
    assert icons.find(noise) == {}
    assert icons.find(cv2.GaussianBlur(noise, (0, 0), 5)) == {}


def test_the_data_holds_edges_and_no_pictures():
    with np.load(icons.DATA) as d:
        for name in d.files:
            assert name.split("-")[-1] in ("names", "edges", "tints", "eras")
            if name.endswith("edges"):
                assert d[name].ndim == 3 and d[name].max() <= 60  # one channel, the range of an edge map
    assert icons.DATA.stat().st_size < 600_000


def test_packed_for_the_browser():
    assert b"card_straightener/icons.npz" in package_zip()


def test_the_same_edges_as_the_stamps():
    assert icons.edge_map is stamps.edge_map
