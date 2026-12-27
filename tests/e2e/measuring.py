"""The checks of the measuring tools that are the same in every app with a flat card (print bleed, line art, card info)."""

from __future__ import annotations

import json
import re

PANEL = ".measure-panel"
RULER = '[data-action="measure-panel-toggle"]'
CLIPBOARD = ["clipboard-read", "clipboard-write"]  # permissions that the page needs


def at(page, app: str, x: float, y: float, sheet: int = 0) -> tuple[float, float]:
    """Where a px of the card is on the page."""
    p = page.evaluate(f"([x, y, i]) => {{ const v = {app}.measuring.state.sheets[i].view, r = document.querySelector('[data-role=\"canvas\"]').getBoundingClientRect();"
                      " return [r.left + v.tx + x * v.scale, r.top + v.ty + y * v.scale]; }", [x, y, sheet])
    return p[0], p[1]


def state(page, app: str) -> dict:
    return page.evaluate(f"() => {app}.measuring.state")


def pixels(page) -> str:
    return page.evaluate("() => document.querySelector('[data-role=\"canvas\"]').toDataURL()")


def overlaps(page, a: str, b: str) -> bool:
    p, q = page.locator(a).bounding_box(), page.locator(b).bounding_box()
    return bool(p and q and p["x"] < q["x"] + q["width"] and q["x"] < p["x"] + p["width"] and p["y"] < q["y"] + q["height"] and q["y"] < p["y"] + p["height"])


def check_measuring(page, check, app: str, size: tuple[int, int], untouched: str) -> None:
    """With a card open and shown. app: JS of the object with `measuring`; size: of the card in px; untouched: JS of what
    clicks do in the app when they do not measure, which has to stay the same."""
    w, h = size
    readout = lambda: page.locator(f'{PANEL} [data-role="readout"]').inner_text().replace("\xa0", " ")  # noqa: E731
    status = lambda: page.locator('[data-role="status"]').inner_text()  # noqa: E731
    points = lambda: [(p["x"], p["y"]) for p in state(page, app)["points"]]  # noqa: E731
    clipboard = lambda: page.evaluate("() => navigator.clipboard.readText()")  # noqa: E731
    away = lambda: page.mouse.move(700, 5)  # noqa: E731  the toolbar
    near = lambda a, b, tol=1.0: abs(a - b) <= tol * max(1, 1 / state(page, app)["sheets"][0]["view"]["scale"])  # noqa: E731  about one px of the screen
    before = page.evaluate(untouched)

    # the panel
    hidden = page.locator(PANEL).is_hidden()
    page.click(RULER)
    shown = page.locator(PANEL).is_visible() and page.get_attribute(RULER, "aria-pressed") == "true"
    page.click(RULER)
    check("measuring: the ruler shows and hides the panel", hidden and shown and page.locator(PANEL).is_hidden())
    page.keyboard.press("m")
    check("measuring: M shows the panel and starts measuring", page.locator(PANEL).is_visible() and state(page, app)["on"] and "Click the first point" in status(), status())
    check("measuring: the panel is clear of the minimap and the toolbar", not overlaps(page, PANEL, ".minimap") and not overlaps(page, PANEL, ".toolbar"))

    # a distance, in px and mm
    a, b = at(page, app, 0.3 * w, 0.4 * h), at(page, app, 0.6 * w, 0.4 * h)
    page.mouse.move(*a)
    x, y = map(float, re.match(r"x (\S+) · y (\S+) · .+ (?:left|right|top|bottom) [−+]\S+ px = [−+]\S+ mm$", readout()).groups())
    check("measuring: the readout has the place and the distance to the edge", near(x, 0.3 * w) and near(y, 0.4 * h), readout())
    page.mouse.click(*a)
    page.mouse.click(*b)
    away()
    px, mm = map(float, re.match(r"A→B (\S+) px = (\S+) mm", readout()).groups())
    check("measuring: a distance in px and mm", near(px, 0.3 * w, 2) and abs(mm - px * 63 / w) < 0.06, readout())
    page.click(f'{PANEL} [data-combo="copy"] [data-role="main"]')
    page.wait_for_selector(".toast >> text=Copied")
    check("measuring: Copy has the text", f"distance {px:.1f} px = {mm:.1f} mm" in clipboard(), clipboard())
    page.click(f'{PANEL} [data-combo="copy"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="copy"] [data-value="json"]')
    page.wait_for_function("() => navigator.clipboard.readText().then((t) => t.startsWith('[['))")
    check("measuring: and the points as JSON", len(json.loads(clipboard())) == 2, clipboard())
    check("measuring: clicks did nothing else", page.evaluate(untouched) == before, str(page.evaluate(untouched)))

    # a polygon: Shift, right click, dragging
    page.click(f'{PANEL} [data-combo="measure"] [data-role="toggle"]')
    page.click('.combo-button__menu[data-combo="measure"] [data-value="polygon"]')
    for p in ((0.3, 0.4), (0.6, 0.4), (0.6, 0.6)):
        page.mouse.click(*at(page, app, p[0] * w, p[1] * h))
    away()
    check("measuring: a polygon has perimeter and area in mm²", re.search(r"perimeter .+ mm · area .+ px² = .+ mm²", readout()) is not None, readout())
    page.keyboard.down("Shift")
    page.mouse.click(*at(page, app, 0.35 * w, 0.62 * h))
    page.keyboard.up("Shift")
    check("measuring: Shift keeps it horizontal", len(points()) == 4 and points()[3][1] == points()[2][1], str(points()))
    c, left = at(page, app, 0.5 * w, 0.5 * h), state(page, app)["sheets"][0]["view"]["tx"]
    for button in ("left", "right"):
        page.mouse.move(*c)
        page.mouse.down(button=button)
        page.mouse.move(c[0] + 40, c[1], steps=4)
        page.mouse.up(button=button)
    check("measuring: a drag moves the picture and sets no point", len(points()) == 4 and abs(state(page, app)["sheets"][0]["view"]["tx"] - left - 80) < 1, str(points()))
    page.mouse.click(*at(page, app, 0.5 * w, 0.5 * h), button="right")
    check("measuring: a right click removes the last point", len(points()) == 3)
    page.keyboard.press("Backspace")
    check("measuring: Backspace too", len(points()) == 2)
    page.keyboard.press("Escape")
    cleared = (points(), state(page, app)["on"])
    page.keyboard.press("Escape")
    check("measuring: Esc clears, then ends", cleared == ([], True) and not state(page, app)["on"] and page.evaluate(untouched) == before, str(cleared))
    page.keyboard.press("f")

    # grid, crosshair, magnifier, C
    plain = pixels(page)
    page.keyboard.press("g")
    grid = pixels(page)
    check("measuring: G draws a grid", grid != plain and state(page, app)["grid"] == "auto")
    for _ in range(7):
        page.keyboard.press("g")
    away()
    check("measuring: and goes around to off", state(page, app)["grid"] == "off" and pixels(page) == plain)
    spot = at(page, app, 0.25 * w, 0.5 * h)
    page.mouse.move(*spot)
    page.keyboard.press("z")
    seen = page.locator(".loupe--visible").count()
    page.keyboard.press("z")
    check("measuring: Z shows the magnifier at the mouse", seen == 1 and page.locator(".loupe--visible").count() == 0, str(seen))
    page.keyboard.press("m")
    page.mouse.move(*spot)
    without = pixels(page)
    page.keyboard.press("x")
    check("measuring: X shows the crosshair", pixels(page) != without)
    page.keyboard.press("x")
    page.keyboard.press("c")
    page.wait_for_function("() => navigator.clipboard.readText().then((t) => !t.startsWith('[['))")
    got = re.search(r"\((\S+), (\S+)\) \S+ [−+]\S+ px = ", clipboard())
    check("measuring: C copies the position under the pointer", bool(got) and near(float(got[1]), 0.25 * w) and near(float(got[2]), 0.5 * h), clipboard())

    # hidden, it is over
    page.click(RULER)
    check("measuring: hiding the panel ends it", page.locator(PANEL).is_hidden() and not state(page, app)["on"])
    page.wait_for_function("() => !document.querySelector('.toast')", timeout=15000)  # they would cover what comes next


