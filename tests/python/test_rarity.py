"""The rarity symbol, on empty cards with a drawn one."""

import cv2
import numpy as np
import pytest

from card_straightener import rarity
from card_straightener.fields import SIZE, Era, Fit

COLORS = {"black": (20, 20, 20), "white": (250, 250, 250), "gold": (30, 180, 245), "pink": (140, 10, 235)}  # BGR


UNMOVED = Fit()


def drawn(shape, era, dx=0, color="black", places=((0, 0),), around=False):
    """A green card with the symbol where the era has it; `around`: with a white line, as stars have on full art."""
    x, y = rarity.PLACES[era][0]
    r = rarity.PLACES[era][1][rarity.SHAPES.index(shape)]
    big = np.full((SIZE[1] * 4, SIZE[0] * 4, 3), (90, 160, 110), np.uint8)
    for a, b in places:
        points = np.rint((rarity._outline(shape, r) + (x + dx + a + 0.5, y + b + 0.5)) * 4).astype(np.int32)
        if around:
            cv2.polylines(big, [points], True, (250, 250, 250), 14)
        cv2.fillPoly(big, [points], COLORS[color])
    return cv2.resize(big, SIZE, interpolation=cv2.INTER_AREA)


def found(card, era, category="Pokemon", lies=UNMOVED):
    return rarity.find(card, Era(era, category, 1.0), lies)


@pytest.mark.parametrize("era", rarity.PLACES)
@pytest.mark.parametrize("shape", rarity.SHAPES)
def test_every_shape_in_every_era(era, shape):
    card, (x, y) = drawn(shape, era), rarity.PLACES[era][0]
    icon = found(card, era)
    assert icon.name == rarity.NAMES[shape] and icon.score > 0.9
    assert abs((icon.x + icon.w / 2) * SIZE[0] - x - 0.5) < 1.5 and abs((icon.y + icon.h / 2) * SIZE[1] - y - 0.5) < 1.5
    small = cv2.resize(card, (245, 337), interpolation=cv2.INTER_AREA)
    assert (icon := found(small, era)) is None or icon.name == rarity.NAMES[shape]


PAINT = {**COLORS, "rose": (205, 170, 250), "green": (145, 212, 125), "purple": (150, 40, 150), "teal": (145, 175, 5)}


def signed(sign, colors, card=(90, 160, 110)):
    """A card of one colour with one of the SIGNS."""
    big = np.full(((rarity.SPAN[3] - rarity.SPAN[2] + 1) * rarity.ZOOM, (rarity.SPAN[1] - rarity.SPAN[0] + 1) * rarity.ZOOM, 3), card, np.uint8)
    layers = [rarity._layer(*part) for part in sign.parts]
    for (what, *_), (_, near) in zip(sign.parts, layers):
        if what == "lined":
            big[near > 0] = 250
    for (ink, _), color in zip(layers, colors):
        big[ink > 0] = PAINT[color]
    out, (x, y) = np.full((SIZE[1], SIZE[0], 3), card, np.uint8), rarity.PLACES["sv"][0]
    out[y + rarity.SPAN[2]:y + rarity.SPAN[3] + 1, x + rarity.SPAN[0]:x + rarity.SPAN[1] + 1] = cv2.resize(big, None, fx=1 / rarity.ZOOM, fy=1 / rarity.ZOOM, interpolation=cv2.INTER_AREA)
    return out


@pytest.mark.parametrize("color", rarity.STARS)
def test_colour_of_one_star(color):
    assert found(drawn("star", "sv", color=color, around=color in ("gold", "pink")), "sv").name == rarity.STARS[color]


@pytest.mark.parametrize(("sign", "colors", "name"), [(s, c, n) for s in rarity.SIGNS for c, n in s.names.items() if n])
def test_signs_of_several_parts(sign, colors, name):
    icon = found(signed(sign, colors or ("white", "white")), "sv")
    assert icon.name == name
    assert abs(icon.x * SIZE[0] - rarity.PLACES["sv"][0][0] - min(x - r for _, x, _, r in sign.parts)) < 3


def test_a_hollow_star_is_not_a_filled_one():
    # Golden both: only the inside and the line around it differ.
    shiny = next(s for s in rarity.SIGNS if "Shiny rare" in s.names.values())
    for card in ((250, 250, 250), (40, 30, 20), (170, 100, 165)):
        assert found(signed(shiny, ("gold",), card), "sv").name == "Shiny rare"
    assert found(drawn("star", "sv", color="gold", around=True), "sv").name == "Illustration rare"


def test_a_pair_of_unknown_colour_has_a_place_but_no_name():
    pair = next(s for s in rarity.SIGNS if "Ultra Rare" in s.names.values())
    icon = found(signed(pair, ("green", "green")), "sv")
    assert icon.name == rarity.UNKNOWN and icon.w * SIZE[0] > 25


def test_the_ring_of_three_colours():
    card, (x, y) = np.full((SIZE[1], SIZE[0], 3), (170, 90, 40), np.uint8), rarity.PLACES["sv"][0]
    for (a, b), color in zip(rarity.RING, ((40, 40, 240), (70, 180, 40), (170, 80, 30))):
        cv2.circle(card, (x + rarity.RING_AT[0] + a, y + rarity.RING_AT[1] + b), 4, color, -1)
    assert found(card, "sv").name == "RGB Rare"


def test_nothing_is_no_answer():
    empty = np.full((SIZE[1], SIZE[0], 3), 120, np.uint8)
    noise = np.random.default_rng(1).integers(0, 255, (337, 245, 3), np.uint8)
    assert all(found(card, era) is None for card in (empty, noise) for era in rarity.PLACES)
    assert found(drawn("circle", "dp"), "dp", "Sideways") is None


def test_other_places():
    # A longer number, a print that is moved, trainer cards of the first EX sets.
    assert found(drawn("star", "swsh", dx=30), "swsh").name == "Rare"
    assert found(drawn("circle", "swsh", dx=9), "swsh") is None  # where Japanese cards have letters
    moved = cv2.warpAffine(drawn("diamond", "bw"), np.float32([[1, 0, -14], [0, 1, 11]]), SIZE, borderMode=cv2.BORDER_REPLICATE)
    assert found(moved, "bw", lies=Fit(1.0, -14.0, 11.0)).name == "Uncommon"
    assert found(drawn("circle", "ex-e", dx=0), "ex-e", "Trainer") is None
