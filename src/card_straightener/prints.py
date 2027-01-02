"""The print of official cards as a guide to their outline (`Options.official`, plan 43).

The detection only knows that a card is a rectangle of 63:88, and a card holds more of these: its inner frame,
the frame with the name bar, a pocket around it. Official cards have few designs, though, and the average edges of
these are already there for `card-straightener info` (`eras.npz`, `layouts.npz`). Under the right outline, a card
looks like one of them; under a wrong one, all its lines are off.

The print proposes, the photo decides: a match that is weak or hardly better changes nothing (custom cards, painted
cards), and the exact place of a side always comes from an edge in the photo (`refine.py`).
"""

from __future__ import annotations

import dataclasses
import zipfile
from functools import cache

import cv2
import numpy as np

from . import CARD_RATIO, art, fields
from .candidates import Candidate, Decision, dedupe, score_quad, _valid_quad
from .cards import CardHypothesis, contains_point
from .geometry import is_convex, line_through, order_corners, overlap, quad_from_lines
from .refine import SIDE_NAMES, GradientField, Refinement, SideFit, fit_side, refine_quad
from .signals import Signals

TIGHT = {"base", "neo", "ecard", "ex", "dp", "hgss"}  # eras whose scans, and so the average prints, are cut tighter than the card …
TIGHTER = 0.018  # … by this share of the width on every side, measured on annotated photos (plan 43)
CARD = (244, 336)  # width, height at which cards are compared, as in art.edge_maps
LEAST = 0.35  # similarity from which another outline can be chosen …
GAIN = 0.10  # … and by how much it has to be more similar than the outline found without the print
TIE = 0.04  # outlines this close to the most similar one are equally good: the detection's score decides
MOVE_CLEAR, MOVE_CLEAR_GAIN = 0.55, 0.10  # the same for an outline that is moved to fit the print …
MOVE_LEAST, MOVE_GAIN = 0.42, 0.15  # … and for a less clear one, which can fit by chance, …
MOVE_EDGE = 0.5  # … so it also needs this edge support in the photo (wrong moves had up to 0.25, right ones from 0.67)
POOL = 400  # candidates compared per photo
POOL_SCORE = 0.1  # share of the winner's score a candidate needs
POOL_RATIO = 0.12  # largest deviation from 63:88: seen at an angle, a right outline can be measured 11.6 % off (foto08 card 1)
CLOSE = 0.012  # reach of the close search, share of the longer side
SIDE_GAIN = 0.01  # similarity that another edge has to gain for a side …
OWN_GAIN = 0.03  # … and the candidate's own line, on which no edge was found
CROP_RATIO = 0.05  # deviation from 63:88 up to which a picture can be a tight crop of a card …
CROPS = (0.0, 0.01, 0.02, 0.03, 0.045)  # … whose edge is this far inside the picture, share of its width
LINE = 0.25  # strength (0..1) from which a cell is a line in the debug pictures
STARTS = 8  # outlines that are tried to be moved
PRINTS = 4  # designs that are followed while moving
AROUND = (48, 66)  # px of CARD around the card that a move can use
STEPS = (10.0, 5.0, 2.5, 1.2)  # px of CARD, coarse to fine


def _smaller(vectors: np.ndarray, inset: float) -> np.ndarray:
    """Edge vectors of cards that were cut too tight, as if the missing strip (share of the width, without edges) were there."""
    w, h = art.SIZE
    m = np.array([[1 - 2 * inset, 0, inset * w], [0, 1 - 2 * inset * CARD_RATIO, inset * CARD_RATIO * h]], np.float32)
    out = [[cv2.warpAffine(e, m, (w, h), borderValue=float(np.percentile(e, 10))).ravel() for e in v.reshape(2, h, w)] for v in vectors]
    return np.array(out, np.float32).reshape(len(vectors), -1)


@cache
def designs() -> np.ndarray:
    """Average edge vectors (as art.edge_vector) of all eras and layouts, each also upside down."""
    def unit(v: np.ndarray) -> np.ndarray:
        v = v - v.mean(1, keepdims=True)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    with np.load(fields.DATA) as d:
        names = [n for n in d.files if n.startswith("mean-")]
        eras = np.array([d[n] for n in names], np.float32)
    with np.load(art.DATA) as d:
        layouts = next(d[n] for n in d.files if d[n].ndim == 2 and d[n].shape[1] == eras.shape[1]).astype(np.float32)
    # A layout does not say its era: that of the most similar average print.
    tight = np.array([n.split("-")[1] in TIGHT for n in names])
    tight = np.concatenate([tight, tight[(unit(layouts) @ unit(eras).T).argmax(1)]])
    every = np.vstack([eras, layouts])
    every[tight] = _smaller(every[tight], TIGHTER)
    every = unit(every)
    half = every.shape[1] // 2
    # Turned by 180 degrees the edges have the same strength, in reverse order.
    return np.vstack([every, np.hstack([every[:, :half][:, ::-1], every[:, half:][:, ::-1]])])