def check_lines(page, check, panel: str) -> None:
    """The lines of a wrapped floating panel start below its first button, with buttons of one height and even gaps."""
    lines = page.evaluate("""(sel) => {
        const seen = [...document.querySelector(sel).children].filter((e) => !e.matches('[data-role="grip"]') && e.getClientRects().length);
        const boxes = seen.filter((e) => e.matches('button, .combo-button')).map((e) => e.getBoundingClientRect());
        const lines = Object.groupBy(boxes, (b) => Math.round(b.top)), tops = Object.keys(lines).map(Number);
        const text = seen.find((e) => e.matches('output'));
        return {starts: [...Object.values(lines).map((l) => Math.round(l[0].left)), ...(text ? [Math.round(text.getBoundingClientRect().left)] : [])],
          heights: [...new Set(boxes.map((b) => Math.round(b.height)))], gaps: tops.slice(1).map((t, i) => t - tops[i] - Math.round(boxes[0].height))}; }""", panel)
    check(f"phone: the lines of {panel} are aligned, with even gaps",
          len(lines["starts"]) > 1 and len(set(lines["starts"])) == 1 and len(lines["heights"]) == 1 and len(set(lines["gaps"])) == 1, str(lines))


def check_phone(page, check, app: str, size: tuple[int, int], others: tuple[str, ...] = ()) -> None:
    """On a touch screen, with a card open: the panel fits, taps measure, and its buttons stand in for the right click and Esc."""
    page.locator(RULER).scroll_into_view_if_needed()
    page.tap(RULER)
    page.wait_for_selector(PANEL)
    check("phone: the measuring panel is clear of the minimap and the toolbar", not any(overlaps(page, PANEL, o) for o in (".minimap", ".toolbar", *others)), str(page.locator(PANEL).bounding_box()))
    page.tap(f'{PANEL} [data-combo="measure"] [data-role="main"]')
    page.wait_for_function(f"() => {app}.measuring.state.on")
    for x in (0.4, 0.7):
        page.touchscreen.tap(*at(page, app, x * size[0], 0.6 * size[1]))
        page.wait_for_timeout(50)
    text = page.locator(f'{PANEL} [data-role="readout"]').inner_text().replace("\xa0", " ")
    check("phone: taps measure", len(state(page, app)["points"]) == 2 and text.startswith("A→B"), text)
    check_lines(page, check, PANEL)
    page.tap(f'{PANEL} [data-action="measure-remove-last"]')
    page.tap(f'{PANEL} [data-action="measure-clear"]')
    page.wait_for_function(f"() => !{app}.measuring.state.points.length")
    check("phone: with points set the panel stays clear, too", not any(overlaps(page, PANEL, o) for o in (".minimap", ".toolbar", *others)))
