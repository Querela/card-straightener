"""Which of several finished outlines of a card is the right one? (`Options.check`, plan 59)

The edge search, the learned card finder and the known designs can each give an outline, and each is now and then
wrong. Under the right outline a card looks like one of the known designs (`prints.similarity`), under a wrong one all
lines are off. So the outlines are compared, and the normal one only gives way to one that is clearly more similar. This
also holds for custom cards: if they look like no known design, all outlines are about equally unlike them, and the
normal one stays; if they imitate one, it helps them as well.

`pipeline.finish` makes the outlines, one after the other and only as long as needed; here is what decides.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

from .steps import CheckRecord, Tried

CLEAR = 0.55  # similarity from which the normal outline is right without a look at others
LEAST = 0.30  # similarity that another outline needs …
GAIN = 0.05  # … and how much more similar than the normal one it has to be
LINES = "cut (lines)"  # an outline from any three lines (cutoff.py): it has to be that much more similar than all others

T = TypeVar("T")


def best_outline(first: T, others: Iterable[tuple[str, T]], finished: Callable[[T], T], similarity: Callable[[T], float],
                 record: CheckRecord) -> T:
    """`first` (the normal outline), or the one of `others` that looks clearly more like a known design. What was compared
    goes into `record`, with the reason if the normal outline stays.

    `others`: name and outline, only refined, each made when it is asked for; `finished` does the slow rest (bend and
    border snap), so it runs for the best one only, and for the next if that made the best one less similar.

    Flow:
      1. A normal outline that is clearly like a known design needs no check.
      2. The others, as they come, until one is clearly like a design.
      3. The best of them is finished and compared with the normal one. One from any three lines (`LINES`) only counts if
         it is clearly more similar than all others.
    """
    # 1.
    before = similarity(first)
    record.tried = [Tried("normal", first, before)]
    if before >= CLEAR:
        record.reason = "the normal outline is clearly like a known design"
        return first

    # 2.
    for name, other in others:
        record.tried.append(Tried(name, other, similarity(other)))
        if record.tried[-1].similarity >= CLEAR:
            break
    if len(record.tried) == 1:
        record.reason = "no other outline to compare"
        return first

    # 3.
    surest = max(t.similarity for t in record.tried if t.name != LINES)
    rivals = [t for t in record.tried[1:] if t.name != LINES or t.similarity >= surest + GAIN]
    done: set[str] = set()
    while rivals and (best := max(rivals, key=lambda t: t.similarity)).name not in done and best.similarity > before:
        best.outline = finished(best.outline)
        best.similarity = similarity(best.outline)
        done.add(best.name)
    if not rivals:
        record.reason = "no other outline is clearly more similar"
    elif best.similarity < LEAST:
        record.reason = "like no known design"
    elif best.similarity < before + GAIN:
        record.reason = "no other outline is clearly more similar"
    else:
        record.chosen = record.tried.index(best)
        return best.outline
    return first


__all__ = ["best_outline", "CLEAR", "LEAST", "GAIN"]
