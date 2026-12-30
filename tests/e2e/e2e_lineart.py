"""End-to-end check of the line art page (src/web/lineart.html, plan 30) in headless Chromium.

Not part of the pytest suite. Sections (all by default, the ones that can run):

- backend: the page with `card-straightener webapp`: opening a card, a moving slider, presets, undo, the
  steps, the frame of the art window, views, layers, saving (the PNG equals Python's drawing), a click on
  an object (only with the model SlimSAM in .models/), the phone width, the restored settings.
- numbers: colour by numbers, also with the backend: palettes of pens from the backend and from a file, the window
  with a palette, pens that somebody does not own, poor matches, the saved page.
- measuring: the measuring tools (plan 36): both pictures of Side by side, a part of the card, no marks while measuring.
- static: the build on a plain server, computing in the browser. The question before the download, the
  drawing (compared with Python and the same models), SVG, the models dialog. Needs
  `uv run scripts/build_offline.py && npm run build`.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_lineart.py [--synthetic | --image examples/SM9_EN_53.png] [--sections backend] [--shots DIR]
"""

from __future__ import annotations

import argparse
import io
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Callable
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image
from library_menu import keep_in_library
from measuring import CLIPBOARD, at, check_measuring, check_phone, pixels, state as page_state
from page_clock import follow_page
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import ROOT, StaticServer

from card_straightener import models
from card_straightener.imageio import load_image
from card_straightener.lineart import Lineart, LineartOptions
from card_straightener.lineart.options import from_json

sys.path.insert(0, str(ROOT / "tests" / "python"))

LONG = 120_000  # ms: the models on a slow machine
SMALL = ("edges", "ocr", "subject", "upscale")  # ticked in the first question
results: dict[str, bool] = {}
errors: list[str] = []
started = time.monotonic()


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(f"{time.monotonic() - started:6.1f} s  " + ("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)


def state(page: Page, what: str):
    return page.evaluate(f"() => CS.lineart.{what}")


PALETTE = {"name": "Test pens", "brand": "Nobody", "url": "https://example.org/pens", "colors": [  # invented
    {"code": "K1", "hex": "141414"}, {"code": "W1", "hex": "f4f4f4"}, {"code": "G5", "hex": "808080", "name": "grey"}, {"code": "Y2", "hex": "f8dc28"},
    {"code": "B7", "hex": "2468c8"}, {"code": "R3", "hex": "d01c24"}]}


def wait_drawn(page: Page, that: str = "true") -> bool:
    """Until the drawing is finished and `that` (JavaScript) holds; the settings change with a delay."""
    try:
        page.wait_for_function(f"() => CS.lineart.info && !CS.lineart.working && ({that})", timeout=LONG)
        page.wait_for_timeout(150)  # a slider's delay
        page.wait_for_function("() => CS.lineart.info && !CS.lineart.working", timeout=LONG)
        return True
    except PlaywrightTimeout:
        print("     waited in vain for", that, page.evaluate("""() => { const c = CS.lineart; return { info: !!c.info, working: c.working, shown: c.shown, view: c.view,
            marks: c.settings.marks.length, toasts: [...document.querySelectorAll('.toast')].map((t) => t.textContent) }; }"""))
        return False


def slide(page: Page, name: str, value: float) -> None:
    """Move a slider as the mouse does: several `input`, one `change`."""
    page.evaluate("""([name, value]) => { const el = document.querySelector(`[name="${name}"]`), from = Number(el.value);
        for (let i = 1; i <= 4; i++) { el.value = from + (value - from) * i / 4; el.dispatchEvent(new Event('input', { bubbles: true })); }
        el.dispatchEvent(new Event('change', { bubbles: true })); }""", [name, value])


def choose(page: Page, combo: str, value: str) -> None:
    page.click(f'.toolbar [data-combo="{combo}"] [data-role="toggle"]')
    page.click(f'.combo-button__menu:not([hidden]) [data-value="{value}"]')


def saved(page: Page, value: str) -> tuple[str, bytes]:
    with page.expect_download(timeout=LONG) as d:
        choose(page, "save", value)
    return d.value.suggested_filename, Path(d.value.path()).read_bytes()


def agree(a: np.ndarray, b: np.ndarray) -> float:
    """Share of the ink of each drawing that lies within 2 px of the other's."""
    a, b = (a < 128).astype(np.uint8), (b < 128).astype(np.uint8)
    if a.shape != b.shape:
        return 0.0
    near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    return float(min(cv2.dilate(y, near)[x > 0].mean() if x.any() else 1.0 for x, y in ((a, b), (b, a))))


def grey(data: bytes) -> tuple[np.ndarray, float]:
    im = Image.open(io.BytesIO(data))
    return np.asarray(im.convert("L")), round(float(im.info.get("dpi", (0, 0))[0]))


def watch(page: Page) -> None:
    follow_page(page)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 and not r.url.endswith(("/about.json", "/offline.json", "/api/ping")) else None)
    page.on("pageerror", lambda e: errors.append(str(e)))


def with_backend(browser, section: Callable[[Page, str, Path, Path | None], None], image: Path, shots: Path | None) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "pens").mkdir()
        (Path(tmp) / "pens" / "test.json").write_text(json.dumps(PALETTE), encoding="utf-8")
        server = subprocess.Popen([sys.executable, "-m", "card_straightener", "webapp", tmp, "--port", str(port), "--annotations", f"{tmp}/a.jsonl", "--pens", f"{tmp}/pens"],
                                  cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.2)
            page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True, device_scale_factor=1.25).new_page()  # as Windows scales laptops
            watch(page)
            section(page, f"http://127.0.0.1:{port}/lineart.html", image, shots)
        finally:
            server.terminate()
            server.wait(timeout=20)


