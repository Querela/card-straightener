"""The settings of the line art and their presets.

Lengths are px at a working size of `REFERENCE` px (long side); other sizes scale them, so a small
preview looks like the full picture.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any

from ..skeleton import HIDEABLE
from .pens import Pen, pens_from_json

REFERENCE = 1024
WHOLE = (0.0, 0.0, 1.0, 1.0)  # window: the full card

MARKS = ("subject", "background", "remove")
MARK_SIZES = ("auto", "small", "medium", "large")


@dataclass(frozen=True)
class Mark:
    """A point on an object (shares of the card) and what the object is: part of the subject (a
    cameo), part of the background, or something to remove (a stamp). Needs the model `click`."""
    kind: str
    x: float
    y: float
    size: str = "auto"  # a point can mean the eye, the head or the whole figure

    def __post_init__(self) -> None:
        if self.kind not in MARKS or self.size not in MARK_SIZES:
            raise ValueError(f"a mark is one of {', '.join(MARKS)}, its size one of {', '.join(MARK_SIZES)}")
        if not (0 <= self.x <= 1 and 0 <= self.y <= 1):
            raise ValueError("a mark must be between 0 and 1")


@dataclass(frozen=True)
class LineartOptions:
    size: int = REFERENCE  # long side of the working picture; the drawing is twice as large
    window: tuple[float, float, float, float] | str | None = None  # the part of the card to draw. None: all of it; "art": the art window of its layout; or x0, y0, x1, y1 as shares of the card
    subject_only: bool = False  # leave the background out
    upscale: bool | None = None  # enlarge with the model `upscale`; None = automatic: only small scans
    overflow: bool = False  # draw the subject also where it leaves the art window; the background ends at the window
    text_fill: float = 100  # percent: how much printed text gives way to the colours around it, 0 = keep it
    artwork_text: bool = False  # also fill lettering that belongs to the artwork

    find_subject: bool = True  # tell the subject from the background (needs a model)
    remove_stamps: bool = False  # the stamps that `stamps.py` knows: set logos on promos, the anniversary Pikachu, Pokémon League, Prerelease …
    remove_icons: bool = False  # icons and labels that `info.py` finds: stage, energy types, costs, weakness, rule box, set
    marks: tuple[Mark, ...] = ()  # corrections by hand, applied in order

    # What is drawn: 0 = only the clearest lines, 50 = balanced, 100 = nearly all.
    detail_subject: float = 50
    detail_background: float = 50

    # Line sources in percent, 0 = off. None = automatic: 100 only if no learned source is there.
    edges: float = 100  # learned edges (TEED)
    drawing: float = 0  # lines as an illustrator would draw them (model `drawing`), joined with the edges
    ink: float | None = None  # dark lines drawn by the artist
    borders: float | None = None  # borders between the flat colours

    shortest: float = 100  # percent of the shortest line that belongs to the detail
    gap: int = 6  # ends closer than this to another line are joined to it, 0 = off

    # Flat colours.
    colors: int = 14
    smoothing: int = 4  # rounds of the bilateral filter
    min_area: int = 800  # px; smaller areas join a neighbour
    small_details: float = 50  # 0: only the size counts; more: small areas stay if they stand out (eyes, mouths)
    join_colors: float = 0  # percent: under the lines and for colour by numbers, similar colours within what the lines enclose join; 0: the flat colours as they are

    # Shading. Nothing of it changes the drawing unless a switch below says so.
    tones: int = 4  # greys of the picture `tones`, 0 = continuous: black and white
    tone_area: int = 1600  # px; smaller areas join a neighbour
    tone_from: str = "lightness"  # one of `GREYS`: what makes a colour a light or a dark grey
    study_tones: int = 4  # the same three for the picture in the mode Analysis, so that trying things there changes no drawing
    study_tone_area: int = 1600
    study_tone_from: str = "lightness"
    study_names: bool = True  # names on the areas of the picture `layout`, also of that mode
    study_hidden: tuple[str, ...] = ()  # kinds of areas (`skeleton.HIDEABLE`) that `layout` leaves out
    study_planes: int = 4  # the composition, also of that mode: planes from far to near
    study_plane_depth: float = 60  # percent: what sorts them, 100 = only the depth map (model `depth`), 0 = only the darkness
    study_plane_simplify: float = 50  # percent: how calm their borders are
    study_plane_area: float = 2  # percent of the picture; smaller areas join a neighbour
    study_plane_subject: bool = True  # the subject is the nearest plane, on its own
    study_shape_from: str = "planes"  # basic shapes from the "planes", or more parts from what the "lines" enclose
    study_shape_polygons: bool = False  # also shapes with up to 7 corners
    study_shape_area: float = 1.5  # percent of the picture; smaller areas get no shape
    study_lines: int = 8  # main lines at most
    study_line_smooth: float = 50  # percent
    study_line_length: float = 8  # percent of the long side; shorter lines are left out
    tones_as_colors: bool = False  # the greys take the place of the flat colours, under the lines and for colour by numbers
    light: float = 60  # percent: how easily something counts as lighter or darker than its own colour
    light_base: str = "lines"  # the colours below light and shadow. "lines": with the shading joined within what the lines enclose; "colors": the flat colours as they are
    light_look: str = "areas"  # "areas": lighter and darker areas; "hints": dots for light, hatching for shadow
    light_on_colors: bool = False  # show light and shadow under the lines of the coloured picture
    light_on_numbers: bool = False  # and as hints on the page of colour by numbers

    # Colour by numbers.
    painted: bool = False  # the areas in the colour to paint them with, as a preview
    numbered: bool = True  # numbers in the areas and in the legend
    color_names: bool = False  # names beside the numbers in the legend; with `pens` their codes
    pens: tuple[Pen, ...] = ()  # the legend names the closest of these
    pens_only: bool = False  # paint only with the colours of `pens`
    compare_pens: bool = True  # the legend shows the card's colour beside the pen's
    poor_match: float = 9  # CIEDE2000 difference from which a pen is no good match

    # Line widths.
    width: float = 100  # percent, for all three
    width_outline: float = 5  # around the subject
    width_inner: float = 3
    width_background: float = 2

    def __post_init__(self) -> None:
        """ValueError for a setting that cannot work (they also come from the CLI and the page)."""
        for name, (low, high) in LIMITS.items():
            value = getattr(self, name)
            if value is not None and not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        if 1 in (self.tones, self.study_tones):
            raise ValueError("tones must be 0 (continuous) or 2 and more")
        for name, choices in CHOICES.items():
            if getattr(self, name) not in choices:
                raise ValueError(f"{name} must be one of {', '.join(choices)}")
        if wrong := set(self.study_hidden) - set(HIDEABLE):
            raise ValueError(f"study_hidden: unknown {', '.join(sorted(wrong))}")
        if isinstance(self.window, str) and self.window != "art":
            raise ValueError('window must be "art" or x0, y0, x1, y1')
        x0, y0, x1, y1 = WHOLE if self.window is None or isinstance(self.window, str) else self.window
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise ValueError("window must be x0, y0, x1, y1 between 0 and 1")

    def px(self, length: float) -> float:
        """A length in px at the working size."""
        return length * self.size / REFERENCE


LIMITS: dict[str, tuple[float, float]] = {
    "size": (256, 2048), "text_fill": (0, 100), "detail_subject": (0, 100), "detail_background": (0, 100),
    "edges": (0, 200), "drawing": (0, 200), "ink": (0, 200), "borders": (0, 200), "shortest": (0, 400), "gap": (0, 40),
    "colors": (2, 40), "smoothing": (0, 10), "min_area": (0, 20000), "small_details": (0, 100),
    "tones": (0, 8), "tone_area": (0, 20000), "study_tones": (0, 8), "study_tone_area": (0, 20000), "light": (0, 100),
    "study_planes": (2, 6), "study_plane_depth": (0, 100), "study_plane_simplify": (0, 100), "study_plane_area": (0, 20), "study_shape_area": (0.2, 20),
    "study_lines": (1, 40), "study_line_smooth": (0, 100), "study_line_length": (1, 50),
    "join_colors": (0, 100), "poor_match": (1, 50),
    "width": (20, 400), "width_outline": (1, 30), "width_inner": (1, 30), "width_background": (1, 30),
}

GREYS = ("lightness", "strong", "red", "green", "blue")  # see `shading.brightness`
CHOICES: dict[str, tuple[str, ...]] = {"tone_from": GREYS, "study_tone_from": GREYS, "light_base": ("lines", "colors"), "light_look": ("areas", "hints"), "study_shape_from": ("planes", "lines")}

PRESETS: dict[str, dict[str, float]] = {
    "simple": {"detail_subject": 0, "detail_background": 0, "colors": 8, "min_area": 2400},
    "balanced": {},
    "detailed": {"detail_subject": 100, "detail_background": 100, "colors": 22, "min_area": 300},
}


def preset(name: str, **changes) -> LineartOptions:
    """The preset with single settings changed; a change to None keeps the preset's value."""
    known = {f.name for f in fields(LineartOptions)}
    if unknown := set(changes) - known:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    given = {k: v for k, v in changes.items() if v is not None}
    return replace(LineartOptions(), **{**PRESETS[name], **given})


