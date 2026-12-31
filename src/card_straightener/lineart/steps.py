"""The chain of steps from a flat card to its line art.

Each step remembers its last result together with the settings it depends on, so a changed setting
recomputes only that step and those after it. The learned lines are the slow part; they depend only
on the art and the working size.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, Callable

import cv2
import numpy as np

from .. import layout, models, stamps
from ..art import FULL_ART, LARGEST_TEXT, CardLayout, cut, recognise
from ..depth import estimate_depth
from ..info import inspect
from ..models import ModelFailed
from ..skeleton import Skeleton, skeleton
from . import click, color_names, icons, numbers, vector
from . import composition as co
from . import lines as ln
from . import pens as pn
from . import planes as pl
from . import shading as sh
from . import subject as sj
from . import upscale as up
from .flatten import flatten
from .options import REFERENCE, WHOLE, LineartOptions, Mark
from .render import RIM, draw, over_colors, roles
from .text import fill, letters

INK_WIDTH = 11  # px, the widest drawn line
EDGE_BLUR = 4  # px, scale at which an edge has to be visible to count as strong
NEAR = 11  # px, two sources' lines closer than this are the same line
LEFTOVER = 25  # px, shortest line that a second source adds
REMOVE_HALO = 13  # px, how much a removed object grows, to cover its outline
ROOM = 0.12  # share of the card around the window in which art that leaves it is looked for
MOST = 0.4  # share of the window's edge that a subject leaving it crosses at most
HALO = 9  # px, how much the mask of the printed letters grows
PRINT = ("text", "small print", "icon")  # areas of the skeleton that hide the picture


@dataclass
class LineartResult:
    image: np.ndarray  # grey, black lines on white, twice the working size
    art: np.ndarray  # the working picture, printed text filled in
    cut: np.ndarray  # the same before anything was filled
    lines: np.ndarray  # 1 px lines (0/1) at the working size
    sources: list[str]  # the line sources used, by priority
    flat: np.ndarray | None = None  # the flat colours, if a source or `colors` needed them
    colors: np.ndarray | None = None  # the flat colours with the drawing on top
    strengths: dict[str, np.ndarray] = field(default_factory=dict)  # per source, 0..1
    window: tuple[float, float, float, float] = FULL_ART  # the part of the card that was drawn
    layout: CardLayout | None = None  # None: unknown layout
    subject: np.ndarray | None = None  # mask (0/1) of the subject; None: not told apart
    stamps: list[str] = field(default_factory=list)  # names of the stamps that were removed
    icons: list[str] = field(default_factory=list)  # and of the icons and labels

    # For `svg` and `numbers`.
    areas: np.ndarray | None = None  # number of the flat area per pixel
    parts: list[np.ndarray] = field(default_factory=list)  # the lines as outline, inside, background
    widths: list[float] = field(default_factory=list)  # of the three parts, in px of the working picture
    joined: tuple[np.ndarray, np.ndarray] | None = None  # `areas` and `flat` with similar colours joined within the lines; None: not asked for
    toned: tuple[np.ndarray, np.ndarray] | None = None  # the greys in place of `areas` and `flat`; None: not asked for
    drawn: np.ndarray | None = None  # mask (0/1) of what is drawn; None: all of it
    options: LineartOptions = field(default_factory=LineartOptions)
    numbers_step: Callable[[Callable[[], numbers.Numbers]], numbers.Numbers] | None = None  # the card's cache
    tones_step: Callable[[bool], tuple[np.ndarray, np.ndarray]] | None = None  # the same for `tones`
    light_step: Callable[[], tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None  # and for `light`
    skeleton_step: Callable[[], Skeleton] | None = None  # and for `skeleton`
    study_step: Callable[[str], np.ndarray] | None = None  # the pictures of the composition; None: not asked for
    study_window: tuple[float, float, float, float] = FULL_ART  # the part of the card with the art, which they show
    _numbers: numbers.Numbers | None = None
    _planes: np.ndarray | None = None

    def svg(self, dpi: float = 300, colors: bool = False) -> str:
        """The drawing as paths; with `colors` on top of the flat colours (needs a run with `colors`)."""
        if not colors:
            return vector.lines_svg(self.parts, self.widths, dpi)
        o = self.options
        hints = sh.hints_svg(self.light()[2], o.px(1)) if o.light_on_colors and o.light_look == "hints" else ()
        return vector.lines_svg(self.parts, self.widths, dpi, *self.painting(o.light_on_colors), hints)

    def filling(self) -> tuple[np.ndarray, np.ndarray]:
        """Areas and colours that are painted: the flat colours, or what takes their place."""
        if self.areas is None or self.flat is None:
            raise ValueError("this needs the flat colours")
        return self.joined or self.toned or (self.areas, self.flat)

    def light(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Areas and colours without their shading, and where light (1) and shadow (-1) lie (needs a run with `colors`)."""
        if self.light_step is None:
            raise ValueError("light and shadow need the flat colours")
        return self.light_step()

    def painting(self, light: bool) -> tuple[np.ndarray, np.ndarray]:
        """Areas and colours of the coloured picture; with `light` also as light and dark areas, unless they are shown as hints."""
        if not light:
            return self.filling()
        o, (areas, flat, shade) = self.options, self.light()
        if o.light_base == "colors" or self.toned:
            areas, flat = self.filling()
        return sh.lit(areas, flat, shade) if o.light_look == "areas" else (areas, flat)

    def paint(self, light: bool, paper: bool = False) -> np.ndarray:
        """The coloured picture with the lines on top; `paper`: hints on white instead."""
        hints = sh.hints(self.light()[2], self.options.px(1)) if light and self.options.light_look == "hints" else None
        flat = np.full_like(self.art, 255) if paper and hints is not None else self.painting(light)[1]
        return over_colors(flat, self.image, hints)

    def tones(self, study: bool = False) -> np.ndarray:
        """The picture in greys (BGR); `study`: with the settings of the mode Analysis."""
        o = self.options
        count, way = (o.study_tones, o.study_tone_from) if study else (o.tones, o.tone_from)
        out = self.tones_step(study)[1] if count and self.tones_step else sh.grey(self.art, way)
        return out if self.drawn is None else np.where(self.drawn[..., None] > 0, out, 255).astype(np.uint8)

    def skeleton(self) -> Skeleton:
        """The layout of the full card as flat areas; not only of the part that is drawn."""
        assert self.skeleton_step is not None
        return self.skeleton_step()

    def study(self, name: str) -> np.ndarray:
        """A picture of the composition (BGR): `planes`, `shapes` or `lines` (needs a run with `composition`)."""
        if self.study_step is None:
            raise ValueError("this needs the composition")
        return self.study_step(name)

    def planes(self) -> np.ndarray:
        """What the lines enclose: a number per pixel. What lies outside of the window is one more."""
        if self._planes is None:
            self._planes = _planes_in(self.lines, self.subject, self.drawn, self.options.px(1))
        return self._planes

    def numbers(self) -> numbers.Numbers:
        """The areas for colour by numbers (needs a run with `colors`)."""
        if self.areas is None or self.flat is None:
            raise ValueError("colour by numbers needs the flat colours")
        if self._numbers is None:
            o = self.options
            areas, flat = self.filling()
            plane = self.planes() if self.joined else None  # with it, borders of planes stay
            colors = o.tones if self.toned and o.tones else o.colors
            make = partial(numbers.make, areas, flat, colors, o.px(1), o.pens if o.pens_only else (), plane)
            self._numbers = self.numbers_step(make) if self.numbers_step else make()
        return self._numbers

    def legend(self) -> numbers.Legend | None:
        """What the legend of `numbers` says beside the numbers: codes of the pens, colour names or nothing.
        A `?` marks a pen that is no good match."""
        n, o = self.numbers(), self.options
        if not o.pens:
            return numbers.Legend(color_names.names(n.palette)) if o.color_names else None
        pen, apart, _ = numbers.matches(n, o.pens)
        texts = [f"{o.pens[k].code} {o.pens[k].name}".strip() + (" ?" if d >= o.poor_match else "") for k, d in zip(pen, apart)]
        paint = pn.colors([o.pens[k] for k in pen])[:, None]
        return numbers.Legend(texts, np.concatenate([n.card[:, None], paint], 1) if o.compare_pens else paint)

    def poor_areas(self) -> np.ndarray:
        """Per area of `numbers`: no pen is a good match."""
        n, o = self.numbers(), self.options
        return numbers.matches(n, o.pens)[2] >= o.poor_match if o.pens else np.zeros(len(n.color), bool)

    def legend_json(self) -> dict[str, Any]:
        """The legend as data: `colors` by number; `poor_share`: how much of the picture has no good match."""
        n, o = self.numbers(), self.options
        rows: list[dict[str, Any]] = [{"number": k + 1, "color": vector.hex_color(n.card[k])[1:], "share": round(float(n.share[k]), 4)} for k in range(len(n.palette))]
        if o.pens:
            pen, apart, _ = numbers.matches(n, o.pens)
            for r, k, d in zip(rows, pen, apart):
                r |= {"pen": o.pens[k].code, "pen_color": o.pens[k].hex, "difference": round(float(d), 1), "poor": bool(d >= o.poor_match)}
        return {"colors": rows, "poor_share": round(float(self.poor_areas()[n.areas].mean()), 4)}

    def to_json(self) -> dict[str, Any]:
        h, w = self.image.shape[:2]
        known = self.layout
        return {"window": [round(v, 4) for v in self.window],
                "layout": known.kind if known else "unknown", "size": [w, h], "sources": self.sources, "stamps": self.stamps, "icons": self.icons,
                "subject_share": None if self.subject is None else round(float(self.subject.mean()), 3),
                "ink_share": round(float((self.image < 128).mean()), 4)}