def position(page: Page) -> None:
    """Where the picture is: in the middle, the same place after another step, moved by two fingers, zoomed by a pinch."""
    def middle() -> tuple[float, float]:
        at = page.evaluate("() => CS.lineart.stage.place(0, 0.5, 0.5)")
        return at["x"], at["y"]

    def zoomed() -> float:
        return page.evaluate("() => CS.lineart.stage.place(0, 1, 0).x - CS.lineart.stage.place(0, 0, 0).x")

    def near(a, b, by: float = 2) -> bool:
        return abs(a[0] - b[0]) <= by and abs(a[1] - b[1]) <= by

    page.keyboard.press("f")
    stage, canvas = (page.locator(s).bounding_box() for s in ('[data-role="stage"]', '[data-role="canvas"]'))
    centre = (stage["width"] / 2, stage["height"] / 2)
    check("backend: the canvas is as large as its area", abs(stage["width"] - canvas["width"]) < 1 and abs(stage["height"] - canvas["height"]) < 1, f"{stage} {canvas}")
    check("backend: the picture is in the middle", near(middle(), centre), f"{middle()} {centre}")
    page.keyboard.press("1")
    page.wait_for_timeout(200)
    check("backend: also after another step", near(middle(), centre), f"{middle()} {centre}")

    page.mouse.move(stage["x"] + centre[0], stage["y"] + centre[1])
    size = zoomed()
    page.mouse.wheel(0, 30 * 1.25)  # Playwright divides by the display's scale
    page.wait_for_timeout(300)  # ends the swipe
    moved = middle()
    check("backend: two fingers on a trackpad move the picture", near(moved, (centre[0], centre[1] - 30)) and abs(zoomed() - size) < 1, f"{moved} {centre}")
    page.keyboard.press("5")
    page.wait_for_timeout(300)
    check("backend: a moved picture stays where it is after another step", near(middle(), moved), f"{middle()} {moved}")
    page.mouse.wheel(0, -120 * 1.25)
    page.wait_for_timeout(100)
    check("backend: the mouse wheel zooms", zoomed() > size * 1.1)

    page.keyboard.press("f")
    page.wait_for_timeout(100)
    size, start = zoomed(), middle()
    cdp = page.context.new_cdp_session(page)

    def fingers(kind: str, *points: tuple[float, float]) -> None:
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": stage["x"] + centre[0] + x, "y": stage["y"] + centre[1] + y, "id": i} for i, (x, y) in enumerate(points)]})
    fingers("touchStart", (-50, 0), (50, 0))
    for i in range(1, 6):
        fingers("touchMove", (-50 + 8 * i, 10 * i), (50 + 10 * i, 10 * i))  # never quite parallel
    fingers("touchEnd")
    page.wait_for_timeout(100)
    now = middle()
    check("backend: two fingers on the screen move the picture without zooming", abs(zoomed() - size) < 1 and near(now, (start[0] + 45, start[1] + 50), 4), f"{size} {zoomed()} {start} {now}")
    fingers("touchStart", (-50, 0), (50, 0))
    for i in range(1, 6):
        fingers("touchMove", (-50 - 15 * i, 0), (50 + 15 * i, 0))
    fingers("touchEnd")
    page.wait_for_timeout(100)
    check("backend: a pinch zooms", zoomed() > size * 1.3, f"{size} {zoomed()}")
    check("backend: the minimap shows the visible part when zoomed in", page.locator(".minimap__canvas").is_visible())
    mini = page.locator(".minimap__canvas").bounding_box()
    page.mouse.click(mini["x"] + mini["width"] / 2, mini["y"] + mini["height"] / 2)
    page.wait_for_timeout(100)
    check("backend: a click in the minimap goes there", near(middle(), centre, 6), f"{middle()} {centre}")
    page.click(".minimap__fit")
    page.wait_for_selector(".minimap__fit[disabled]", timeout=5000)
    check("backend: its button fits the picture", abs(zoomed() - size) < 1 and page.is_disabled(".minimap__fit"))