def problem() -> str | None:
    """Why the known designs cannot be used: their files belong to the package, so this is a broken installation."""
    try:
        designs()
    except (OSError, KeyError, ValueError, StopIteration, EOFError, zipfile.BadZipFile) as exc:
        names = f"{fields.DATA.name} and {art.DATA.name}"
        return f"the known card designs cannot be read ({names} in {fields.DATA.parent}: {type(exc).__name__}); install card-straightener again"
    return None


def _corners(w: float, h: float) -> np.ndarray:
    return np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)


def visible_cells(quad: np.ndarray, size: tuple[int, int]) -> np.ndarray | None:
    """Which cells of the edge maps (rows x columns) lie inside a photo of `size` (w, h); None: all. The cells at the photo's
    border are left out, as it is an edge itself."""
    w, h = art.SIZE
    x, y = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    m = cv2.getPerspectiveTransform(_corners(1, 1), np.asarray(quad, np.float32))
    p = cv2.perspectiveTransform(np.stack([x, y], -1).reshape(1, -1, 2).astype(np.float32), m)[0].reshape(h, w, 2)
    seen = ((p >= 0) & (p < size)).all(-1)
    return None if seen.all() else cv2.erode(seen.astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=1).astype(bool)


def compared(vector: np.ndarray, seen: np.ndarray | None = None, among: np.ndarray | None = None) -> np.ndarray:
    """Product of an edge vector with each of `designs()`, or of those in `among`, over the visible cells only."""
    among = designs() if among is None else among
    if seen is None:
        return among @ vector
    both = np.concatenate([seen.ravel(), seen.ravel()])
    if both.mean() < 0.5:
        return np.zeros(len(among), np.float32)
    d, v = among[:, both], vector[both]
    d, v = d - d.mean(1, keepdims=True), v - v.mean()
    return d @ v / np.maximum(np.linalg.norm(d, axis=1) * np.linalg.norm(v), 1e-6)


def likeness(bgr: np.ndarray, quad: np.ndarray, partly: bool = False) -> np.ndarray:
    """How much the picture inside `quad` looks like each of `designs()`. `partly`: what lies outside the photo does not count."""
    m = cv2.getPerspectiveTransform(np.asarray(quad, np.float32), _corners(*CARD))
    # Shrunk first where the card is large, as warping alone would leave out pixels.
    vector = art.edge_vector(cv2.warpPerspective(bgr, m, CARD, flags=cv2.INTER_AREA))
    return compared(vector, visible_cells(quad, (bgr.shape[1], bgr.shape[0])) if partly else None)


def similarity(bgr: np.ndarray, quad: np.ndarray, partly: bool = False) -> float:
    """How much it looks like the most similar design (about 0.2: not at all, 0.6: clearly)."""
    return float(likeness(bgr, quad, partly).max())


def side_by_print(bgr: np.ndarray, quad: np.ndarray, side: int) -> tuple[np.ndarray, float]:
    """An outline whose `side` lies outside the photo, with that side moved along its neighbours to where the visible print fits
    best, and the similarity then. From coarse to fine: both ends together, then each alone."""
    at, best = np.asarray(quad, np.float64), similarity(bgr, quad, partly=True)
    a, b = side, (side + 1) % 4
    along = {a: at[a] - at[(a + 3) % 4], b: at[b] - at[(b + 1) % 4]}
    for step in (0.03, 0.015, 0.007, 0.0035):
        for ends in ((a, b), (a,), (b,)):
            for sign in (-1, 1):
                for _ in range(3):
                    q = at.copy()
                    for k in ends:
                        q[k] += sign * step * along[k]
                    now = similarity(bgr, q, partly=True)
                    if now <= best + 0.001:
                        break
                    at, best = q, now
    return at, best