def _planes_in(lines: np.ndarray, subject: np.ndarray | None, drawn: np.ndarray | None, px: float) -> np.ndarray:
    """The planes of a drawing; what lies outside of `drawn` is one more."""
    plane = pl.planes(lines, subject, px)
    return plane if drawn is None else np.where(drawn > 0, plane, plane.max() + 1).astype(np.int32)


def _outside_white(areas: np.ndarray, flat: np.ndarray, drawn: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """Areas and colours with everything outside of `drawn` as one white area."""
    if drawn is None:
        return areas, flat
    areas = np.where(drawn > 0, areas, areas.max() + 1)
    areas = np.unique(areas, return_inverse=True)[1].reshape(drawn.shape).astype(np.int32)  # without gaps: areas outside are gone
    return areas, np.where(drawn[..., None] > 0, flat, 255).astype(np.uint8)


def _pixels(part: tuple[float, float, float, float], window: tuple[float, float, float, float], shape: tuple[int, int]) -> tuple[slice, slice]:
    """Rows and columns of a part of the card in the picture of `window`."""
    x0, y0, x1, y1 = part
    sx, sy = shape[1] / (window[2] - window[0]), shape[0] / (window[3] - window[1])
    return slice(round((y0 - window[1]) * sy), round((y1 - window[1]) * sy)), slice(round((x0 - window[0]) * sx), round((x1 - window[0]) * sx))


class Lineart:
    """One card; `run` with changing settings."""

    def __init__(self, bgr: np.ndarray):
        self.bgr = bgr
        self.computed: list[str] = []  # the steps the last run had to compute
        self.used: set[tuple[str, int]] = set()  # the models the last run needed, also where a step was kept: name and file index
        self._cache: dict[str, tuple[Any, Any, set[tuple[str, int]]]] = {}  # key, value, models

    def _step(self, name: str, key: Any, compute: Callable[[], Any]) -> Any:
        if name in self._cache and self._cache[name][0] == key:
            _, value, used = self._cache[name]
            models.note(used)  # for the step around this one
        else:
            with models.watch() as used:
                value = compute()
            self._cache[name] = (key, value, used)
            self.computed.append(name)
        self.used |= used
        return value

    def layout(self) -> CardLayout | None:
        return self._step("layout", (), lambda: recognise(self.bgr))

    def window(self, o: LineartOptions) -> tuple[float, float, float, float]:
        """The part of the card to draw: all of it, the art window of its layout, or set by hand."""
        if o.window is None:
            return WHOLE
        return (self.art_window() or FULL_ART) if isinstance(o.window, str) else o.window

    def art_window(self) -> tuple[float, float, float, float] | None:
        """The art window of the card's layout; None: full art or an unknown layout."""
        known = self.layout()
        return known.window if known else None

    def study_window(self, o: LineartOptions) -> tuple[float, float, float, float]:
        """The part of the card with the art: of the full card its art window, or what lies within the border."""
        return self.window(replace(o, window=o.window or "art"))

    def _view(self, o: LineartOptions) -> tuple[float, float, float, float]:
        """The part of the card to work on: with `overflow` more than the window."""
        x0, y0, x1, y1 = self.window(o)
        if not o.overflow or o.window is None:
            return x0, y0, x1, y1
        return max(0.0, x0 - ROOM), max(0.0, y0 - ROOM), min(1.0, x1 + ROOM), min(1.0, y1 + ROOM)

    def art(self, o: LineartOptions) -> np.ndarray:
        """The chosen part of the card at the working size, smoothly enlarged if it is small."""
        plain = self._plain(o)
        part = cut(self.bgr, self._view(o))
        if up.available() and (max(plain.shape[:2]) / max(part.shape[:2]) >= up.WORTH if o.upscale is None else o.upscale):
            try:
                return cv2.resize(up.upscale(part), plain.shape[1::-1], interpolation=cv2.INTER_AREA)
            except ModelFailed:
                pass
        return plain

    def _plain(self, o: LineartOptions) -> np.ndarray:
        """The same without the model. The subject is searched here: on the smooth picture the models
        mistook the background for it more often (lab/lineart-eval)."""
        part = cut(self.bgr, self._view(o))
        if min(part.shape[:2]) < 8:
            raise ValueError("the art window is too small")
        s = o.size / max(part.shape[:2])
        return cv2.resize(part, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)

    def _text(self, artwork: bool) -> list[layout.TextBox]:
        """Text lines on the card, none without the model. Lettering in the artwork (the big attack
        names of Mega Attack Rares) is left out unless `artwork`: it is larger than printed text, or
        where this layout prints none."""
        if not layout.available():
            return []
        try:
            boxes = layout.detect_text(self.bgr)[0]
        except ModelFailed:
            return []
        known = self.layout()
        if artwork:
            return boxes
        return [b for b in boxes if (known.prints(b) if known else b.h <= LARGEST_TEXT)]

    def _learned(self, model: str, compute: Callable[[], np.ndarray]) -> np.ndarray | None:
        """None without the model; the other sources then take over."""
        if not models.available(model):
            return None
        try:
            return compute()
        except ModelFailed:
            return None

    def _subject(self, art: np.ndarray, part: tuple[slice, slice] | None) -> np.ndarray | None:
        """The subject. `part` is the window in a larger view: the window decides what the subject is, as
        the models take the card's frame for a subject. Outside of it only what continues the subject counts."""
        if part is None:
            return sj.find(art, sj.available())
        inner = sj.find(art[part].copy(), sj.available())
        if inner is None:
            return None
        out = np.zeros(art.shape[:2], np.uint8)
        out[part] = inner
        wide = sj.find(art, tuple(n for n in sj.available() if n != "figure"))  # that one finds nothing next to a frame
        if wide is None:
            return out
        beyond = wide.copy()
        beyond[part] = 0

        # The subject crosses the window's edge at a few places; a mask along most of it is the frame.
        window = np.zeros_like(out)
        window[part] = 1
        rim = cv2.dilate(window, np.ones((3, 3), np.uint8)) - window
        if beyond[rim > 0].mean() > MOST:
            return out
        near = cv2.dilate(out, np.ones((5, 5), np.uint8))
        n, lab = cv2.connectedComponents(beyond, connectivity=4)
        for i in range(1, n):
            piece = lab == i
            if near[piece].any():
                out[piece] = 1
        return out

    def _subject_on_card(self, o: LineartOptions, holes: np.ndarray) -> np.ndarray | None:
        """The subject for the full card: searched in the art window alone and as large as if only that
        was drawn, as the models take the frame for a subject and miss parts of a small one."""
        frame = self.art_window()
        if frame is None:
            return sj.find(fill(self._plain(o), holes), sj.available())
        ys, xs = _pixels(frame, WHOLE, holes.shape)
        art = self._plain(replace(o, window=frame, overflow=False))
        hidden = cv2.resize(holes[ys, xs], art.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        inner = sj.find(fill(art, hidden), sj.available())
        if inner is None:
            return None
        out = np.zeros(holes.shape, np.uint8)
        out[ys, xs] = cv2.resize(inner, (xs.stop - xs.start, ys.stop - ys.start), interpolation=cv2.INTER_NEAREST)
        return out

    def _marked(self, art: np.ndarray, base: Any, window: tuple[float, float, float, float], marks: tuple[Mark, ...]) -> list[tuple[Mark, np.ndarray]]:
        """The marks inside the window with the masks of their objects; none without the model."""
        if not marks or not click.available():
            return []
        x0, y0, x1, y1 = window
        out = []
        try:
            embedding = self._step("click", base, lambda: click.embed(art))
            for m in marks:
                x, y = (m.x - x0) / (x1 - x0), (m.y - y0) / (y1 - y0)
                if 0 <= x <= 1 and 0 <= y <= 1:
                    out.append((m, click.object_at(embedding, art.shape[:2], x, y, m.size)))
        except ModelFailed:
            return []
        return out

    def _composition(self, o: LineartOptions, art: np.ndarray, subject: np.ndarray | None, key: tuple) -> Callable[[str], np.ndarray]:
        """The pictures of the composition, each made when it is asked for.
        `art`, `subject`: of the drawing; `key`: what they depend on.

        Flow:
          1. The part of the card: of the full card its art window (without one, what lies within the border), as frame and texts are no composition.
             Lengths are those of a picture of this size, so the part looks the same however much of the card is drawn.
          2. What needs a model, now: in the browser a model can only be asked for during a run.
          3. The rest later: planes, then the shapes and lines that are made from them.
        """
        # 1. The part.
        base, whole = key[0], self._view(o)
        window = self.study_window(o)
        part = _pixels(window, whole, art.shape[:2])
        art_part = art[part].copy()
        px = max(art_part.shape[:2]) / REFERENCE

        # 2. The models. The edges are those of the drawing, also if that does not use them.
        there = (models.available("edges"), models.available("depth"))
        edges = self._step("edges", (base, there[0]), partial(self._learned, "edges", lambda: ln.edge_strength(art, o.px(EDGE_BLUR))))
        depth = self._step("depth", (base, window, there[1]), partial(self._learned, "depth", lambda: estimate_depth(art_part)))
        known = self._step("icons", (), lambda: inspect(self.bgr))

        # 3. The pictures.
        scene_key = (key, window, there)

        def scene() -> co.Scene:
            hidden = np.zeros(art.shape[:2], np.uint8)
            for a in skeleton(known, self.bgr.shape[1] / self.bgr.shape[0]).areas:
                if a.kind in PRINT:
                    rows, columns = _pixels((a.box[0], a.box[1], a.box[2], a.box[3]), whole, art.shape[:2])
                    hidden[max(0, rows.start):max(0, rows.stop), max(0, columns.start):max(0, columns.stop)] = 1
            return co.scene(art_part, None if subject is None else subject[part].copy(), None if edges is None else edges[part].copy(), depth, hidden[part].copy(), px)

        def picture(name: str) -> np.ndarray:
            s = self._step("scene", scene_key, scene)
            count = o.study_planes
            planes_key = (scene_key, count, o.study_plane_depth, o.study_plane_simplify, o.study_plane_area, o.study_plane_subject)
            plane = self._step("study planes", planes_key, lambda: co.planes(s, *planes_key[1:]))
            if name == "planes":
                return co.planes_picture(plane, count)
            if name == "shapes":
                how = (o.study_shape_from == "lines", o.study_shape_polygons, o.study_shape_area)
                return co.shapes_picture(self._step("study shapes", (planes_key, how), lambda: co.shapes(s, plane, count, *how)), plane.shape, count)
            drawn = (o.study_lines, o.study_line_smooth, o.study_line_length)
            return co.lines_picture(s.art, self._step("study lines", (planes_key, drawn), lambda: co.main_lines(s, plane, *drawn)))
        return picture

    def run(self, o: LineartOptions, colors: bool = False, composition: bool = False) -> LineartResult:
        """`colors` also makes the picture in flat colours, `composition` prepares `LineartResult.study`.

        Flow:
          1. Recognise the layout, cut out the art, bring it to the working size, fill the printed text
             and, if asked for, known stamps, icons and the objects marked for removal.
          2. Learned lines (edges, drawing). Without them the two classic sources are switched on, unless set by hand.
          3. The subject. Without a model the whole picture counts as subject.
             It is searched on the plainly enlarged picture. Marks add objects to it or take them away. With `overflow`: what is drawn outside the window.
          4. Drawn dark lines, and borders of the flat colours.
          5. Per source: keep the lines the detail asks for, thinned to 1 px; the background has its own detail.
          6. Join the sources, close small gaps. With `overflow` add the window's frame.
          7. Draw them, with a width each for the outline, the inside and the background. If asked for,
             take the greys of the tones instead of the flat colours, and join similar colours within what
             the lines enclose. Tones, light and shadow, and the composition are only computed when used or looked at.
        """
        self.computed, self.used = [], set()

        # 1. The art.
        window = self._view(o)
        base: tuple = (window, o.size, o.upscale, up.available())
        art = whole = self._step("art", base, lambda: self.art(o))
        holes = np.zeros(art.shape[:2], np.uint8)  # what is filled, for the subject's own picture
        marks_key = (o.marks, click.available()) if o.marks else ()
        marked = self._step("marks", (base, marks_key), lambda: self._marked(art, (window, o.size, o.upscale), window, o.marks)) if o.marks else []
        if o.text_fill > 0:
            text_key = (layout.available(), o.artwork_text)
            boxes = self._step("text", text_key, lambda: self._text(o.artwork_text))
            if boxes:
                holes = self._step("letters", (base, text_key), lambda: letters(art, boxes, window, o.px(HALO)))
                filled = self._step("filled", (base, text_key), lambda: fill(art, holes))
                base += (text_key, o.text_fill)
                share = o.text_fill / 100
                art = self._step("blended", base, lambda: cv2.addWeighted(art, 1 - share, filled, share, 0))
        removed = [mask for m, mask in marked if m.kind == "remove"]
        found_stamps = self._step("stamps", (), lambda: stamps.find(self.bgr)) if o.remove_stamps else []
        if found_stamps:
            removed.append(stamps.draw(found_stamps, art.shape[:2], window))
        recognised = partial(self._step, "icons", (), lambda: inspect(self.bgr))
        card_info = recognised() if o.remove_icons else None
        if card_info:
            removed.append(icons.mask(self.bgr, card_info, art.shape[:2], window))
        if removed:
            base += (marks_key, o.remove_stamps, o.remove_icons)
            hole = cv2.dilate(np.maximum.reduce(removed), ln.ellipse(o.px(REMOVE_HALO)))
            holes = holes | hole
            art = self._step("removed", base, lambda: fill(art, hole))

        # 2. Learned lines. Not cached as missing, so a model installed later is used.
        strengths: dict[str, np.ndarray] = {}
        gains: dict[str, float] = {}
        for name, model, gain, compute in (
                ("drawing", "drawing", o.drawing, lambda: ln.drawing_strength(art)),
                ("edges", "edges", o.edges, lambda: ln.edge_strength(art, o.px(EDGE_BLUR)))):
            if gain > 0:
                found_lines = self._step(name, (base, models.available(model)), partial(self._learned, model, compute))
                if found_lines is not None:
                    strengths[name], gains[name] = found_lines, gain
        automatic = 0 if strengths else 100

        # 3. The subject, and the zone with its detail: a little larger, so its outline belongs to it.
        subject = zone = part = None
        h, w = art.shape[:2]
        if o.overflow and o.window is not None:
            part = _pixels(self.window(o), window, (h, w))
        subject_key = (base, sj.available(), o.overflow) if o.find_subject else ()
        if o.find_subject and sj.available():
            subject = self._step("subject", subject_key, lambda: self._subject_on_card(o, holes) if o.window is None else self._subject(fill(self._plain(o), holes), part))
        for m, mask in marked:
            if m.kind == "subject":
                subject = mask if subject is None else subject | mask
            elif m.kind == "background" and subject is not None:
                subject = subject & (1 - mask)
        subject_key += (marks_key,)
        if subject is not None:
            zone = cv2.dilate(subject, ln.ellipse(o.px(RIM)))
        inside = drawn = None
        if part is not None:
            inside = np.zeros((h, w), np.uint8)
            inside[part] = 1
            drawn = inside if subject is None else inside | subject

        # 4. Classic sources.
        areas = flat = None
        gains["ink"] = automatic if o.ink is None else o.ink
        if gains["ink"] > 0:
            strengths["ink"] = self._step("ink", base, lambda: ln.ink_strength(art, o.px(INK_WIDTH)))
        gains["borders"] = automatic if o.borders is None else o.borders
        flat_key = (base, o.colors, o.smoothing, o.min_area, o.small_details)
        if gains["borders"] > 0 or colors:
            areas, flat = self._step("flat", flat_key, lambda: flatten(
                art, o.colors, o.smoothing, o.min_area * o.px(1) ** 2, o.small_details))
        if gains["borders"] > 0:
            strengths["borders"] = self._step("borders", flat_key, lambda: ln.border_strength(areas, flat))

        # 5. Lines per source.
        found = []
        for name, strength in strengths.items():
            key = (base, subject_key, gains[name], o.detail_subject, o.detail_background, o.shortest, o.subject_only)
            if name == "borders":
                key += flat_key

            def one(name: str = name, strength: np.ndarray = strength) -> np.ndarray:
                s = strength * (gains[name] / 100)
                if name != "borders":  # already 1 px wide
                    s = cv2.GaussianBlur(s, (0, 0), 0.8)
                inside = ln.trace(s, ln.SUBJECT, o.detail_subject, o.px(o.shortest / 100))
                if zone is None:
                    return inside
                if o.subject_only:
                    return inside & zone
                return np.where(zone > 0, inside, ln.trace(s, ln.BACKGROUND, o.detail_background, o.px(o.shortest / 100)))
            found.append((key, self._step(f"lines {name}", key, one)))

        # 6. One line map.
        def joined() -> np.ndarray:
            if not found:
                return np.zeros(art.shape[:2], np.uint8)
            lines = ln.close_gaps(ln.join([f for _, f in found], o.px(NEAR), o.px(LEFTOVER)), o.px(o.gap))
            if inside is None:
                return lines
            frame = inside - cv2.erode(inside, np.ones((3, 3), np.uint8), borderValue=0)
            behind = np.zeros_like(frame) if subject is None else subject
            near_frame = cv2.dilate(frame, ln.ellipse(o.px(NEAR))) & (1 - behind)  # the card's own frame line
            edge = cv2.dilate(drawn, ln.ellipse(o.px(RIM / 2)))  # the outline may lie just outside of the mask
            kept = lines & np.where(inside > 0, 1, edge & cv2.dilate(behind, ln.ellipse(o.px(RIM / 2)))) & (1 - near_frame)
            return kept if o.subject_only else kept | (frame & (1 - behind))
        key = (base, subject_key, o.overflow, o.subject_only, tuple(strengths), tuple(k for k, _ in found), o.gap)
        lines = self._step("lines", key, joined)

        # 7. The drawing.
        widths = [o.px(w * o.width / 100) for w in (o.width_outline, o.width_inner, o.width_background)]
        parts = roles(lines, subject, o.px(RIM))
        image = self._step("image", (key, tuple(widths)), lambda: draw(parts, widths))
        if flat is not None:
            areas, flat = _outside_white(areas, flat, drawn)
        calm = partial(self._step, "calm", base, lambda: sh.calm(art))

        def tones(study: bool = False) -> tuple[np.ndarray, np.ndarray]:
            count, area, way = (o.study_tones, o.study_tone_area, o.study_tone_from) if study else (o.tones, o.tone_area, o.tone_from)
            return self._step("study_tones" if study else "tones", (base, count, area, way), lambda: sh.tones(sh.brightness(calm(), way), count, area * o.px(1) ** 2, o.px(1)))

        def planes() -> np.ndarray:
            return self._step("planes", key, lambda: _planes_in(lines, subject, drawn, o.px(1)))

        def light() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            lit_key = (key, flat_key)
            below = self._step("base colours", lit_key, lambda: sh.base(art, areas, flat, planes(), o.px(1)))
            shade = self._step("light", (lit_key, o.light), lambda: sh.light_shadow(sh.brightness(calm()), below[0], o.light, o.px(1)))
            return *below, shade if drawn is None else shade * drawn.astype(np.int8)

        def layout_areas() -> Skeleton:
            by_hand = None if o.window is None or isinstance(o.window, str) else list(o.window)  # where the art is, if it was recognised wrongly
            return self._step("skeleton", (by_hand, o.study_hidden), lambda: skeleton(recognised(), self.bgr.shape[1] / self.bgr.shape[0], by_hand, o.study_hidden))

        joined = plane = toned = None
        toned_key = (o.tones, o.tone_area, o.tone_from) if o.tones_as_colors else ()
        if colors and o.tones_as_colors:
            toned = _outside_white(*tones(), drawn) if o.tones else (areas, sh.grey(flat, o.tone_from))
        if colors and o.join_colors:
            plane = planes()
            source = (toned[1], *toned) if toned else (art, areas, flat)
            joined = self._step("joined", (key, flat_key, toned_key, o.join_colors), lambda: pl.follow(*source, plane, o.join_colors, o.px(1)))
        r = LineartResult(image, art, whole, lines, list(strengths), flat, None, strengths, window, self.layout(), subject, [s.name for s in found_stamps],
                          icons.names(card_info) if card_info else [], areas, parts, widths, joined, toned, drawn, o,
                          partial(self._step, "numbers", (flat_key, toned_key, subject_key, o.window, o.overflow, o.pens_only and o.pens, o.join_colors, key if o.join_colors else ())),
                          tones, light if colors else None, layout_areas, study_window=self.study_window(o), _planes=plane)
        if composition:
            r.study_step = self._composition(o, art, subject, (base, subject_key))
        if colors:
            light_key = (o.light, o.light_base, o.light_look) if o.light_on_colors else ()
            r.colors = self._step("colors", (key, tuple(widths), flat_key, toned_key, o.join_colors, light_key), lambda: r.paint(o.light_on_colors))
        return r
