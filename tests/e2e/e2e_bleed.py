"""End-to-end check of the print bleed page (src/web/bleed.html, on a static server) in headless Chromium.

Not part of the pytest suite (needs a browser and an example scan). Checks: opening a card, the
bleed size per resolution and unit, per-side bleed, the compare view, the saved file (size and dpi),
that the page's result equals the Python implementation for the same settings, and what every app has:
moving and zooming with the minimap, undo, keys, help, measuring, the app switcher, and the explanations by touch.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_bleed.py [--synthetic | --image examples/SM8_EN_149.png] [--shots DIR]
              E2E_WEB_ROOT=dist/web uv run --group e2e tests/e2e/e2e_bleed.py   # the build (npm run build)
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from measuring import CLIPBOARD, at, check_measuring, check_phone, state
from page_clock import follow_page
from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import StaticServer

from card_straightener.bleed import BleedOptions, add_bleed
from card_straightener.imageio import load_image

ROOT = Path(__file__).resolve().parents[2]

NOT_HERE = ("/about.json", "/api/ping", "/offline.json", "/palettes.json")  # the pages ask for them; a static copy of the source has none

results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def wait_result(page) -> dict:
    page.wait_for_function("() => window.CS.bleedApp.settled && window.CS.bleedApp.result", timeout=20000)
    return page.evaluate("() => { const r = window.CS.bleedApp.result; "
                         "return {w: r.image.width, h: r.image.height, pad: r.pad, dpi: r.dpi, method: r.method}; }")


def choose(page, combo: str, value: str) -> None:
    """Pick an entry of a ▾ list."""
    page.locator(f'.combo-button[data-combo="{combo}"] [data-role="toggle"]').click()
    page.locator(f'.combo-button__menu[data-combo="{combo}"] [data-value="{value}"]').click()


def set_field(page, name: str, value: str) -> None:
    el = page.locator(f'[name="{name}"]')
    if name == "method":
        choose(page, "fill", value)
    elif el.evaluate("e => e.tagName") == "SELECT":
        el.select_option(value)
    else:
        el.fill(value)
        el.dispatch_event("change")
    page.wait_for_function("() => window.CS.bleedApp.settled", timeout=20000)


def common(page, args) -> None:
    """What every app has. Starts with a card open and its result shown."""
    view = lambda: page.evaluate("() => ({...CS.bleedApp.stage.view, fitted: CS.bleedApp.stage.fitted})")  # noqa: E731
    box = page.locator('[data-role="stage"]').bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    # moving and zooming
    fit = view()
    page.mouse.move(x, y)
    page.mouse.wheel(0, -300)
    page.wait_for_function("(s) => CS.bleedApp.stage.view.scale > s", arg=fit["scale"])
    zoomed = view()
    page.mouse.down()
    page.mouse.move(x + 60, y + 40, steps=4)
    page.mouse.up()
    moved = view()
    check("wheel zooms, drag moves", not zoomed["fitted"] and abs(moved["left"] - zoomed["left"] - 60) < 1 and abs(moved["top"] - zoomed["top"] - 40) < 1, f"{fit} {moved}")
    # another bleed: the card itself stays in its place
    corner = "() => { const { view } = CS.bleedApp.stage, p = CS.bleedApp.result.pad; return [view.left + p[3] * view.scale, view.top + p[0] * view.scale]; }"
    before = page.evaluate(corner)
    set_field(page, "all", "5")
    wait_result(page)
    after = page.evaluate(corner)
    check("another bleed does not move the card", max(abs(a - b) for a, b in zip(before, after)) < 0.5, f"{before} {after}")
    check("the minimap shows", page.locator(".minimap--hidden").count() == 0)
    page.keyboard.press("Escape")
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("f")
    page.wait_for_function("() => CS.bleedApp.stage.fitted")

    # undo and redo, with icons in the list
    set_field(page, "method", "smear")
    wait_result(page)
    page.keyboard.press("Control+z")
    page.wait_for_function("() => CS.bleedApp.settings.method !== 'smear'")
    page.keyboard.press("Control+y")
    page.wait_for_function("() => CS.bleedApp.settings.method === 'smear'")
    page.locator('[data-history="undo"] [data-role="toggle"]').click()
    first = page.locator('.combo-button__menu:not([hidden]) .combo-button__option').first
    check("undo and redo; the list names the steps with icons", "fill: smear" in first.inner_text() and first.locator("svg").count() == 1, first.inner_text())
    page.keyboard.press("Escape")
    page.locator('[data-reset="method"]').click()
    page.wait_for_function("() => CS.bleedApp.settings.method === 'auto'")
    page.wait_for_selector('[data-reset="method"]', state="hidden", timeout=5000)
    check("the arrow brings the default back and hides", True)
    wait_result(page)

    # guides: one off, all off with the key, back
    choose(page, "guides", "safe")
    one = page.evaluate("() => CS.bleedApp.guides")
    page.keyboard.press("l")
    none = page.evaluate("() => CS.bleedApp.guides")
    page.keyboard.press("l")
    check("guides on their own and with the key", (one, none, page.evaluate("() => CS.bleedApp.guides")) == (["cut"], [], ["cut"]), f"{one} {none}")
    choose(page, "guides", "safe")

    # saving from the compare view after a change: the file has the settings of now
    page.keyboard.press("v")
    page.wait_for_selector(".bleed-compare__tile")
    set_field(page, "all", "7")
    with page.expect_download() as dl:
        page.keyboard.press("Control+s")
    size = Image.open(dl.value.path()).size
    check("Ctrl+S in the compare view saves the current settings", size == (74, 98), str(size))
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("v")
    wait_result(page)

    # key hints, help, side panel
    page.keyboard.press("+")  # Fit has a key cap only when there is something to fit
    page.wait_for_function("() => !CS.bleedApp.stage.fitted")
    page.wait_for_selector(".minimap__fit:not([disabled])", timeout=5000)
    page.keyboard.press("Alt")
    page.wait_for_selector(".key-hints:not([hidden])")
    caps = page.locator(".key-hints").inner_text()
    check("Alt shows the keys", all(k in caps for k in ("Ctrl+O", "Ctrl+S", "V", "L", "F", "P", "?")), caps.replace("\n", " "))
    page.keyboard.press("Escape")
    page.keyboard.press("?")
    page.wait_for_selector("dialog[open]")
    check("help opens, with the icons of the menus", page.locator("dialog[open] .menu-icon").count() == 11)
    if args.shots:
        page.screenshot(path=str(args.shots / "bleed-help.png"))
    page.keyboard.press("Escape")
    page.keyboard.press("p")
    check("P folds the side panel", page.locator('[name="unit"]').is_hidden())
    page.keyboard.press("p")

    # the other apps
    page.locator(".app-switcher__button").click()
    links = page.locator('.combo-button__menu[data-combo="apps"] a')
    check("the app switcher lists the apps, the library and the home screen, this one marked", links.count() == 6 and page.locator('[aria-current="page"]').inner_text().startswith("Print bleed"))
    if args.shots:
        page.screenshot(path=str(args.shots / "bleed-apps.png"))
    links.nth(2).click()
    page.wait_for_url("**/lineart.html")
    page.wait_for_function("() => !!(window.CS && CS.lineart)")
    page.locator(".app-switcher__button").click()
    page.locator('.combo-button__menu[data-combo="apps"] a').nth(0).click()
    page.wait_for_url("**/picker.html")
    page.locator(".app-switcher__button").click()
    page.locator('.combo-button__menu[data-combo="apps"] a').nth(1).click()
    page.wait_for_url("**/bleed.html")
    page.wait_for_function("() => !!(window.CS && CS.bleedApp)")
    check("the apps lead to each other, and the settings are kept", page.evaluate("() => CS.bleedApp.settings.all") == 7)


def presets(browser, url: str, args) -> None:
    """Named presets: settings as one step of undo, only what is changed with its unit, the view, a file. The window itself is checked with the gallery."""
    page = browser.new_context(viewport={"width": 1280, "height": 760}).new_page()  # a context: with a second tab
    page.on("pageerror", lambda e: errors.append(str(e)))
    follow_page(page)
    page.goto(url + "bleed.html")
    page.locator('[data-role="file"]').set_input_files(str(args.image))
    wait_result(page)
    window = page.locator("dialog[open] .presets")
    row = lambda name: window.locator(".presets__row", has=page.locator(".presets__name", has_text=name))  # noqa: E731
    now = lambda: page.evaluate("() => { const a = CS.bleedApp, s = a.settings; return [s.all, s.unit, s.method, s.inset, a.view, a.guides.join()]; }")  # noqa: E731

    def becomes(name: str, wanted: list) -> None:
        try:
            page.wait_for_function("(w) => { const a = CS.bleedApp, s = a.settings; return a.settled && JSON.stringify([s.all, s.unit, s.method, s.inset, a.view, a.guides.join()]) === w; }",
                                   arg=json.dumps(wanted, separators=(",", ":")), timeout=20_000)
            check(name, True)
        except PlaywrightTimeout:
            check(name, False, str(now()))

    page.locator(".quick-settings__preset", has_text="3 mm").click()
    set_field(page, "method", "mirror")
    page.keyboard.press("l")
    page.keyboard.press("r")
    window.locator('[data-panel-action="save"]').click()
    page.fill('dialog[open] [name="name"]', "Shop")
    page.check('dialog[open] [name="view"]')
    page.click('dialog[open] [value="ok"]')
    row("Shop").wait_for()
    check("presets: what is changed", all(t in row("Shop").inner_text() for t in ("3 changed", "in use", "0.125 in", "3 mm", "inches", "millimetres", "mirror", "none")), row("Shop").inner_text())
    if args.shots:
        page.screenshot(path=args.shots / "bleed-presets.png")
    window.locator('[data-panel-action="reset"]').click()
    becomes("presets: Reset all sets the settings, not the view", [0.125, "in", "auto", 0, "single", ""])
    page.keyboard.press("Control+z")
    becomes("presets: one step of undo", [3, "mm", "mirror", 0, "single", ""])
    page.keyboard.press("Control+y")
    page.keyboard.press("l")
    set_field(page, "inset", "4")
    page.keyboard.press("Escape")
    page.locator('[data-action="presets"]').click()
    row("Shop").locator('[data-panel-action="how"]').click()
    page.locator('dialog[open] .combo-button__menu:not([hidden]) [data-value="changed"]').click()
    becomes("presets: only the changed settings, the amount with its unit", [3, "mm", "mirror", 4, "single", "cut,safe"])
    page.locator('[data-action="presets"]').click()
    row("Shop").locator('[data-panel-action="apply"]').click()
    becomes("presets: Apply sets all, with the view", [3, "mm", "mirror", 0, "single", ""])
    page.locator('[data-action="presets"]').click()
    row("1/8 in").locator('[data-panel-action="built-in"]').click()
    becomes("presets: a built-in one leaves the others", [0.125, "in", "mirror", 0, "single", ""])

    # a second tab sees the list, and a file with a preset of another app is kept for it
    other = page.context.new_page()
    other.goto(url + "bleed.html")
    other.locator('[data-action="presets"]').click()
    other.locator("dialog[open] .presets__name", has_text="Shop").wait_for()
    data = {"format": 1, "presets": [{"id": "abcdef12", "app": "lineart", "name": "Lines", "settings": {"colors": 9}}]}
    page.locator('[data-role="file"]').set_input_files({"name": "lines-preset.json", "mimeType": "application/json", "buffer": json.dumps(data).encode()})
    page.locator(".toast", has_text="Added the preset Lines (in Line art).").wait_for()
    check("presets: a file with one of another app", page.evaluate("() => JSON.parse(localStorage['cs.presets']).presets.map((p) => p.app).join()") == "bleed,lineart")
    page.locator('[data-action="presets"]').click()
    row("Shop").locator('[data-panel-action="more"]').click()
    page.locator('dialog[open] .combo-button__menu:not([hidden]) [data-value="remove"]').click()
    try:
        other.locator("dialog[open] .presets__name", has_text="Shop").wait_for(state="detached", timeout=5000)
        check("presets: an open window in another tab follows", True)
    except PlaywrightTimeout:
        check("presets: an open window in another tab follows", False)
    page.context.close()


def measuring(browser, url: str, args, w: int, h: int) -> None:
    """The measuring tools, and that points stay on the card when the bleed or the resolution changes."""
    context = browser.new_context(viewport={"width": 1280, "height": 800}, permissions=CLIPBOARD)
    page = context.new_page()
    follow_page(page)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "bleed.html")
    check("measuring: nothing to measure without a picture", page.locator('[data-action="measure-panel-toggle"]').is_disabled())
    page.locator('[data-role="file"]').set_input_files(str(args.image))
    wait_result(page)
    app = "CS.bleedApp"
    check("the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    check_measuring(page, check, app, (w, h), "() => JSON.stringify(CS.bleedApp.settings)")

    page.keyboard.press("m")
    page.mouse.click(*at(page, app, 0.3 * w, 0.4 * h))
    page.mouse.click(*at(page, app, 0.6 * w, 0.4 * h))
    page.mouse.move(*at(page, app, -2, 0.5 * h))
    text = page.locator('.measure-panel [data-role="readout"]').inner_text().replace("\xa0", " ")
    check("measuring: the bleed is negative and outside of the cut line", "x −2" in text.replace("-", "−") and "cut line left +" in text, text)
    points = state(page, app)["points"]
    if args.shots:
        page.keyboard.press("g")
        page.keyboard.press("x")
        page.mouse.move(*at(page, app, 0.5 * w, 0.55 * h))
        page.screenshot(path=str(args.shots / "bleed-measuring.png"))
    set_field(page, "all", "0.25")
    wait_result(page)
    check("measuring: another bleed leaves the points where they are", state(page, app)["points"] == points)
    set_field(page, "resolution", "600")
    page.wait_for_function("() => CS.bleedApp.settled && CS.bleedApp.result.dpi === 600")
    page.wait_for_function("(x) => CS.bleedApp.measuring.state.points[0].x !== x", arg=points[0]["x"])
    f, now = 1488 / w, state(page, app)["points"]
    check("measuring: with another resolution they get its px", all(abs((p["x"] + 0.5) * f - 0.5 - q["x"]) < 0.01 for p, q in zip(points, now)), f"{points} {now}")
    page.evaluate("() => document.activeElement.blur()")
    page.keyboard.press("v")
    page.wait_for_selector(".bleed-compare__tile")
    check("measuring: not in the compare view", page.locator(".measure-panel").is_hidden() and page.locator('[data-action="measure-panel-toggle"]').is_disabled())
    page.keyboard.press("v")
    wait_result(page)
    page.wait_for_selector(".measure-panel")
    check("measuring: and back with the result", state(page, app)["points"] == now)
    context.close()


def phone(browser, url: str, args) -> None:
    """A narrow touch screen: the panel is below the picture and folds, and the ? opens the explanations."""
    page = browser.new_page(viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True)
    follow_page(page)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "bleed.html")
    page.locator('[data-role="file"]').set_input_files(str(args.image))
    wait_result(page)
    box, stage = page.locator(".side-panel").bounding_box(), page.locator('[data-role="stage"]').bounding_box()
    check("phone: the panel is below the picture, nothing is wider than the screen", box["y"] >= stage["y"] + stage["height"] - 1
          and page.evaluate("() => document.documentElement.scrollWidth") == 390, str(box))
    help_ = page.locator("#field-band-help")
    row = page.locator('.setting:has([name="band"])')
    row.scroll_into_view_if_needed()
    hidden = help_.is_hidden()
    row.locator("[data-ask]").tap()
    check("phone: ? opens the explanation, and a second tap closes it", hidden and help_.is_visible() and "2 %" in help_.inner_text())
    if args.shots:
        page.screenshot(path=str(args.shots / "bleed-phone.png"))
    row.locator("[data-ask]").tap()
    check("phone: closed again", help_.is_hidden())
    with Image.open(args.image) as im:
        check_phone(page, check, "CS.bleedApp", im.size)
    if args.shots:
        page.screenshot(path=str(args.shots / "bleed-phone-measuring.png"))
    page.locator('[data-role="collapse"]').tap()
    check("phone: the panel folds", page.locator(".side-panel").bounding_box()["height"] < 60)
    page.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, default=ROOT / "examples" / "SM8_EN_149.png")
    ap.add_argument("--synthetic", action="store_true", help="use a card made here instead of an example (CI)")
    ap.add_argument("--shots", type=Path, default=None, help="write screenshots to this directory")
    args = ap.parse_args()
    tmp = tempfile.TemporaryDirectory()  # removed at the end of the run
    if args.synthetic:
        sys.path.insert(0, str(ROOT / "tests" / "python"))
        import cv2
        from test_card_straightener import fake_card

        args.image = Path(tmp.name) / "card.png"
        cv2.imwrite(str(args.image), fake_card())
    img = load_image(args.image)
    w = img.bgr.shape[1]

    with StaticServer() as static_url, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 900}, accept_downloads=True)
        follow_page(page)
        # a failed resource is reported by its response below (the source has no about.json: the footer stays empty)
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 and not r.url.endswith(NOT_HERE) else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(static_url + "bleed.html")
        page.evaluate("() => localStorage.clear()")
        page.reload()

        try:  # greyed out with the first drawing
            page.wait_for_selector('[data-combo="save"] [data-role="main"]:disabled', timeout=5000)
        except PlaywrightTimeout:
            pass
        check("nothing to save without a picture", page.locator('[data-combo="save"] [data-role="main"]').is_disabled())
        page.locator('[data-role="file"]').set_input_files(str(args.image))
        r = wait_result(page)
        # default 1/8 in at the card's own resolution (63 mm wide)
        exp = round(0.125 * w / 63 * 25.4)
        check("default 1/8 in at original resolution", r["pad"] == [exp] * 4 and r["w"] == w + 2 * exp, str(r))
        check("bleed hint shows px", f"{exp} px" in page.locator('[data-role="bleed-px"]').inner_text())

        # parity with Python on the real image (mirror, original resolution)
        set_field(page, "method", "mirror")
        r = wait_result(page)
        data = page.evaluate("() => { const d = window.CS.bleedApp.result.image.data; let s = '';"
                             " for (let i = 0; i < d.length; i += 8192) s += String.fromCharCode(...d.subarray(i, i + 8192));"
                             " return btoa(s); }")
        js = np.frombuffer(base64.b64decode(data), np.uint8).reshape(r["h"], r["w"], 4)[..., :3]
        py = add_bleed(img.bgr, img.alpha, BleedOptions(method="mirror")).image[..., ::-1]
        diff = np.abs(js.astype(int) - py.astype(int))
        check("page equals Python (mirror)", js.shape == py.shape and diff.mean() < 0.5,
              f"mean {diff.mean():.3f}, max {diff.max()}")

        # resolution and unit
        set_field(page, "resolution", "300")
        r = wait_result(page)
        check("300 dpi: card 744 px + 38 px", r["pad"] == [38] * 4 and r["w"] == 820 and abs(r["dpi"] - 300) < 1e-9, str(r))
        set_field(page, "unit", "mm")
        val = float(page.locator('[name="all"]').input_value())
        check("unit change converts the value", abs(val - 3.175) < 0.001, str(val))
        page.locator('[data-preset="1"]').click()
        r = wait_result(page)
        check("preset 3 mm", r["pad"] == [35] * 4, str(r))

        # per side
        page.locator('[name="perSide"]').check()
        set_field(page, "left", "0")
        r = wait_result(page)
        check("per-side bleed", r["pad"] == [35, 35, 35, 0], str(r))
        page.locator('[name="perSide"]').uncheck()
        wait_result(page)

        # automatic method and its explanation
        set_field(page, "method", "auto")
        wait_result(page)
        info = page.locator('[data-role="method-info"]').inner_text()
        check("automatic explains its choice", info.startswith("Automatic chose"), info)
        if args.shots:
            args.shots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(args.shots / "bleed-single.png"))

        # compare view
        page.keyboard.press("v")
        try:  # all tiles there and computed (a miss is reported by the check)
            page.wait_for_function("() => { const l = [...document.querySelectorAll('.bleed-compare__label')];"
                                   " return l.length >= 7 && l.every(e => !e.textContent.endsWith('…')); }", timeout=60000)
        except PlaywrightTimeout:
            pass
        labels = page.locator(".bleed-compare__label").all_inner_texts()
        check("compare shows 7 methods", len(labels) == 7, " | ".join(labels))
        if args.shots:
            page.screenshot(path=str(args.shots / "bleed-compare.png"))
        page.locator(".bleed-compare__tile").nth(2).click()  # mirror
        r = wait_result(page)
        check("clicking a tile uses that method", r["method"] == "mirror" and page.evaluate("CS.bleedApp.view") == "single")

        # download
        with page.expect_download() as dl:
            page.locator('[data-combo="save"] [data-role="main"]').click()
        path = dl.value.path()
        out = Image.open(path)
        dpi = out.info.get("dpi", (0, 0))[0]
        check("download: size and dpi", out.size == (r["w"], r["h"]) and abs(dpi - 300) < 0.1,
              f"{out.size} {dpi}")
        check("download name", dl.value.suggested_filename == f"{args.image.stem}-bleed.png", dl.value.suggested_filename)

        # a new card the bleed does not fit: the card before is neither shown nor downloaded under the new name
        small = io.BytesIO()
        Image.new("RGB", (60, 84), (30, 30, 200)).save(small, "PNG")
        set_field(page, "resolution", "original")
        set_field(page, "unit", "px")
        set_field(page, "all", "100")
        wait_result(page)
        page.locator('[data-role="file"]').set_input_files({"name": "small.png", "mimeType": "image/png", "buffer": small.getvalue()})
        page.wait_for_function("() => document.querySelector('[data-role=\"bleed-px\"]').textContent.includes('must be between')"
                               " && window.CS.bleedApp.settled")
        check("bleed too large for a new card: no old result", page.evaluate("() => window.CS.bleedApp.result === null")
              and page.locator('[data-combo="save"] [data-role="main"]').is_disabled() and page.locator(".minimap--hidden").count() == 1)
        set_field(page, "all", "10")
        r = wait_result(page)
        check("a fitting bleed brings the result back", (r["w"], r["h"]) == (80, 104)
              and page.locator('[data-combo="save"] [data-role="main"]').is_enabled(), str(r))

        common(page, args)
        measuring(browser, static_url, args, w, img.bgr.shape[0])
        phone(browser, static_url, args)
        presets(browser, static_url, args)
        browser.close()

    check("no console errors", not errors, "; ".join(errors[:3]))
    failed = [k for k, v in results.items() if not v]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
