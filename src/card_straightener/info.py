"""What a flat card image shows: where the art is, border, icons, stamps and the places of the texts, in one record.

    info = inspect(card)
    info.icons["type"].name        # "Fire"; a kind that is not recognised is not there
    json.dumps(info.record())

Every part may be unknown: a card that is not like the known ones gives no guess. The set is not recognised, as
its symbol is too small (lab/icons/README.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

import cv2
import numpy as np

from . import art, bars, borders, fields, icons, rarity, stamps
from .debug import put_text

COLORS = {"art": (0, 200, 0), "structure": (200, 200, 0), "icon": (0, 0, 255), "stamp": (255, 0, 200), "border": (255, 140, 0), "field": (0, 130, 255)}  # BGR, of the drawn places
SIDEWAYS = "printed sideways or at an angle (BREAK, LEGEND): the texts are not located, and the art window may be wrong"
MOVED = 6.0  # px of fields.SIZE; a larger move of the print is checked
FAR = {"stageBasicneo", "stageBasicecard"}  # recognised by the upper left of the card, but the label is at the right
STRUCTURE = ("bar", "kind", "rule")  # icons that are parts of the frame
DRAWN = 600  # px, smallest width of the drawing


@dataclass(frozen=True)
class CardInfo:
    layout: art.CardLayout | None  # None: like no known card
    border: borders.Border | None  # None: no known border, e.g. the art runs to the edge
    icons: dict[str, icons.Icon]  # type, stage, rule, trainer, leader, team, badge, edition, delta, rarity, bar, kind (of a Trainer card, where it is printed beside the name)
    stamps: list[stamps.Stamp]
    era: fields.Era | None = None  # of the design; None: not sure, then there are no fields
    fields: dict[str, fields.Field] = field(default_factory=dict)  # where name, HP, attacks … are printed
    warnings: list[str] = field(default_factory=list)  # what may be wrong or is missing, for people

    def record(self) -> dict[str, Any]:
        """For JSON. Places are shares of the card: x0, y0, x1, y1; None is unknown."""
        def place(i: icons.Icon | stamps.Stamp) -> dict[str, Any]:
            return {"name": i.name, "similarity": round(i.score, 3), "box": [round(v, 4) for v in (i.x, i.y, i.x + i.w, i.y + i.h)]}

        b, a = self.border, self.layout
        return {
            "layout": a and {"kind": a.kind, "similarity": round(a.similarity, 3), "window": a.window and [round(v, 4) for v in a.window]},
            "border": b and {"kind": b.kind, "similarity": round(b.similarity, 3), "width": round(b.width, 4), "closed": b.closed,
                             "color": "#{2:02x}{1:02x}{0:02x}".format(*b.color)},
            "icons": {kind: place(self.icons[kind]) if kind in self.icons else None for kind in icons.ALL},
            "stamps": [place(s) for s in self.stamps],
            "warnings": self.warnings,
            "era": self.era and self.era.name,
            "category": self.era and self.era.category,
            "fields": {n: [round(v, 4) for v in (f.x, f.y, f.x + f.w, f.y + f.h)] for n, f in self.fields.items()},
        }

    def summary(self) -> str:
        """One line for people."""
        parts = [self.layout.kind if self.layout else "unknown layout"]
        parts.append(f"{self.border.kind} border" if self.border else "no known border")
        parts += [f"{kind} {icon.name}" for kind, icon in self.icons.items()]
        parts += [f"stamp {s.name}" for s in self.stamps]
        return ", ".join(parts)


def inspect(card: np.ndarray) -> CardInfo:
    """Everything known about a flat card (BGR), about 0.1 s.

    Flow:
      1. Each part by itself; the era says where the energy type is printed.
      2. The bar of Trainer and Energy cards, which also tells the imitations of the first sets.
      3. The era also says where exactly the found icons are printed, and where the texts are.
    """
    # 1. The parts.
    layout, border, era = art.recognise(card), borders.recognise(card), fields.recognise(card)
    lies = fields.fit(card, era) if era else fields.Fit()
    unmoved = fields.Fit(similarity=lies.similarity)

    def middles(kind: str, name: str) -> list[tuple[float, float]]:
        """Where the middle of an icon is, if the print is moved as `lies` says and if it is not."""
        at = fields.middle(era.name, kind, name) if era else None
        return [f.box((*at, *at))[:2] for f in (lies, unmoved)] if at else []

    found = icons.find(card, era and era.name, {"type": middles("type", ""), "stage": middles("stage", "Basic") + middles("stage", "Stage 1")})
    # On full art there is little to compare, so a large move has to fit to the icons as well, and the row with the name lies where the icon is.
    top = None
    if era and lies.similarity < fields.ALIKE:
        w, h = fields.SIZE
        seen = {kind: (at, ((found[kind].x + found[kind].w / 2) * w, (found[kind].y + found[kind].h / 2) * h)) for kind in ("team", "type", "stage")
                if kind in found and kind + found[kind].name + era.name not in FAR and (at := fields.middle(era.name, kind, found[kind].name))}
        if max(abs(lies.dx), abs(lies.dy)) > MOVED:
            def off_by(f: fields.Fit) -> float:
                return max((max(abs(x * f.scale + f.dx - a), abs(y * f.scale + f.dy - b)) for (x, y), (a, b) in seen.values()), default=0.0)

            best = min((unmoved, lies), key=off_by)  # without any icon: not moved
            # One icon alone does not tell a shift from another scale.
            lies = best if len(seen) < 2 or off_by(best) <= MOVED else fields.fit_to(card, era, list(seen.values()))
        for place, at in [seen[kind] for kind in ("type", "stage") if kind in seen][:1]:
            off = at[1] - (place[1] * lies.scale + lies.dy)
            top = replace(lies, dy=lies.dy + off) if MOVED / 2 < abs(off) < fields.SHIFT else None
    if era is None:
        return CardInfo(layout, border, found, stamps.find(card))

    if era.category == "Sideways":
        # The stage is compared at a place where these cards have something else.
        return CardInfo(layout, border, {k: i for k, i in found.items() if k != "stage" or i.name == "BREAK"}, stamps.find(card), era, warnings=[SIDEWAYS])

    # 2. The bar, and the kind beside the name.
    prints = "gym" if era.name == "base" and "leader" in found else era.name
    if era.category in ("Trainer", "Energy") and (bar := bars.find(card, era.name, era.category)):
        found["bar"], design = bar
        if kind_ := bars.beside(card, *bar):
            found["kind"] = kind_
        if era.category == "Trainer":
            found.pop("type", None)  # has none; the letters of a kind in the bar can look like one
        if design == "Trainer evolutions":  # XY Evolutions and the Gym Badge promos: nearly the frame of Base Set on a card of this era
            prints = "evolutions"
            lies = fields.fit(card, replace(era, name="base"))
            # No known layout has this window: the nearest one begins at the bar, above the name.
            x, y, w, h = lies.box(fields.EVOLUTIONS_ART)
            if layout:
                layout = replace(layout, window=None if lies.similarity < fields.ALIKE else art.refine(card, (x, y, x + w, y + h)))

    # 3. The places.
    for kind, icon in found.items():
        if place := fields.icon_place(prints, kind, icon.name):
            x, y, w, h = (top if top and kind in ("type", "stage") else lies).box(place)
            if kind == "team" and (at := fields.middle(prints, kind, icon.name)):  # follows where it was found
                dx, dy = lies.box((*at, *at))[:2]
                x, y = x + icon.x + icon.w / 2 - dx, y + icon.y + icon.h / 2 - dy
            found[kind] = replace(icon, x=x, y=y, w=w, h=h)
    full = lies.similarity < fields.ALIKE if layout is None else layout.window is None or layout.window[3] > 0.7
    basic = found["stage"].name == "Basic" if "stage" in found else None
    texts = fields.find(card, prints, era.category, basic, full, lies, top)
    if "kind" in found and "name" in texts and (n := texts["name"]).x < (left := found["kind"].x) < n.x + n.w:
        texts["name"] = replace(n, w=left - n.x)
    # Full art has no line about the species, and where a rule box is there is no lore.
    without = ({"species"} if full or "rule" in found else set()) | ({"lore"} if "rule" in found else set())
    if "stage" in texts and "stage" in found:  # this label is plain text
        f = texts.pop("stage")
        found["stage"] = replace(found["stage"], x=f.x, y=f.y, w=f.w, h=f.h)
    # Printed there, but not recognised, such as two types in one. The stage only where all of them have one place.
    for kind in ("type", "stage"):
        basic_, evolved = (fields.icon_place(prints, kind, n) for n in ("Basic", "Stage 1"))
        if era.category == "Pokemon" and kind not in found and basic_ and basic_ == evolved:
            texts[kind] = fields.Field(kind, *(top or lies).box(basic_))
    # Printed right after the number, whose place holds both.
    if symbol := rarity.find(card, replace(era, name=prints) if era.category == "Trainer" else era, lies):
        if symbol.name:
            found["rarity"] = symbol
        else:
            texts["rarity"] = fields.Field("rarity", symbol.x, symbol.y, symbol.w, symbol.h)
        n = texts.get("number")
        if n and n.x < symbol.x < n.x + n.w:
            texts["number"] = replace(n, w=symbol.x - n.x)
    return CardInfo(layout, border, found, stamps.find(card), era, {n: f for n, f in texts.items() if n not in without})


def draw(card: np.ndarray, info: CardInfo) -> np.ndarray:
    """The card with all found places and their names on it."""
    f = max(1.0, DRAWN / card.shape[1])
    out = cv2.resize(card, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC) if f > 1 else card.copy()
    h, w = out.shape[:2]
    line, scale = max(1, w // 300), w / 1300
    size = round(24 * scale)  # px, height of the letters

    def box(x0: float, y0: float, x1: float, y1: float, color: tuple[int, int, int], text: str) -> None:
        a, b = (round(x0 * w), round(y0 * h)), (round(x1 * w) - 1, round(y1 * h) - 1)
        cv2.rectangle(out, a, b, color, line)
        # Below the box, or above it at the lower edge of the card.
        y = b[1] + size + line if b[1] + 2 * size < h else a[1] - size // 2
        put_text(out, text, (max(2, min(a[0], w - round(0.8 * size * len(text)) - 4)), y), scale=scale, thickness=line)

    if info.layout and info.layout.window:
        box(*info.layout.window, COLORS["art"], "art")
    if info.border:
        d = info.border.width
        box(d, d * w / h, 1 - d, 1 - d * w / h, COLORS["border"], f"{info.border.kind} border")
    for f_ in info.fields.values():
        box(f_.x, f_.y, f_.x + f_.w, f_.y + f_.h, COLORS["field"], f_.name)
    for kind, icon in info.icons.items():
        box(icon.x, icon.y, icon.x + icon.w, icon.y + icon.h, COLORS["structure" if kind in STRUCTURE else "icon"], icon.name)
    for i, text in enumerate(info.warnings):
        put_text(out, "warning: " + text.split(":")[0], (4, (i + 1) * round(1.6 * size)), scale=scale, thickness=line)
    for s in info.stamps:
        box(s.x, s.y, s.x + s.w, s.y + s.h, COLORS["stamp"], s.name)
    return out