@dataclasses.dataclass(frozen=True)
class PrintMatch:
    """How a card lies on the design that it is most similar to, for the debug pictures."""

    edges: np.ndarray  # 0..1 per cell of the edge maps: the clear lines of the design
    hit: np.ndarray  # where the card has an edge as well, one cell off allowed
    seen: np.ndarray  # cells inside the photo
    similarity: float
    share: float  # of the design's lines that the card has
    iou: float  # lines both have, over the lines that one of them has


def print_match(card: np.ndarray, quad: np.ndarray, size: tuple[int, int]) -> PrintMatch:
    """How the straightened `card` (without a margin) lies on the most similar design. `quad`: its outline in the photo of `size`
    (w, h), as what lies outside does not count."""
    w, h = art.SIZE
    vector = art.edge_vector(cv2.resize(card, CARD, interpolation=cv2.INTER_AREA))
    cells = visible_cells(quad, size)
    like = compared(vector, cells)
    k = int(like.argmax())
    seen = np.ones((h, w), bool) if cells is None else cells

    def clear(v: np.ndarray) -> np.ndarray:
        """Only the clear lines, not the haze that the average of many pictures leaves."""
        x, y = v.reshape(2, h, w)
        edges = np.maximum(x - x.min(), y - y.min())
        low, high = np.percentile(edges[seen], (75, 99))
        return np.clip((edges - low) / max(float(high - low), 1e-6), 0, 1)

    def near(mask: np.ndarray) -> np.ndarray:
        return cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)

    design, card = clear(designs()[k]), clear(vector)
    a, b = (design > LINE) & seen, (card > LINE) & seen
    hit = near(b)
    both = int((a & hit).sum())
    return PrintMatch(design, hit, seen, float(like[k]), both / max(int(a.sum()), 1), both / max(both + int((a & ~hit).sum() + (b & ~near(a)).sum()), 1))


