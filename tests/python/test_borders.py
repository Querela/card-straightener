"""The border of a card, on drawn cards."""

import cv2
import numpy as np
import pytest

from card_straightener import borders
from card_straightener.bundle import package_zip

RNG = np.random.default_rng(3)


def bgr(lab):
    return cv2.cvtColor(np.array(lab, np.uint8).reshape(-1, 1, 3), cv2.COLOR_LAB2BGR).reshape(-1, 3)


def drawn(kind, width=9, lighter=0, size=1):
    """A card with the known border of this kind, `width` px of 244 wide, around a noisy picture."""
    kinds, profiles = borders.known()
    w, h = borders.SIZE
    card = RNG.integers(0, 255, (h, w, 3), np.uint8)
    p = profiles[kinds.index(kind)].reshape(4, -1, 3) + (lighter, 0, 0)
    # The places leave out the corners, which continue the nearest one.
    at = [((np.arange(n) / n - borders.CORNER) / (1 - 2 * borders.CORNER) * borders.PLACES).clip(0, borders.PLACES - 1).astype(int) for n in (w, h, w, h)]
    strips = [bgr(side)[i][None] for side, i in zip(p, at)]
    card[:width], card[-width:] = strips[0], strips[2]
    card[width:-width, -width:], card[width:-width, :width] = (strips[i][0, width:-width, None] for i in (1, 3))
    return cv2.resize(card, (w * size, h * size), interpolation=cv2.INTER_NEAREST)


@pytest.mark.parametrize("kind", sorted(set(borders.known()[0])))
def test_known_borders(kind):
    found = borders.recognise(drawn(kind))
    assert found and found.kind == kind
    assert found.width * borders.SIZE[0] == pytest.approx(9, abs=1)


def test_thin_border_large_picture_and_lighter_print():
    thin = borders.recognise(drawn("yellow", width=3))
    assert thin.kind == "yellow" and thin.width * borders.SIZE[0] == pytest.approx(3, abs=1)
    assert borders.recognise(drawn("silver", size=3)).kind == "silver"
    assert borders.recognise(drawn("silver", lighter=-8)).kind == "silver"


def test_art_over_a_part_of_the_border():
    card = drawn("grey")
    assert borders.recognise(card).closed
    card[:, :30][100:200] = 0
    found = borders.recognise(card)
    assert found.kind == "grey" and not found.closed


def test_a_silver_border_is_a_gradient():
    """Why a border is a profile and not one colour."""
    kinds, profiles = borders.known()
    side = profiles[kinds.index("silver")].reshape(4, -1, 3)[1, :, 0]
    assert np.ptp(side) > 2 * borders.NEAR


def test_no_guess_without_a_border():
    w, h = borders.SIZE
    assert borders.recognise(RNG.integers(0, 255, (h, w, 3), np.uint8)) is None
    assert borders.recognise(np.full((h, w, 3), (40, 160, 60), np.uint8)) is None  # a plain colour that no border has


def test_the_data_is_small_and_in_the_browser_bundle():
    assert borders.DATA.stat().st_size < 10_000
    import io
    import zipfile
    assert any(n.endswith("borders.npz") for n in zipfile.ZipFile(io.BytesIO(package_zip())).namelist())