def measuring(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """The measuring tools (plan 36): px of the opened card in every view, and no marks while measuring."""
    app, untouched = "CS.lineart", "() => JSON.stringify([CS.lineart.settings, CS.lineart.shown])"
    with Image.open(image) as im:
        w, h = im.size
    page.context.grant_permissions(CLIPBOARD)
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    check("measuring: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    check_measuring(page, check, app, (w, h), untouched)
    page.keyboard.press("k")
    until_click = page.locator('.toolbar [data-combo="click"]').inner_text()
    check("measuring: K changes what a click does", "Background" in until_click, until_click)

    # both pictures of Side by side: the same place of the card, by a click in either
    choose(page, "view", "side")
    wait_drawn(page, "CS.lineart.measuring.state.sheets.length === 2")
    page.keyboard.press("m")
    plain = pixels(page)
    page.mouse.click(*at(page, app, 0.3 * w, 0.6 * h, 0))
    page.mouse.click(*at(page, app, 0.6 * w, 0.6 * h, 1))
    (a, b), tol = page_state(page, app)["points"], 1.5 / page_state(page, app)["sheets"][0]["view"]["scale"]
    check("measuring: side by side, both pictures count from the same corner", abs(b["x"] - a["x"] - 0.3 * w) < tol and abs(b["y"] - a["y"]) < tol, f"{a} {b}")
    page.mouse.move(700, 5)
    drawn = page.evaluate("""async (src) => { const c = document.querySelector('[data-role="canvas"]'), r = c.getBoundingClientRect(), k = c.width / r.width, img = new Image();
        img.src = src; await img.decode(); const old = new OffscreenCanvas(c.width, c.height).getContext('2d'); old.drawImage(img, 0, 0);
        const { sheets, points } = CS.lineart.measuring.state;
        return sheets.map(({ view: v }) => { const box = [Math.round((v.tx + points[0].x * v.scale) * k) - 6, Math.round((v.ty + points[0].y * v.scale) * k) - 6, 12, 12];
          const now = c.getContext('2d').getImageData(...box).data, was = old.getImageData(...box).data; return now.some((x, i) => Math.abs(x - was[i]) > 60); }); }""", plain)
    check("measuring: side by side, the points are drawn on both", drawn == [True, True], str(drawn))
    if shots:
        page.keyboard.press("g")
        page.screenshot(path=str(shots / "lineart-measuring.png"))
        for _ in range(7):
            page.keyboard.press("g")
    choose(page, "view", "result")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")

    # a part of the card, and a mark
    page.evaluate("() => CS.lineart.stage.zoom(1.5)")  # not fitted: the place stays under the mouse
    page.wait_for_function("() => CS.lineart.measuring.state.sheets.length === 1")
    before = at(page, app, 0.5 * w, 0.5 * h)
    page.click('.step-strip [data-step="1"]')
    page.select_option('[data-role="window"]', "art")
    page.keyboard.press("6")
    wait_drawn(page, "CS.lineart.shown === 6 && CS.lineart.info.window[0] > 0")
    page.wait_for_function("() => CS.lineart.measuring.state.sheets[0].area[0] > 0")
    after, corner = at(page, app, 0.5 * w, 0.5 * h), state(page, "stage.place(0, 0.5, 0.5)")
    canvas = page.locator('[data-role="canvas"]').bounding_box()
    check("measuring: a part of the card has the px of the card", max(abs(p - q) for p, q in zip(before, after)) < 2
          and abs(corner["x"] + canvas["x"] - after[0]) < 2 and abs(corner["y"] + canvas["y"] - after[1]) < 2, f"{before} {after} {corner}")
    measuring_phone(page.context.browser, url, image, shots)


def measuring_phone(browser, url: str, image: Path, shots: Path | None) -> None:
    """The same on a touch screen."""
    page = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True, device_scale_factor=2).new_page()
    watch(page)
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    with Image.open(image) as im:
        check_phone(page, check, "CS.lineart", im.size)
    if shots:
        page.screenshot(path=str(shots / "lineart-measuring-phone.png"))
    page.context.close()


def numbers_and_pens(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """Colour by numbers (step 7) with the palettes of the backend and of a file."""
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    page.click('[data-preset="simple"]')
    wait_drawn(page, "CS.lineart.settings.colors === 8")
    reference = Lineart(load_image(image).bgr)
    choose(page, "save", "numbers.png")
    check("numbers: cannot be saved while it is off, its settings open", state(page, "shown") == 7 and page.locator('details[data-step="7"]').evaluate("(e) => e.open"))
    check("numbers: they are disabled until it is switched on", page.is_disabled('[data-role="palette"]') and not page.is_disabled('[name="numbers"]'))
    page.check('[name="numbers"]')
    page.click('.step-strip [data-step="1"]')
    check("numbers: another step while they are drawn ends the busy sign", wait_drawn(page, "CS.lineart.shown === 1"))
    page.keyboard.press("7")
    check("numbers: colour by numbers, with a picture in the strip", wait_drawn(page, "CS.lineart.shown === 7 && CS.lineart.pictures.includes('numbers')")
          and page.evaluate("() => { const c = document.querySelector('.step-strip [data-thumb=\"7\"]'); return c.width === 200 && c.height !== 200; }"))
    name, data = saved(page, "numbers.png")
    page_size = grey(data)[0].shape
    size = state(page, "info.size")
    check("numbers: the saved page has a legend below", page_size[0] > size[1] and page_size[1] == size[0] and name == f"{image.stem}-numbers.png", f"{page_size} {size} {name}")

    page.select_option('[data-role="palette"]', "test")
    check("numbers: a palette of the backend", wait_drawn(page, "CS.lineart.legend && CS.lineart.legend.colors.every((c) => c.pen)"))
    got = state(page, "legend")
    expected = reference.run(from_json({**sent(page), "pens": PALETTE["colors"]}), colors=True).legend_json()
    check("numbers: the pens are Python's", got == expected, f"{got} {expected}")
    slide(page, "poor_match", 2)
    wait_drawn(page, "CS.lineart.settings.poor_match === 2 && CS.lineart.legend.poor_share > 0")
    check("numbers: poor matches are marked and named", "poor" in state(page, "pictures") and "No good match" in page.inner_text('[data-role="note-7"]'))
    if shots:
        page.screenshot(path=str(shots / "lineart-pens.png"))
    page.uncheck('[name="mark_poor"]')
    page.wait_for_timeout(200)
    check("numbers: the marks can be switched off without drawing again", state(page, "settings.mark_poor") is False and not state(page, "working"))
    texts = list(ElementTree.fromstring(saved(page, "numbers.svg")[1]).itertext())
    check("numbers: the codes are in the saved legend", any(t.startswith(("K1", "W1")) for t in texts), str(texts[-6:]))

    # coloured in, and without numbers
    def saved_page() -> np.ndarray:
        return cv2.imdecode(np.frombuffer(saved(page, "numbers.png")[1], np.uint8), cv2.IMREAD_COLOR)

    plain = saved_page()
    page.check('[name="painted"]')
    wait_drawn(page, "CS.lineart.settings.painted && CS.lineart.pictures.includes('numbers')")
    painted, h = saved_page(), state(page, "info.size")[1]
    found = {f"{r:02x}{g:02x}{b:02x}" for b, g, r in painted[8:h:16, 8::16].reshape(-1, 3).tolist()}
    used = {c["pen_color"] for c in state(page, "legend.colors")}
    check("numbers: coloured in with the pens, the legend stays", used <= found and painted.shape == plain.shape and np.array_equal(painted[h + 4:], plain[h + 4:]), f"{used} {found}")
    if shots:
        page.screenshot(path=str(shots / "lineart-painted.png"))
    page.uncheck('[name="numbered"]')
    wait_drawn(page, "!CS.lineart.settings.numbered && CS.lineart.pictures.includes('numbers')")
    texts = [t.strip() for t in ElementTree.fromstring(saved(page, "numbers.svg")[1]).itertext() if t.strip()]
    check("numbers: without them only the pens are listed", texts and all(t.startswith(("K", "W", "R", "B", "Y", "G")) for t in texts), str(texts))
    page.click("[data-show-palette]")
    check("numbers: the window with the palette marks the used pens without them", set(page.locator(".pen__number").all_inner_texts()) == {"✓"})
    page.keyboard.press("Escape")
    if shots:
        page.screenshot(path=str(shots / "lineart-painted-plain.png"))
    page.click('[data-reset="numbered"]')
    page.click('[data-reset="painted"]')
    check("numbers: both can be reset", wait_drawn(page, "CS.lineart.settings.numbered && !CS.lineart.settings.painted && CS.lineart.pictures.includes('numbers')") and np.array_equal(saved_page(), plain))
    check("numbers: colours do not join by default", page.locator('[name="join_colors"]').input_value() == "0")
    page.locator('[name="join_colors"]').evaluate("(e) => { e.closest('details').open = true; }")
    page.locator('[name="join_colors"]').fill("60")
    check("numbers: colours can join within the lines, the page stays in view", wait_drawn(page, "CS.lineart.shown === 7 && CS.lineart.settings.join_colors === 60 && CS.lineart.pictures.includes('numbers')") and not np.array_equal(saved_page(), plain))
    page.click('[data-reset="join_colors"]')
    check("numbers: and back", wait_drawn(page, "CS.lineart.settings.join_colors === 0 && CS.lineart.pictures.includes('numbers')") and np.array_equal(saved_page(), plain))
    page.select_option('[name="pens_only"]', "paint")
    check("numbers: painting only with the pens", wait_drawn(page, "CS.lineart.settings.pens_only && new Set(CS.lineart.legend.colors.map((c) => c.pen)).size === CS.lineart.legend.colors.length"))

    # the window: what the palette is, and the pens that are there
    page.click("[data-show-palette]")
    window = page.locator("dialog[open]")
    check("numbers: the window shows the pens and where they come from", window.locator("[data-pen]").count() == len(PALETTE["colors"]) and "Nobody" in window.inner_text())
    check("numbers: with their numbers in the drawing", window.locator(".pen--used").count() == len(state(page, "legend.colors")))
    if shots:
        page.screenshot(path=str(shots / "lineart-palette.png"))
    code = state(page, "legend.colors[0].pen")
    window.locator(f'[data-pen="{code}"]').uncheck()
    check("numbers: the number of ticked pens follows", f"{len(PALETTE['colors']) - 1} of {len(PALETTE['colors'])}" in window.inner_text())
    page.keyboard.press("Escape")
    check("numbers: a pen without a tick is not used", wait_drawn(page, f"CS.lineart.legend.colors.every((c) => c.pen !== '{code}')"))
    page.click("[data-show-palette]")
    page.click('dialog[open] [data-pens="all"]')
    page.click("dialog[open] .dialog__close")
    check("numbers: all pens again", wait_drawn(page, f"CS.lineart.legend.colors.some((c) => c.pen === '{code}')"))

    load_palette(page, "numbers")
    page.click("[data-show-palette]")
    page.click('dialog[open] [data-pens="remove"]')
    check("numbers: a loaded palette can be removed", wait_drawn(page, "CS.lineart.settings.palette === ''") and page.locator('[data-role="palette"] option[value="file:Two pens"]').count() == 0)
    page.click('[data-action="undo"]')
    check("numbers: undo brings back the choice, a note says that the palette is not here", wait_drawn(page, "CS.lineart.settings.palette === 'file:Two pens'")
          and "not here" in page.inner_text('[data-role="note-7"]'))

    page.select_option('[data-role="palette"]', "names")
    check("numbers: colour names", wait_drawn(page, "CS.lineart.settings.palette === 'names'") and page.locator("[data-show-palette]").is_hidden())
    names = [t for t in ElementTree.fromstring(saved(page, "numbers.svg")[1]).itertext() if any(c.isalpha() for c in t)]
    check("numbers: and the names are in the saved legend", len(names) >= 2, str(names))

    # the next card and the next visit: a ticked box always shows its page
    page.keyboard.press("1")
    page.set_input_files('[data-role="file"]', str(image))
    check("numbers: they show for the next card too", wait_drawn(page, "CS.lineart.shown === 7 && CS.lineart.legend"))
    page.keyboard.press("7")  # opens its settings again
    page.uncheck('[name="numbers"]')
    check("numbers: switched off, the result shows", wait_drawn(page, "!CS.lineart.settings.numbers") and state(page, "shown") == 6)
    page.check('[name="numbers"]')
    wait_drawn(page, "CS.lineart.shown === 7 && CS.lineart.legend")
    page.check('[name="painted"]')
    wait_drawn(page, "CS.lineart.settings.painted")
    page.reload()
    page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
    check("numbers: off at the next visit, the palette is kept", not state(page, "settings.numbers") and not page.is_checked('[name="numbers"]') and state(page, "settings.palette") == "names")
    check("numbers: that it is coloured in is kept, too", state(page, "settings.painted") is True)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    page.keyboard.press("7")  # opens its settings
    page.check('[name="numbers"]')
    check("numbers: one tick shows the legend", wait_drawn(page, "CS.lineart.shown === 7 && CS.lineart.legend"))


def settings(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """The settings as a file, and with a kept drawing."""
    def load(record: dict, *more: str, name: str = "mine.json") -> None:
        page.evaluate("() => document.querySelector('[data-role=\"toasts\"]').replaceChildren()")
        page.set_input_files('[data-role="file"]', [*({"name": m, "mimeType": "image/png", "buffer": other} for m in more),
                                                    {"name": name, "mimeType": "application/json", "buffer": json.dumps(record).encode()}])

    def says(text: str) -> bool:
        try:
            page.locator(".toast", has_text=text).last.wait_for(timeout=30_000)
            return True
        except PlaywrightTimeout:
            print("     said:", page.locator(".toast").all_inner_texts())
            return False

    out = io.BytesIO()
    Image.open(image).convert("RGB").resize((315, 440)).save(out, "PNG")
    other = out.getvalue()
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    page.click('[data-preset="simple"]')
    wait_drawn(page, "CS.lineart.settings.colors === 8")

    # a file, and what it holds
    name, data = saved(page, "settings")
    record = json.loads(data)
    used = {n: f[0]["sha256"][:12] for n, f in state(page, "info.used").items()}
    check("settings: a file with all of them", name == f"{image.stem}-lineart.json" and record["app"] == "lineart" and record["settings"]["colors"] == 8 and record["settings"]["gap"] == 6 and "mark_poor" not in record["settings"], str(record))
    check("settings: and with what made the drawing", record["maker"]["where"] == "backend" and record["maker"]["output"] >= 1 and record["maker"].get("version")
          and {n: h.split("+")[0] for n, h in record["maker"]["models"].items()} == used, str(record["maker"]))

    # with marks, a frame and pens that this browser does not have
    pens = PALETTE["colors"][:4]
    full = record | {"settings": record["settings"] | {"numbers": True, "palette": "elsewhere", "palette_name": "Test pens", "pens": pens, "window": [0.1, 0.1, 0.9, 0.6],
                                                       "marks": [{"kind": "remove", "x": 0.4, "y": 0.4}]}}
    page.click('[data-preset="detailed"]')
    wait_drawn(page, "CS.lineart.settings.colors === 22")
    load(full)
    check("settings: it is said that the pens are new here", says("Its pens are here now as the palette Test pens (2)"))  # first: the message goes by itself
    check("settings: they come back, with marks and frame, and the page by numbers is shown", wait_drawn(page, "CS.lineart.settings.colors === 8 && CS.lineart.settings.marks.length === 1 && CS.lineart.settings.window[3] === 0.6 && CS.lineart.shown === 7"), str(state(page, "settings")))
    check("settings: the pens become a palette of their own", page.evaluate("() => CS.lineart.palettes.pens(CS.lineart.settings.palette).length") == 4
          and page.evaluate("() => CS.lineart.palettes.pens('test').length") == len(PALETTE["colors"]), str(state(page, "settings.palette")))
    if shots:
        page.screenshot(path=str(shots / "lineart-settings.png"))
    page.keyboard.press("Control+z")
    check("settings: one undo brings back the others", wait_drawn(page, "CS.lineart.settings.colors === 22 && !CS.lineart.settings.marks.length && !CS.lineart.settings.window"), str(state(page, "settings")))
    plain = full | {"settings": full["settings"] | {"numbers": False}}
    load(plain, "other.png")
    check("settings: another card gets them without marks and frame", says("Left out, as they belong to another picture: the marks and the frame") and wait_drawn(page, "CS.lineart.settings.colors === 8 && !CS.lineart.settings.marks.length"), str(state(page, "settings")))
    check("settings: that the other card needs other models is no warning", page.locator(".toast", has_text="may differ").count() == 0)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    load(record | {"maker": {"version": "0.1.0", "output": 99, "models": {"edges": "0" * 12}}})
    check("settings: a warning if the drawing may differ, with the reasons", says("made by a newer version of line art (0.1.0); the model for edges is"))

    # with a kept drawing
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    load(record | {"settings": record["settings"] | {"window": [0.1, 0.1, 0.9, 0.6]}})
    wait_drawn(page, "CS.lineart.settings.window")
    _, kept = keep_in_library(page)
    page.click('[data-preset="detailed"]')
    wait_drawn(page, "CS.lineart.settings.colors === 22")
    drawing = page.evaluate("""async () => { const db = await new Promise((r) => { const q = indexedDB.open('cs-library'); q.onsuccess = () => r(q.result); });
      return new Promise((r) => { const q = db.transaction('items').objectStore('items').getAll(); q.onsuccess = () => r(q.result.find((i) => i.made).id); }); }""")
    page.goto(f"{url}?item={drawing}")
    check("settings: a kept drawing opens its card with them", wait_drawn(page, "CS.lineart.settings.colors === 8 && CS.lineart.settings.window && CS.lineart.settings.window[3] === 0.6")
          and page.locator('[data-role="file-name"]').inner_text() == image.name, str(state(page, "settings")))
    check("settings: that is said, without a warning", says(f"Settings of {kept[0]['name']} loaded") and page.locator(".toast", has_text="may differ").count() == 0)
    page.click('.combo-button[data-combo="continue"] button')
    menu = page.locator('.combo-button__menu[data-combo="continue"]')
    menu.wait_for(state="visible")
    check("settings: it is in the library already", "Already there, unchanged" in menu.inner_text(), menu.inner_text())


def sent(page: Page) -> dict:
    """The settings without those that only the page knows."""
    return {k: v for k, v in state(page, "settings").items() if k in asdict(LineartOptions())}


def load_palette(page: Page, kind: str) -> None:
    """From a file, first one that is none."""
    page.set_input_files('[data-role="palette-file"]', files=[{"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"}])
    page.wait_for_selector(".toast--error", timeout=5000)
    before = state(page, "settings.palette")
    two = {"name": "Two pens", "colors": [{"code": "K1", "hex": "101010"}, {"code": "Z<9>", "hex": "f0f0f0"}]}
    page.set_input_files('[data-role="palette-file"]', files=[{"name": "two.json", "mimeType": "application/json", "buffer": json.dumps(two).encode()}])
    check(f"{kind}: a palette from a file, a broken one is refused", before != "file:Two pens"
          and wait_drawn(page, "CS.lineart.settings.palette === 'file:Two pens' && CS.lineart.legend.colors.every((c) => ['K1', 'Z<9>'].includes(c.pen))"))


def backend(page: Page, url: str, image: Path, shots: Path | None) -> None:
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    check("backend: nothing can be saved before a card is open", page.locator('[data-combo="save"] [data-role="main"]').is_disabled())
    page.set_input_files('[data-role="file"]', str(image))
    check("backend: opening a card draws it without a question", wait_drawn(page), str(errors))
    filled = page.evaluate("() => [...document.querySelectorAll('.step-strip [data-thumb]')].filter((c) => c.width === 200 && c.height !== 200).map((c) => Number(c.dataset.thumb))")
    # the subject needs a model (CI has none); the seventh, colour by numbers, is off
    check("backend: every step has its picture", filled == ([1, 2, 3, 4, 5, 6] if "subject" in state(page, "info.pictures") else [1, 2, 4, 5, 6]), str(filled))
    reference = Lineart(load_image(image).bgr)

    # saving
    name, data = saved(page, "result.png")
    ink, dpi = grey(data)
    share = agree(ink, reference.run(from_json({})).image)
    check("backend: the saved PNG is Python's drawing", share > 0.999 and dpi == 300 and name == f"{image.stem}-lineart.png", f"{share:.3f}, {dpi} dpi, {name}")
    for value in ("result.svg", "colors.svg"):
        name, data = saved(page, value)
        root = ElementTree.fromstring(data)
        check(f"backend: {value} is an SVG", root.tag.endswith("svg") and name.endswith(".svg"), name)
    text, kept = keep_in_library(page)
    check("continue in: the drawing, kept with the card", text.startswith("The drawing\n") and [(k["name"], k["source"], k["made"]["label"]) for k in kept] == [(f"{image.stem}-lineart.png", image.name, "line art")], f"{text} {kept}")
    choose(page, "view", "colors")
    page.wait_for_function("() => !CS.lineart.working")
    text, kept = keep_in_library(page)
    check("continue in: the colours are a result of their own", text.startswith("The drawing on its colours") and sorted(k["made"]["label"] for k in kept) == ["colours", "line art"], f"{text} {kept}")
    choose(page, "view", "result")
    page.wait_for_function("() => !CS.lineart.working")

    # settings
    slide(page, "detail_subject", 90)
    slide(page, "detail_subject", 100)
    check("backend: a slider changes the drawing", wait_drawn(page, "CS.lineart.settings.detail_subject === 100"))
    check("backend: ↺ appears beside a changed setting", page.locator('[data-reset="detail_subject"]').is_visible())
    page.click('[data-history="undo"] [data-role="toggle"]')
    listed = page.locator(".combo-button__menu:not([hidden]) [data-value]").all_inner_texts()
    check("backend: ▾ lists the steps with their values", "subject detail: 100 %" in listed[0] and "subject detail: 90 %" in listed[1], str(listed))
    check("backend: every step has an icon", page.locator(".combo-button__menu:not([hidden]) [data-value] .menu-icon").count() == len(listed))
    page.click('.combo-button__menu:not([hidden]) [data-value="all"]')
    check("backend: back to the start", wait_drawn(page, "CS.lineart.settings.detail_subject === 50"))
    page.click('[data-history="redo"] [data-role="toggle"]')
    page.click('.combo-button__menu:not([hidden]) [data-value="2"]')
    check("backend: redo two steps at once", wait_drawn(page, "CS.lineart.settings.detail_subject === 100"))
    page.click('[data-action="undo"]')
    check("backend: undo takes back one move of the slider", wait_drawn(page, "CS.lineart.settings.detail_subject === 90"), str(state(page, "settings")))
    page.keyboard.press("Control+z")
    check("backend: Ctrl+Z the other one", wait_drawn(page, "CS.lineart.settings.detail_subject === 50"))
    page.evaluate("() => { for (let i = 0; i < 13; i++) for (const v of [60, 50]) { const el = document.querySelector('[name=detail_background]'); el.value = v; el.dispatchEvent(new Event('change', { bubbles: true })); } }")
    page.click('[data-history="undo"] [data-role="toggle"]')
    menu = page.locator(".combo-button__menu:not([hidden])")
    note = menu.locator(".combo-button__note")
    check("backend: a long history ends with a line of text, not an entry", note.count() == 1 and "older" in note.inner_text() and note.evaluate("(e) => e.tagName === 'DIV' && !e.dataset.value"))
    left = page.evaluate("""() => [...document.querySelectorAll('.combo-button__menu:not([hidden]) :is(.combo-button__note, .combo-button__option-text)')].map((e) => {
        const r = document.createRange(); r.selectNodeContents(e); return Math.round(r.getBoundingClientRect().left); })""")
    check("backend: it is in line with the texts of the entries", len(set(left)) == 1, str(left))
    if shots:
        note.scroll_into_view_if_needed()
        page.screenshot(path=str(shots / "lineart-history.png"))
    note.click()
    page.keyboard.press("ArrowUp")  # from the first entry to the last one
    check("backend: a click on it does nothing, the keys skip it", menu.count() == 1 and page.evaluate("() => document.activeElement.dataset.value") == "all")
    page.keyboard.press("Escape")
    wait_drawn(page)
    page.click('[data-preset="simple"]')
    check("backend: a preset", wait_drawn(page, "CS.lineart.settings.colors === 8") and page.get_attribute('[data-preset="simple"]', "aria-pressed") == "true")
    _, data = saved(page, "result.png")
    share = agree(grey(data)[0], reference.run(from_json(sent(page))).image)
    check("backend: the preset's drawing equals Python's", share > 0.999, f"{share:.3f}")

    # steps: a click shows the step and opens its group; opening a group does not change the picture
    page.click('.step-strip [data-step="2"]')
    check("backend: a click on a step shows it", state(page, "shown") == 2 and page.evaluate("() => document.querySelector('details[data-step=\"2\"]').open"))
    page.click('details[data-step="5"] summary')
    check("backend: opening a group keeps the picture", state(page, "shown") == 2)
    slide(page, "shortest", 200)
    check("backend: a setting that the shown step does not depend on shows its own step", wait_drawn(page) and state(page, "shown") == 5, str(state(page, "shown")))
    page.keyboard.press("6")
    check("backend: a number key shows a step", state(page, "shown") == 6)

    position(page)

    # the frame: drag its right side to the left
    page.keyboard.press("1")
    check("backend: the full card is the default", page.input_value('[data-role="window"]') == "full" and state(page, "info.art_window") == [0, 0, 1, 1])
    page.select_option('[data-role="window"]', "art")
    check("backend: the art window as a choice", wait_drawn(page, "CS.lineart.settings.window === 'art'") and state(page, "info.art_window") != [0, 0, 1, 1])
    page.keyboard.press("1")
    page.wait_for_timeout(200)
    before = state(page, "info.art_window")
    box = page.locator('[data-role="canvas"]').bounding_box()
    at = page.evaluate("([x, y]) => CS.lineart.stage.place(0, x, y)", [before[2], (before[1] + before[3]) / 2 + 0.03])
    page.mouse.move(box["x"] + at["x"], box["y"] + at["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + at["x"] - 60, box["y"] + at["y"], steps=5)
    page.mouse.up()
    wait_drawn(page, "Array.isArray(CS.lineart.settings.window)")
    after = state(page, "info.art_window")
    check("backend: dragging the frame draws another part", after[2] < before[2] - 0.05 and after[:2] == [round(v, 4) for v in before[:2]], f"{before} {after}")
    check("backend: the art window is now set by hand", page.input_value('[data-role="window"]') == "hand")
    # the frame would be lost in another app
    page.click(".app-switcher__button")
    page.click('.combo-button__menu[data-combo="apps"] [data-value="bleed"]')
    page.wait_for_selector("dialog[open]")
    page.click('dialog[open] .dialog__button:has-text("Stay here")')
    check("backend: leaving for another app asks first", page.url.endswith("lineart.html") and isinstance(state(page, "settings.window"), list))
    ask, text = page.locator('.setting:has([data-role="window"]) [data-ask]'), page.locator("#field-window-help")
    ask.click()
    shown = text.is_visible()
    ask.click()
    check("backend: ? opens and closes the explanation of a setting", shown and text.is_hidden())
    page.select_option('[data-role="window"]', "full")
    check("backend: back to the full card", wait_drawn(page, "!CS.lineart.settings.window") and state(page, "info.art_window") == [0, 0, 1, 1])

    # clicks can be switched off, also for the next visit
    choose(page, "click", "off")
    page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2})
    page.wait_for_timeout(300)  # nothing to wait for: nothing may happen
    check("backend: Click: Off, a click does nothing", not state(page, "working") and not state(page, "settings.marks") and page.locator("dialog[open]").count() == 0
          and page.evaluate("() => JSON.parse(localStorage.getItem('cs.lineart')).clicks") == "off")
    choose(page, "click", "subject")

    # the eye hides the tags of the marks; it is a view setting, so nothing else changes
    page.evaluate("() => { window.wasDrawn = CS.lineart.info; }")
    before = [state(page, what) for what in ("shown", "view")]
    page.click('[data-action="marks-toggle"]')
    page.wait_for_function("() => document.querySelector('[data-role=\"marks\"]').hidden", timeout=5000)
    check("backend: the eye hides the marks, and nothing is drawn again", [state(page, what) for what in ("shown", "view")] == before and page.evaluate("() => window.wasDrawn === CS.lineart.info && !CS.lineart.working")
          and page.get_attribute('[data-action="marks-toggle"]', "aria-pressed") == "true" and page.evaluate("() => JSON.parse(localStorage.getItem('cs.lineart')).marksShown") is False)
    page.keyboard.press("h")
    page.wait_for_function("() => !document.querySelector('[data-role=\"marks\"]').hidden", timeout=5000)
    check("backend: H shows them again", state(page, "marksShown") is True)

    # a click marks an object, a click on the mark removes it
    if models.available("click"):
        page.keyboard.press("6")
        choose(page, "click", "remove")
        page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2})
        check("backend: a click marks an object", wait_drawn(page, "CS.lineart.settings.marks.length === 1") and page.locator(".mark-chip").count() == 1)
        choose(page, "click", "off")
        page.wait_for_function("() => getComputedStyle(document.querySelector('.mark-chip')).pointerEvents === 'none'", timeout=5000)
        check("backend: with Off the mark stays and cannot be clicked away", True)
        choose(page, "click", "remove")
        page.keyboard.press("h")
        page.locator(".mark-chip").wait_for(state="hidden", timeout=5000)
        if shots:
            page.screenshot(path=str(shots / "lineart-marks-hidden.png"))
        check("backend: a hidden mark still counts", len(state(page, "settings.marks")) == 1)
        page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2 + 80})
        check("backend: another mark shows them again", wait_drawn(page, "CS.lineart.settings.marks.length === 2") and state(page, "marksShown") is True
              and [chip.is_visible() for chip in page.locator(".mark-chip").all()] == [True, True])
        if shots:
            page.screenshot(path=str(shots / "lineart-marks.png"))
        page.locator(".mark-chip").last.click()
        wait_drawn(page, "CS.lineart.settings.marks.length === 1")
        page.click(".mark-chip")
        check("backend: a click on the mark removes it", wait_drawn(page, "CS.lineart.settings.marks.length === 0") and page.locator(".mark-chip").count() == 0)
    else:
        print("     (skipped: marks need the model `click`)")

    # views and layers
    page.click('.step-strip [data-step="6"]')
    coloured = ("() => { const c = document.querySelector('.step-strip [data-thumb=\"6\"]'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;"
                " for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i] - d[i + 2]) > 40) return true; return false; }")
    for view in ("colors", "side", "result"):
        choose(page, "view", view)
        page.wait_for_function(f"(yes) => ({coloured})() === yes", arg=view == "colors", timeout=30000)
        check(f"backend: the step picture of the result goes with view {view}", True)
        check(f"backend: view {view}", wait_drawn(page, f"CS.lineart.view === '{view}'") and (view == "side" or view in state(page, "pictures")))
        if shots:
            page.wait_for_timeout(200)
            page.screenshot(path=str(shots / f"lineart-{view}.png"))
    page.locator('[name="join_colors"]').evaluate("(e) => { e.closest('details').open = true; }")
    page.locator('[name="join_colors"]').fill("50")
    check("backend: joining colours shows the view with colours", wait_drawn(page, "CS.lineart.settings.join_colors === 50 && CS.lineart.shown === 6 && CS.lineart.view === 'colors' && CS.lineart.pictures.includes('colors')"))
    page.click('[data-reset="join_colors"]')
    wait_drawn(page, "CS.lineart.settings.join_colors === 0")
    choose(page, "view", "result")
    page.click('[data-tab-button="layers"]')
    page.check('[data-layer="flat"] [data-role="on"]')
    check("backend: a layer of one's own is no step any more", wait_drawn(page) and page.locator(".step-strip__step--on").count() == 0)
    page.check('[data-layer="planes"] [data-role="on"]')
    check("backend: what the lines enclose is a layer", wait_drawn(page, "CS.lineart.pictures.includes('planes')"))
    page.click('.step-strip [data-step="6"]')
    check("backend: a step sets the layers again", not page.is_checked('[data-layer="flat"] [data-role="on"]') or page.wait_for_function(
        "() => !document.querySelector('[data-layer=\"flat\"] [data-role=\"on\"]').checked", timeout=5000) is not None)

    # the step pictures keep their height in a low window; the strip scrolls to the chosen one
    size = page.viewport_size
    page.set_viewport_size({"width": 1280, "height": 560})
    page.keyboard.press("7")
    page.wait_for_function("() => CS.lineart.shown === 7")
    low = page.locator('.step-strip [data-thumb="1"]').bounding_box()["height"]
    check("backend: in a low window the step pictures stay high enough, and the strip scrolls", low >= 72
          and page.evaluate("() => { const l = document.querySelector('.step-strip .step-strip__list'), a = l.getBoundingClientRect(), b = l.lastElementChild.getBoundingClientRect(); return l.scrollTop > 0 && b.bottom <= a.bottom + 1; }"), str(low))
    page.keyboard.press("6")
    page.set_viewport_size(size)

    # laptop and phone width
    check("backend: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    page.set_viewport_size({"width": 390, "height": 780})
    page.click('[data-tab-button="steps"]')
    check("backend: on a phone the steps are a tab", page.locator('.side-panel [data-step="3"]').last.is_visible() and page.locator(".step-strip").is_hidden())
    page.click('.side-panel .step-strip__step[data-step="4"]')
    check("backend: and work there", state(page, "shown") == 4)
    if shots:
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots / "lineart-phone.png"))
    page.set_viewport_size({"width": 1280, "height": 760})

    # the next visit
    page.keyboard.press("h")
    page.wait_for_function("() => !CS.lineart.marksShown", timeout=5000)
    page.reload()
    page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
    kept = state(page, "settings")
    check("backend: the settings are kept, marks and window are not", kept["colors"] == 8 and kept["shortest"] == 200 and not kept["marks"] and not kept["window"], json.dumps(kept))
    check("backend: hidden marks stay hidden at the next visit", state(page, "marksShown") is False and page.locator('[data-role="marks"]').get_attribute("hidden") is not None)