def moved_to_print(bgr: np.ndarray, quad: np.ndarray, partly: bool = False) -> tuple[np.ndarray, float]:
    """The outline moved until the print fits best, and the similarity then. `partly`: what lies outside the photo does not
    count, and neither does the photo's border, which is an edge itself.

    Flow:
      1. The edges of the card and of what is around it, once; from then on these are warped, not the photo.
      2. The designs that are most similar at the start.
      3. From coarse to fine: the best of all moves of a side, a corner or the whole outline, until none helps.
    """
    # 1.
    (w, h), around = CARD, np.array(AROUND, np.float32)
    card = _corners(w, h)
    to_card = cv2.getPerspectiveTransform(np.asarray(quad, np.float32), card + around)
    img = cv2.warpPerspective(bgr, to_card, (w + 2 * AROUND[0], h + 2 * AROUND[1]), flags=cv2.INTER_AREA)
    maps = [cv2.dilate(np.minimum(s / art.STRONG, 1), np.ones((2, 2), np.uint8)) for s in art.steps(cv2.GaussianBlur(img, (0, 0), 0.7))]
    half = (w // 2, h // 2)
    inside = None
    if partly:
        inside = cv2.warpPerspective(np.full(bgr.shape[:2], 255, np.uint8), to_card, (img.shape[1], img.shape[0]), flags=cv2.INTER_NEAREST)
        inside = cv2.erode(inside, np.ones((9, 9), np.uint8), borderValue=255)

    def like(q: np.ndarray, among: np.ndarray) -> np.ndarray:
        m = cv2.getPerspectiveTransform((q + around).astype(np.float32), _corners(*half))
        v = np.concatenate([cv2.resize(cv2.warpPerspective(e, m, half), art.SIZE, interpolation=cv2.INTER_AREA).ravel() for e in maps])
        v -= v.mean()
        seen = None if inside is None else cv2.resize(cv2.warpPerspective(inside, m, half), art.SIZE, interpolation=cv2.INTER_AREA) > 250
        return compared(v / max(float(np.linalg.norm(v)), 1e-6), seen, among)

    # 2.
    at = card.astype(np.float64)
    follow = designs()[np.argsort(-like(at, designs()))[:PRINTS]]
    best = float(like(at, follow).max())

    # 3.
    middle = card - card.mean(0)
    unit = []
    for axis in (0, 1):
        for corners in ([0], [1], [2], [3], [0, 1, 2, 3], [0, 1] if axis else [1, 2], [2, 3] if axis else [3, 0]):
            m = np.zeros((4, 2))
            m[corners, axis] = 1
            unit.append(m)
    unit += [middle / (w / 2), np.stack([-middle[:, 1], middle[:, 0]], 1) / (h / 2)]  # larger, turned
    for step in STEPS:
        for _ in range(8):
            tries = [q for m in unit for sign in (-step, step) if np.abs((q := at + sign * m) - card).max() < min(AROUND) - 4]
            if not tries:
                break
            found = [float(like(q, follow).max()) for q in tries]
            k = int(np.argmax(found))
            if found[k] <= best + 0.0015:
                break
            at, best = tries[k], found[k]
    back = cv2.perspectiveTransform((at + around)[None].astype(np.float32), np.linalg.inv(to_card))[0]
    return back.astype(np.float64), float(like(at, designs()).max())


def best_by_print(first: Candidate, pool: list[Candidate], bgr: np.ndarray, sig: Signals) -> Candidate:
    """`first`, or the outline that the print speaks for clearly (with a Decision that says so).

    Flow:
      1. How similar is each candidate? Among about equally similar ones the detection's score decides.
      2. If that is much better than `first`, take it.
      3. If moving one of the best outlines makes the print fit clearly and much better still, take that.
    """
    # 1.
    before = similarity(bgr, first.quad)
    like = [similarity(bgr, c.quad) for c in pool]
    first.terms["print"] = before
    chosen, now = first, before
    if pool:
        k = max((i for i in range(len(pool)) if like[i] >= max(like) - TIE), key=lambda i: pool[i].score)

        # 2.
        if like[k] >= LEAST and like[k] >= before + GAIN:
            chosen, now = dataclasses.replace(pool[k], terms=pool[k].terms | {"print": like[k], "print_before": before}), like[k]
            chosen.decisions = [*pool[k].decisions, Decision("known_print", first, chosen.quad)]

    # 3.
    size = float(np.linalg.norm(first.quad[2] - first.quad[0]))
    order = [chosen.quad] + [pool[i].quad for i in np.argsort(-np.array(like))] if pool else [chosen.quad]
    starts = [q for q, _ in dedupe([(q, "") for q in order[:60]], 0.03 * size)][:STARTS]
    for quad, fits in sorted((moved_to_print(bgr, q) for q in starts), key=lambda m: -m[1]):
        quad = order_corners(quad)
        clear = fits >= MOVE_CLEAR and fits >= now + MOVE_CLEAR_GAIN
        if not clear and not (fits >= MOVE_LEAST and fits >= now + MOVE_GAIN):
            break
        if not _valid_quad(quad, sig.mag.shape, 0.02):
            continue
        moved = score_quad(quad, sig, "print")
        if clear or moved.terms["edge"] >= MOVE_EDGE:
            moved.terms |= {"print": fits, "print_before": before}
            moved.decisions = [*chosen.decisions, Decision("moved_to_print", chosen, quad)]
            return moved
    return chosen


def crops(shape: tuple[int, ...], sig: Signals) -> list[Candidate]:
    """Outlines for a picture that is cut close to the card: the whole picture and slightly smaller rectangles.
    The sides of such a card have hardly any background, so the detection prefers lines inside the card."""
    h, w = shape[:2]
    if abs(w / h / CARD_RATIO - 1) > CROP_RATIO:
        return []
    return [score_quad((_corners(w, h) + _corners(-2 * d * w, -2 * d * w) + d * w).astype(np.float64), sig, "crop") for d in CROPS]


def same_card(first: Candidate, cands: list[Candidate], bgr: np.ndarray, sig: Signals) -> list[Candidate]:
    """The candidates that can be another outline of the primary card: around the same place as `first`, as another card in the
    photo has a turn of its own."""
    def same_place(c: Candidate) -> bool:
        return contains_point(first.quad, c.quad.mean(0)) or contains_point(c.quad, first.quad.mean(0))

    pool = [c for c in cands if c is not first and c.score >= POOL_SCORE * first.score and abs(c.terms["ratio_dev"]) <= POOL_RATIO and same_place(c)][:POOL]
    return pool + crops(bgr.shape, sig)


def same_further_card(quad: np.ndarray, others: list[np.ndarray], cands: list[Candidate]) -> list[Candidate]:
    """The same for a further card: candidates that show about the same part of the photo and leave the other cards alone."""
    near = [c for c in cands if c.quad is not quad and abs(c.terms["ratio_dev"]) <= POOL_RATIO
            and min(overlap(c.quad, quad), overlap(quad, c.quad)) >= 0.6 and all(overlap(o, c.quad) < 0.15 for o in others)]
    return sorted(near, key=lambda c: -c.score)[:POOL // 4]


def start_by_print(first: Candidate, rank: int, others: list[np.ndarray], cands: list[Candidate], bgr: np.ndarray, sig: Signals) -> Candidate:
    """The outline of one card that the print speaks for, or `first`. `others`: the outlines of the other cards."""
    if rank == 1:
        return best_by_print(first, same_card(first, cands, bgr, sig), bgr, sig)
    best = best_by_print(first, same_further_card(first.quad, others, cands), bgr, sig)
    return best if all(overlap(o, best.quad) < 0.15 for o in others) else first


def prefer_known_print(cands: list[Candidate], bgr: np.ndarray, sig: Signals) -> list[Candidate]:
    """The candidates with the outline first that the print speaks for, if it is clear. `bgr`: the working image."""
    if not cands:
        return cands
    first = cands[0]
    best = start_by_print(first, 1, [], cands, bgr, sig)
    # The copy takes the place of its original.
    return cands if best is first else [best] + [c for c in cands if c.quad is not best.quad]


def prefer_known_cards(cards: list[CardHypothesis], cands: list[Candidate], bgr: np.ndarray, sig: Signals) -> None:
    """The same for every card but the primary: among the candidates that show about the same part of the photo
    and leave the other cards alone. A new outline is appended to `cands`."""
    for k in cards[1:]:
        others = [o.quad for o in cards if o is not k]
        best = start_by_print(cands[k.candidate], k.rank, others, cands, bgr, sig)
        if best is not cands[k.candidate]:
            cands.append(best)
            k.quad, k.candidate, k.source = best.quad, len(cands) - 1, k.source + "+print"


def refine_by_print(bgr: np.ndarray, field: GradientField, quad: np.ndarray, usual: Refinement) -> Refinement:
    """The refined outline, each side on the edge with which the print fits best.

    The usual search reaches far outwards, as candidates often lie on an inner frame. Where the candidate is right
    already, a side can end at a sleeve, a pocket, a neighbour or a line of the print.

    Flow:
      1. Per side: the usual edge, the edges close to the candidate, and the candidate's own line.
      2. Side by side, take another line if the print fits better by more than SIDE_GAIN (the candidate's own line,
         which is no edge, needs OWN_GAIN), until nothing changes.
    """
    # 1.
    if not usual.sides:
        return usual
    h, w = bgr.shape[:2]
    scale = min(1.0, 1024 / max(h, w))  # the similarity needs no more
    small = bgr if scale == 1 else cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    options = [[(s, 0.0)] for s in (usual.sides if usual.accepted else refine_quad(field, quad, (w, h), reach=CLOSE).sides)]
    longer = float(max(np.linalg.norm(np.roll(quad, -1, 0) - quad, axis=1)))
    for i, (p, q) in enumerate(zip(quad, np.roll(quad, -1, 0))):
        for reach in (CLOSE, CLOSE / 3):
            fit = fit_side(field, p, q, 0.1, max(3.0, reach * longer), SIDE_NAMES[i], None, 1.5)
            if fit.refined and fit.support >= 0.4:
                options[i].append((fit, SIDE_GAIN))
        own = dataclasses.replace(options[i][0][0], line=line_through(p, q), support=0.0, refined=False, rule="print")
        options[i].append((own, OWN_GAIN))

    def fits(sides: list[SideFit]) -> tuple[float, np.ndarray | None]:
        found = quad_from_lines(*(s.line for s in sides))
        if found is None or not is_convex(found) or np.abs(found - quad).max() > 0.06 * np.linalg.norm(quad[2] - quad[0]):
            return -1.0, None
        return similarity(small, found * scale), found

    # 2.
    sides = [o[0][0] for o in options]
    best, at = fits(sides)
    changed: set[int] = set()
    for _ in range(3):
        before = best
        for i in range(4):
            for side, least in options[i][1:]:
                now, found = fits([*sides[:i], side, *sides[i + 1:]])
                if now > best + least:
                    best, at, sides = now, found, [*sides[:i], side, *sides[i + 1:]]
                    changed.add(i)
        if best == before:
            break
    if not changed or at is None or best < LEAST:  # not like any known design: the print has no say
        return usual
    names = ", ".join(SIDE_NAMES[i] for i in sorted(changed))
    return Refinement(at, sides, quad, True, f"{names} placed where the print fits better")


__all__ = ["problem", "start_by_print", "PrintMatch", "print_match", "refine_by_print", "similarity", "moved_to_print", "prefer_known_print", "prefer_known_cards"]