def from_json(data: dict[str, Any]) -> LineartOptions:
    """The settings as the page sends them: only those that differ from the defaults, a mark as an
    object. ValueError for anything that is not a setting or not of its type."""
    if not isinstance(data, dict):
        raise ValueError("the settings must be an object")
    default = asdict(LineartOptions())
    out: dict[str, Any] = {}
    for name, value in data.items():
        if name not in default:
            raise ValueError(f"unknown setting: {name}")
        try:
            if name == "marks":
                value = tuple(Mark(str(m["kind"]), float(m["x"]), float(m["y"]), str(m.get("size", "auto"))) for m in value)
            elif name == "study_hidden":
                if not isinstance(value, (list, tuple)):  # a text would fall into its letters
                    raise ValueError("expected a list")
                value = tuple(str(kind) for kind in value)
            elif name == "pens":
                value = pens_from_json(value)
            elif name == "window":
                if value is not None and value != "art":
                    x0, y0, x1, y1 = value
                    value = (float(x0), float(y0), float(x1), float(y1))
            elif isinstance(default[name], bool) or name == "upscale":
                if not isinstance(value, bool) and not (value is None and name == "upscale"):
                    raise ValueError("expected true or false")
            elif isinstance(default[name], str):
                value = str(value)
            elif value is not None or default[name] is not None:
                value = int(value) if isinstance(default[name], int) else float(value)
        except (TypeError, KeyError, AttributeError, OverflowError, ValueError) as exc:
            raise ValueError(f"{name}: {exc}") from None
        out[name] = value
    return LineartOptions(**out)