def static(browser, image: Path, shots: Path | None) -> None:
    with StaticServer(ROOT / "dist" / "web") as url:
        page = browser.new_context(viewport={"width": 1280, "height": 760}, accept_downloads=True).new_page()
        watch(page)
        page.goto(f"{url}lineart.html")
        page.wait_for_selector(".backend-group--static", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=20_000)
        ticked = page.evaluate("() => [...document.querySelectorAll('dialog[open] input:checked')].map((x) => x.name.slice(6))")
        check("static: asks before the download, the small models are ticked", sorted(ticked) == sorted(SMALL), str(ticked))
        if shots:
            page.screenshot(path=str(shots / "lineart-question.png"))
        page.click('dialog[open] .dialog__button[value=""]')
        page.wait_for_selector('[data-action="start"]:not([hidden])', timeout=5000)
        check("static: after Cancel nothing is loaded, a button offers it again", state(page, "engine.local.state") == "idle")
        page.click('[data-action="start"]')
        page.click('dialog[open] .dialog__button--primary')
        check("static: draws in the browser", wait_drawn(page), str(errors))
        used = state(page, "info.models")
        check("static: with the downloaded models", [m for m in used if used[m]] == [m for m in used if m in SMALL], str(used))

        # the same models in Python
        if all(models.is_installed(m) for m in SMALL):
            real = models.available
            models.available = lambda name: name in SMALL and real(name)
            try:
                expected = Lineart(load_image(image).bgr).run(from_json({})).image
            finally:
                models.available = real
            share = agree(grey(saved(page, "result.png")[1])[0], expected)
            check("static: the drawing equals Python's", share > 0.99, f"{share:.3f}")
        slide(page, "width", 200)
        check("static: a slider changes the drawing", wait_drawn(page, "CS.lineart.settings.width === 200"))
        page.keyboard.press("7")
        page.check('[name="numbers"]')
        wait_drawn(page, "CS.lineart.legend")
        page.select_option('[data-role="palette"]', "ohuhu-kahuku-120")
        check("static: the palette that the project ships", wait_drawn(page, "CS.lineart.legend.colors.every((c) => c.pen)") and state(page, "palettes.pens('ohuhu-kahuku-120').length") == 120)
        load_palette(page, "static")
        _, data = saved(page, "numbers.svg")
        check("static: colour by numbers as SVG", ElementTree.fromstring(data).tag.endswith("svg"))

        page.click('[data-role="engine-menu"]')
        page.click('.combo-button__menu:not([hidden]) [data-value="models"]')
        page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=10_000)
        listed = page.evaluate("() => [...document.querySelectorAll('dialog[open] [data-panel-action=\"use\"]')].map((x) => x.dataset.model)")
        check("static: the dialog lists the models of the line art only", "depth" not in listed and {"click", "drawing", "figure"} <= set(listed), str(listed))
        page.uncheck('dialog[open] [data-panel-action="use"][data-model="edges"]')
        page.click("dialog[open] .dialog__close")
        check("static: a switched off model is not used", wait_drawn(page, "!CS.lineart.info.models.edges") and "ink" in state(page, "info.sources"), str(state(page, "info.sources")))

        page.reload()
        page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        check("static: no question the next time", wait_drawn(page) and page.locator("dialog[open]").count() == 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, default=ROOT / "examples" / "SM9_EN_53.png")
    ap.add_argument("--synthetic", action="store_true", help="use a card made here instead of an example (CI)")
    ap.add_argument("--sections", nargs="*", choices=("backend", "numbers", "settings", "measuring", "static"), default=["backend", "numbers", "settings", "measuring", "static"])
    ap.add_argument("--shots", type=Path, help="write screenshots to this directory")
    args = ap.parse_args()
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        if args.synthetic:
            from test_lineart import make_card

            args.image = Path(tmp) / "card.png"
            cv2.imwrite(str(args.image), make_card())
        browser = pw.chromium.launch()
        if "backend" in args.sections:
            with_backend(browser, backend, args.image, args.shots)
        if "numbers" in args.sections:
            with_backend(browser, numbers_and_pens, args.image, args.shots)
        if "settings" in args.sections:
            with_backend(browser, settings, args.image, args.shots)
        if "measuring" in args.sections:
            with_backend(browser, measuring, args.image, args.shots)
        if "static" in args.sections:
            if (ROOT / "dist" / "web" / "offline.json").exists() and (ROOT / "dist" / "web" / "lineart.html").exists():
                static(browser, args.image, args.shots)
            else:
                print("     (skipped: static needs scripts/build_offline.py and npm run build)")
        browser.close()
    check("no browser errors", not errors, "; ".join(errors[:5]))
    bad = [n for n, ok in results.items() if not ok]
    print(f"{len(results) - len(bad)}/{len(results)} passed" + (f"; failed: {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
