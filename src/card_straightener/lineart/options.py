"""The settings of the line art and their presets.

Lengths are px at a working size of `REFERENCE` px (long side); other sizes scale them, so a small
preview looks like the full picture.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any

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
    remove_stamps: bool = False  # the stamps that `stamps.py` knows: set logos on promos, the anniversary Pikachu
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
    "join_colors": (0, 100), "poor_match": (1, 50),
    "width": (20, 400), "width_outline": (1, 30), "width_inner": (1, 30), "width_background": (1, 30),
}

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
