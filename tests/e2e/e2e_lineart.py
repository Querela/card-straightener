"""End-to-end check of the line art page (src/web/lineart.html, plan 30) in headless Chromium.

Not part of the pytest suite. Sections (all by default, the ones that can run):

- backend: the page with `card-straightener webapp`: opening a card, a moving slider, presets, undo, the
  steps, the frame of the art window, views, layers, saving (the PNG equals Python's drawing), a click on
  an object (only with the model SlimSAM in .models/), the phone width, the restored settings.
- analysis: the mode Analysis, and Save: Picture as shown.
- numbers: colour by numbers, also with the backend: palettes of pens from the backend and from a file, the window
  with a palette, pens that somebody does not own, poor matches, the saved page.
- settings: as a file and with a kept drawing.
- presets: named presets (plan 50).
- measuring: the measuring tools (plan 36): both pictures of Side by side, a part of the card, no marks while measuring.
- static: the build on a plain server, computing in the browser. The question before the download, the
  drawing (compared with Python and the same models), SVG, the models dialog. Needs
  `uv run scripts/build_offline.py && npm run build`.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_lineart.py [--synthetic | --image examples/SM9_EN_53.png] [--sections backend] [--shots DIR]
"""

from __future__ import annotations

import argparse
import hashlib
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
    page.click('.step-strip [data-step="card"]')
    page.select_option('[data-role="window"]', "art")
    page.keyboard.press("7")
    wait_drawn(page, "CS.lineart.shown === 'result' && CS.lineart.info.window[0] > 0")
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
    """Colour by numbers (step 8) with the palettes of the backend and of a file."""
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    page.click('[data-preset="simple"]')
    wait_drawn(page, "CS.lineart.settings.colors === 8")
    reference = Lineart(load_image(image).bgr)
    choose(page, "save", "numbers.png")
    check("numbers: cannot be saved while it is off, its settings open", state(page, "shown") == "numbers" and page.locator('details[data-step="numbers"]').evaluate("(e) => e.open"))
    check("numbers: they are disabled until it is switched on", page.is_disabled('[data-role="palette"]') and not page.is_disabled('[name="numbers"]'))
    page.check('[name="numbers"]')
    page.click('.step-strip [data-step="card"]')
    check("numbers: another step while they are drawn ends the busy sign", wait_drawn(page, "CS.lineart.shown === 'card'"))
    page.keyboard.press("8")
    check("numbers: colour by numbers, with a picture in the strip", wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.pictures.includes('numbers')")
          and page.evaluate("() => { const c = document.querySelector('.step-strip [data-thumb=\"numbers\"]'); return c.width === 200 && c.height !== 200; }"))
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
    check("numbers: poor matches are marked and named", "poor" in state(page, "pictures") and "No good match" in page.inner_text('[data-role="note-numbers"]'))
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
    check("numbers: colours can join within the lines, the page stays in view", wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.settings.join_colors === 60 && CS.lineart.pictures.includes('numbers')") and not np.array_equal(saved_page(), plain))
    page.click('[data-reset="join_colors"]')
    check("numbers: and back", wait_drawn(page, "CS.lineart.settings.join_colors === 0 && CS.lineart.pictures.includes('numbers')") and np.array_equal(saved_page(), plain))
    page.select_option('[name="pens_only"]', "paint")
    check("numbers: painting only with the pens", wait_drawn(page, "CS.lineart.settings.pens_only && new Set(CS.lineart.legend.colors.map((c) => c.pen)).size === CS.lineart.legend.colors.length"))

    # the backend's palette loaded from a file as well: one entry; another one with its name: a second, marked
    listed = lambda: [o.strip() for o in page.locator('[data-role="palette"] option').all_inner_texts() if "Test pens" in o]  # noqa: E731
    page.set_input_files('[data-role="palette-file"]', files=[{"name": "same.json", "mimeType": "application/json", "buffer": json.dumps(PALETTE).encode()}])
    page.locator(".toast", has_text="is in the list already").wait_for()
    wait_drawn(page, "CS.lineart.legend")  # it is chosen again, so the page is drawn again; the window needs its legend
    check("numbers: the same palette from a file is listed once", listed() == ["Test pens"] and state(page, "settings.palette") == "test", str(listed()))
    page.evaluate("(p) => CS.lineart.palettes.load(JSON.stringify(p))", PALETTE | {"colors": PALETTE["colors"][:3]})
    page.click("[data-show-palette]")
    page.keyboard.press("Escape")
    page.wait_for_function("() => document.querySelector('[data-role=\"palette\"]').textContent.includes('(in this browser)')")
    check("numbers: another one with the same name is marked", listed() == ["Test pens", "Test pens (in this browser)"], str(listed()))
    page.evaluate("() => CS.lineart.palettes.remove('file:Test pens')")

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
          and "not here" in page.inner_text('[data-role="note-numbers"]'))

    page.select_option('[data-role="palette"]', "names")
    check("numbers: colour names", wait_drawn(page, "CS.lineart.settings.palette === 'names'") and page.locator("[data-show-palette]").is_hidden())
    names = [t for t in ElementTree.fromstring(saved(page, "numbers.svg")[1]).itertext() if any(c.isalpha() for c in t)]
    check("numbers: and the names are in the saved legend", len(names) >= 2, str(names))

    # the next card and the next visit: a ticked box always shows its page
    page.keyboard.press("1")
    page.set_input_files('[data-role="file"]', str(image))
    check("numbers: they show for the next card too", wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.legend"))
    page.keyboard.press("8")  # opens its settings again
    page.uncheck('[name="numbers"]')
    check("numbers: switched off, the result shows", wait_drawn(page, "!CS.lineart.settings.numbers") and state(page, "shown") == "result")
    page.check('[name="numbers"]')
    wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.legend")
    page.check('[name="painted"]')
    wait_drawn(page, "CS.lineart.settings.painted")
    page.reload()
    page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
    check("numbers: off at the next visit, the palette is kept", not state(page, "settings.numbers") and not page.is_checked('[name="numbers"]') and state(page, "settings.palette") == "names")
    check("numbers: that it is coloured in is kept, too", state(page, "settings.painted") is True)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    page.keyboard.press("8")  # opens its settings
    page.check('[name="numbers"]')
    check("numbers: one tick shows the legend", wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.legend"))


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
    check("settings: they come back, with marks and frame, and the page by numbers is shown", wait_drawn(page, "CS.lineart.settings.colors === 8 && CS.lineart.settings.marks.length === 1 && CS.lineart.settings.window[3] === 0.6 && CS.lineart.shown === 'numbers'"), str(state(page, "settings")))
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


def presets(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """Named presets: what they hold and leave alone, one step of undo, stacking, pens, a file. The window itself is checked with the gallery."""
    window, menu = page.locator("dialog[open] .presets"), page.locator("dialog[open] .combo-button__menu:not([hidden])")
    row = lambda name: window.locator(".presets__row", has=page.locator(".presets__name", has_text=name))  # noqa: E731
    says = lambda text: page.locator(".toast", has_text=text).last.wait_for(timeout=30_000) is None  # noqa: E731

    def keep(name: str, view: bool = False) -> None:
        page.keyboard.press("r")
        window.locator('[data-panel-action="save"]').click()
        page.fill('dialog[open] [name="name"]', name)
        page.set_checked('dialog[open] [name="view"]', view)
        page.click('dialog[open] [value="ok"]')
        row(name).wait_for()

    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    check("presets: the window opens without a card", page.keyboard.press("r") is None and window.count() == 1 and "Simple" in window.inner_text())
    page.keyboard.press("Escape")
    long_name = "a card with a very long name, as phones and shops like to give them.png"
    page.set_input_files('[data-role="file"]', {"name": long_name, "mimeType": "image/png", "buffer": image.read_bytes()})
    wait_drawn(page)
    choose(page, "overlay", "spiral")  # its list stays open, and the button Mirror comes
    page.keyboard.press("Escape")
    choose(page, "view", "light")  # the longest labels
    choose(page, "mirror", "y")
    words = lambda: page.locator('.toolbar [data-combo="mirror"] .combo-button__words').is_visible()  # noqa: E731
    page.set_viewport_size({"width": 1400, "height": 760})
    page.wait_for_function("() => !document.querySelector('.toolbar--tight')")
    check("presets: with room, Mirror says it in words", words())
    page.set_viewport_size({"width": 1280, "height": 760})
    page.evaluate("() => { document.documentElement.style.setProperty('--font', '\"DejaVu Sans\", Verdana, sans-serif'); dispatchEvent(new Event('resize')); }")  # a wide one, as in CI: other computers have other fonts
    fits = page.evaluate("() => { const t = document.querySelector('.toolbar'); return [t.scrollWidth, t.clientWidth, !document.querySelector('[data-combo=mirror]').hidden]; }")
    check("presets: the toolbar still fits, with a long name, the longest view and Mirror", fits[0] <= fits[1] and fits[2] and not words(), str(fits))
    page.evaluate("() => document.documentElement.style.removeProperty('--font')")
    page.evaluate("() => dispatchEvent(new Event('resize'))")
    choose(page, "mirror", "off")
    choose(page, "view", "result")

    if shots:
        page.locator(".toolbar").screenshot(path=str(shots / "lineart-toolbar.png"))

    # what a preset holds
    mark, frame = {"kind": "remove", "x": 0.4, "y": 0.4}, [0.1, 0.1, 0.9, 0.6]
    base = {"app": "lineart", "settings": {"colors": 9, "gap": 3, "window": frame, "marks": [mark]}, "sha256": hashlib.sha256(image.read_bytes()).hexdigest(), "name": long_name, "size": [1, 1], "maker": {}}
    page.set_input_files('[data-role="file"]', {"name": "mine.json", "mimeType": "application/json", "buffer": json.dumps(base).encode()})
    wait_drawn(page, "CS.lineart.settings.colors === 9 && CS.lineart.settings.marks.length === 1")
    choose(page, "view", "colors")
    keep("Calm", view=True)
    text = row("Calm").inner_text()
    check("presets: the row says what is changed", all(t in text for t in ("2 changed", "with view", "in use", "Close gaps", "3 px", "Colours and lines", "Golden spiral")) and "Part of the card" not in text, text)
    parts = row("Calm").locator(".presets__values tbody")
    line = parts.last.evaluate("e => getComputedStyle(e).borderTopWidth")
    check("presets: a line between the settings and what is shown", parts.count() == 2 and "Close gaps" in parts.first.inner_text() and "Golden spiral" in parts.last.inner_text() and line == "1px", line)
    if shots:
        page.screenshot(path=str(shots / "lineart-presets.png"))

    # Reset all, and back
    window.locator('[data-panel-action="reset"]').click()
    here = "CS.lineart.settings.marks.length === 1 && CS.lineart.settings.window[3] === 0.6"
    check("presets: Reset all keeps the marks and the frame of the card", wait_drawn(page, f"CS.lineart.settings.colors === 14 && CS.lineart.settings.gap === 6 && {here}"), str(state(page, "settings")))
    page.keyboard.press("Control+z")
    check("presets: it is one step of undo", wait_drawn(page, f"CS.lineart.settings.colors === 9 && CS.lineart.settings.gap === 3 && {here}"), str(state(page, "settings")))
    page.keyboard.press("Control+y")
    choose(page, "view", "result")
    page.keyboard.press("r")
    row("Calm").locator('[data-panel-action="apply"]').click()
    check("presets: Apply sets the settings and the view, the card keeps its marks and its frame", says("Applied Calm. Undo brings back")
          and wait_drawn(page, f"CS.lineart.settings.colors === 9 && CS.lineart.view === 'colors' && {here}"), str(state(page, "settings")))
    page.hover('[data-action="presets"]')
    check("presets: the tooltip names the one in use", "In use: Calm" in (page.get_attribute('[data-action="presets"]', "title") or ""))

    # one on top of the other: Calm has not changed the detail
    page.click('[data-preset="simple"]')
    wait_drawn(page, "CS.lineart.settings.colors === 8")
    page.keyboard.press("r")
    row("Calm").locator('[data-panel-action="how"]').click()
    menu.locator('[data-value="changed"]').click()
    check("presets: only the changed settings, on top of others", wait_drawn(page, "CS.lineart.settings.colors === 9 && CS.lineart.settings.gap === 3 && CS.lineart.settings.detail_subject === 0 && CS.lineart.settings.min_area === 2400"), str(state(page, "settings")))

    # pens, and a browser that does not have them
    page.set_input_files('[data-role="palette-file"]', {"name": "own.json", "mimeType": "application/json", "buffer": json.dumps(PALETTE | {"name": "Own pens", "colors": PALETTE["colors"][:3]}).encode()})
    wait_drawn(page, "CS.lineart.settings.palette === 'file:Own pens' && CS.lineart.legend")
    keep("With pens")
    check("presets: the pens are named", "Own pens (3 pens)" in row("With pens").inner_text(), row("With pens").inner_text())
    row("With pens").locator('[data-panel-action="more"]').click()
    with page.expect_download() as got:
        menu.locator('[data-value="file"]').click()
    data = Path(got.value.path()).read_bytes()
    page.keyboard.press("Escape")
    page.evaluate("() => localStorage.clear()")
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', [{"name": image.name, "mimeType": "image/png", "buffer": image.read_bytes()}, {"name": "pens-preset.json", "mimeType": "application/json", "buffer": data}])
    check("presets: a file dropped with a card goes into the list, and the card opens", says("Added the preset With pens") and wait_drawn(page, "CS.lineart.settings.colors === 14"))
    page.keyboard.press("r")
    row("With pens").locator('[data-panel-action="apply"]').click()
    check("presets: pens that are not here become a palette, and the page by numbers is shown", says("Its pens are here now as the palette Own pens")
          and wait_drawn(page, "CS.lineart.settings.numbers && CS.lineart.shown === 'numbers' && CS.lineart.legend && CS.lineart.palettes.pens(CS.lineart.settings.palette).length === 3"), str(state(page, "settings")))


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


def analysis(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """The mode Analysis: it shares the card and the part of it, and leaves the drawing alone. And Picture as shown, in both modes."""
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    mode = lambda name: page.click(f'[data-role="mode"] [data-value="{name}"]')  # noqa: E731
    shown = lambda sel: page.locator(sel).first.is_visible()  # noqa: E731
    card = Image.open(image).convert("RGBA")
    card = np.asarray(Image.alpha_composite(Image.new("RGBA", card.size, "white"), card).convert("RGB")).astype(int)  # the corners of a scan can be clear; it lies on white

    # Picture as shown: two pictures beside each other
    choose(page, "view", "side")
    wait_drawn(page, "CS.lineart.view === 'side'")
    page.wait_for_function("() => CS.lineart.pictures.includes('art')")
    name, data = saved(page, "shown.png")
    wide, one = Image.open(io.BytesIO(data)), state(page, "info.size")
    check("analysis: Picture as shown saves both pictures of Side by side", name == f"{image.stem}-shown.png" and wide.width > 2 * one[0] and abs(wide.height - one[1]) <= 1, f"{name} {wide.size} {one}")
    choose(page, "view", "result")

    # the other mode: its own strip, panel and buttons
    before = state(page, "settings")
    mode("analysis")
    page.wait_for_function("() => CS.lineart.mode === 'analysis' && document.querySelector('[data-role=\"mode\"] [data-value=\"analysis\"]').ariaChecked === 'true'")
    check("analysis: the strip and the panel change", shown('.step-strip [data-study="card"]') and not shown('.step-strip [data-step="card"]')
          and shown('[data-role="study-settings"]') and not shown('[data-role="settings"]') and not shown('[data-tab-button="layers"]'))
    frame, label = page.locator('.step-strip [data-study="card"]').bounding_box(), page.locator('.step-strip [data-study="card"] span').bounding_box()
    check("analysis: a single picture does not stretch over the strip", frame["height"] <= 147 and 0 <= frame["y"] + frame["height"] - label["y"] - label["height"] < 12, f"{frame} {label}")
    check("analysis: what belongs to the drawing is hidden", not any(shown(s) for s in ('[data-combo="view"]', '[data-combo="click"]')))
    page.keyboard.press("v")
    page.keyboard.press("k")
    box = page.locator('[data-role="canvas"]').bounding_box()
    page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2})
    page.wait_for_function("() => document.querySelector('.toolbar [data-combo=\"pick\"]').textContent.includes('Off')")
    check("analysis: K switches the pipette off, and then a click picks nothing", state(page, "colors.picks.length") == 0)
    page.keyboard.press("k")
    page.wait_for_function("() => document.querySelector('.toolbar [data-combo=\"pick\"]').textContent.includes('Pick a colour')")
    page.locator('[data-role="canvas"]').click(position={"x": box["width"] / 2, "y": box["height"] / 2})
    page.wait_for_function("() => CS.lineart.colors.picks.length === 1")
    page.click('[data-remove="0"]')
    page.click('[data-tab-button="settings"]')
    check("analysis: a click sets no mark, and the keys of the drawing do nothing", state(page, "settings") == before and state(page, "view") == "result" and page.locator("dialog[open]").count() == 0)
    name, data = saved(page, "shown.png")
    check("analysis: the card is saved as it is", (got := np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).astype(int)).shape == card.shape and abs(got - card).max() <= 1, name)  # 1: rounding of half clear pixels
    check("analysis: the save button does what the mode shows", "Picture as shown" in page.inner_text('[data-combo="save"] [data-role="main"]'))
    # the long list of Save has headings, tooltips, and a subtitle only where the name needs one
    page.click('.toolbar [data-combo="save"] [data-role="toggle"]')
    menu = page.locator(".combo-button__menu:not([hidden])")
    if shots:
        page.screenshot(path=str(shots / "lineart-save.png"))
    heads, entries = menu.locator(".combo-button__heading").all_text_contents(), menu.locator("[data-value]")
    check("save: the list has headings", heads == ["Drawing", "Shading and composition", "Colour analysis", "This page"] and entries.count() == 18, f"{heads} {entries.count()}")
    noted = entries.evaluate_all("(list) => list.filter((e) => e.querySelector('.combo-button__option-text')).map((e) => e.dataset.value)")
    check("save: tooltips, and subtitles only where needed", entries.evaluate_all("(list) => list.every((e) => e.title)") and noted == ["light.png", "study_planes.png", "picks.json", "shown.png", "settings"], str(noted))
    aligned = """(list) => list.every((e) => { const at = (n) => { const r = document.createRange(); r.selectNodeContents(n); return [...r.getClientRects()].map((x) => x.left); };
        const text = e.querySelector('.combo-button__option-text'); return !text || at(text).every((x) => Math.abs(x - at(e.querySelector('.combo-button__option-label').lastChild)[0]) < 1); })"""
    check("save: every line of a subtitle starts below the name", entries.evaluate_all(aligned))
    menu.evaluate("(m) => m.scrollTo(0, m.scrollHeight)")
    box, last, size = menu.bounding_box(), entries.last.bounding_box(), menu.evaluate("(m) => [m.scrollHeight, m.clientHeight]")
    check("save: the last entry can be reached", box["y"] >= 0 and box["y"] + box["height"] <= 760 and last["y"] + last["height"] <= box["y"] + box["height"] + 1, f"{box} {last} {size}")
    page.keyboard.press("Escape")
    if shots:
        page.screenshot(path=str(shots / "lineart-analysis.png"))

    # the part of the card counts for both
    page.select_option('[data-role="study-window"]', "hand")
    check("analysis: the part of the card is shared", wait_drawn(page, "Array.isArray(CS.lineart.settings.window)") and page.input_value('[data-role="window"]') == "hand" and state(page, "mode") == "analysis")

    # the layout of the card as flat areas, always of the full card; the art as it was set by hand
    page.keyboard.press("2")
    drawn = "CS.lineart.study === 'layout' && CS.lineart.pictures.includes('layout')"
    check("analysis: the card layout", wait_drawn(page, drawn) and shown('details[data-study="layout"] .color-key') and shown('[name="study_names"]'))
    named = Image.open(io.BytesIO(saved(page, "layout.png")[1])).convert("RGB")
    check("analysis: it has the shape of the card", abs(named.width / named.height - card.shape[1] / card.shape[0]) < 0.01 and named.height == 1400, str(named.size))
    name, data = saved(page, "layout.svg")
    check("analysis: the card layout as SVG", name.endswith("-card-layout.svg") and b'<rect id="card"' in data and b'<rect id="art"' in data)
    if shots:
        page.screenshot(path=str(shots / "lineart-card-layout.png"))
    # its kinds: highlighted while pointed at, hidden with a click
    kind = lambda k: page.locator(f'.color-key [data-kind="{k}"]')  # noqa: E731
    bright = "() => { const c = document.querySelector('[data-role=\"canvas\"]'), p = CS.lineart.stage.place(0, 0.5, 0.95), k = c.width / c.clientWidth; return c.getContext('2d').getImageData(Math.round(p.x * k), Math.round(p.y * k), 1, 1).data[0]; }"
    before = page.evaluate(bright)
    kind("art").hover()
    page.wait_for_function("() => CS.lineart.layoutCover")
    page.wait_for_function(f"() => ({bright})() < {before} / 2")
    check("analysis: pointing at a kind of area highlights it", True)
    kind("stamp").hover()
    page.wait_for_function("() => !CS.lineart.layoutCover")
    check("analysis: a kind that the card does not have darkens nothing", True)
    kind("art").click()
    check("analysis: a click hides a kind", wait_drawn(page, f"CS.lineart.settings.study_hidden.join() === 'art' && {drawn}") and kind("art").get_attribute("aria-pressed") == "false" and b'id="art"' not in saved(page, "layout.svg")[1])
    page.click('.combo-button[data-history="undo"] [data-role="toggle"]')
    check("analysis: the undo list says so", page.locator('.combo-button__menu:not([hidden]) .combo-button__option').first.inner_text().startswith("card layout: art hidden") and page.locator('.combo-button__menu:not([hidden]) .menu-icon').first.is_visible())
    page.keyboard.press("Escape")
    page.click("[data-kinds-all]")
    check("analysis: all kinds shown again", wait_drawn(page, f"!CS.lineart.settings.study_hidden.length && {drawn}") and not shown("[data-kinds-all]"))
    page.uncheck('[name="study_names"]')
    wait_drawn(page, f"CS.lineart.settings.study_names === false && {drawn}")
    plain = Image.open(io.BytesIO(saved(page, "layout.png")[1])).convert("RGB")
    check("analysis: without the names", plain.size == named.size and len(plain.getcolors(1 << 20)) < len(named.getcolors(1 << 20)))
    page.keyboard.press("1")
    page.keyboard.press("Control+z")
    check("analysis: undo shows the picture that it changes", wait_drawn(page, f"CS.lineart.settings.study_names && {drawn}"))

    # the composition: planes, basic shapes and main lines of the part that is drawn, each with its settings
    x0, y0, x1, y1 = state(page, "info.study_window")
    ratio = (x1 - x0) * card.shape[1] / ((y1 - y0) * card.shape[0])
    for key, study, part, label in (("4", "planes", "study_planes", "planes"), ("5", "shapes", "study_shapes", "basic-shapes"), ("6", "mainlines", "study_lines", "main-lines")):
        page.keyboard.press(key)
        there = f"CS.lineart.study === '{study}' && CS.lineart.pictures.includes('{part}')"
        seen = wait_drawn(page, there) and shown(f'details[data-study="{study}"] .setting')
        name, data = saved(page, f"{part}.png")
        image_ = Image.open(io.BytesIO(data))
        check(f"analysis: {study}", seen and name.endswith(f"-{label}.png") and abs(image_.width / image_.height - ratio) < 0.03, f"{name} {image_.size} {ratio:.3f}")
        strip, chosen = page.locator('.step-strip:visible').first.bounding_box(), page.locator(f'.step-strip:visible [data-study="{study}"]').first.bounding_box()
        check(f"analysis: the strip scrolls to {study}", chosen["y"] >= strip["y"] - 1 and chosen["y"] + chosen["height"] <= strip["y"] + strip["height"] + 1)
        if shots:
            page.screenshot(path=str(shots / f"lineart-{study}.png"))
    greys = lambda: len({c for _, c in Image.open(io.BytesIO(saved(page, "study_planes.png")[1])).convert("RGB").getcolors(1 << 20)})  # noqa: E731
    page.keyboard.press("4")
    slide(page, "study_planes", 2)
    check("analysis: the number of planes", wait_drawn(page, "CS.lineart.settings.study_planes === 2 && CS.lineart.study === 'planes' && CS.lineart.pictures.includes('study_planes')") and greys() <= 2)
    page.keyboard.press("1")
    page.keyboard.press("Control+z")
    check("analysis: undo shows the planes", wait_drawn(page, "CS.lineart.settings.study_planes === 4 && CS.lineart.study === 'planes'"))
    page.keyboard.press("1")
    page.wait_for_function("() => CS.lineart.study === 'card'")


    # guides over the picture: in the list of the eye, on the art, also in Picture as shown
    plain = np.asarray(Image.open(io.BytesIO(saved(page, "shown.png")[1])).convert("RGB")).astype(int)
    entry = lambda v: page.locator(f'.combo-button__menu:not([hidden]) [data-value="{v}"]')  # noqa: E731
    check("guides: no mirror button without a guide", not shown('[data-combo="mirror"]'))
    page.click('[data-combo="overlay"] [data-role="toggle"]')
    entry("thirds").click()
    page.wait_for_function("() => CS.lineart.guides.join() === 'thirds'")
    mirror_off = page.locator('[data-combo="mirror"] [data-role="main"]')
    page.wait_for_function("() => { const b = document.querySelector('[data-combo=\"mirror\"]'); return !b.hidden && b.querySelector('button').disabled; }")
    check("guides: thirds look the same mirrored, so the button is greyed out", mirror_off.is_disabled())
    lined = np.asarray(Image.open(io.BytesIO(saved(page, "shown.png")[1])).convert("RGB")).astype(int)
    h, w = plain.shape[:2]
    x0, y0, x1, y1 = state(page, "info.study_window")
    at_x, at_y = round(w * (x0 + (x1 - x0) / 3)), round(h * (y0 + (y1 - y0) / 2))
    red = lined[at_y, at_x - 2:at_x + 3]
    changed = np.argwhere(abs(lined - plain).max(2) > 40)
    check("guides: Picture as shown has them, on the art", (red[:, 0] - red[:, 1]).max() > 100 and changed[:, 1].min() >= w * x0 - 6 and changed[:, 0].max() <= h * y1 + 6, f"{red.tolist()} {changed.min(0)} {changed.max(0)}")
    if not entry("spiral").is_visible():
        page.click('[data-combo="overlay"] [data-role="toggle"]')
    entry("thirds").click()
    entry("spiral").click()
    page.wait_for_function("() => CS.lineart.guides.join() === 'spiral'")
    page.keyboard.press("Escape")
    if shots:
        page.wait_for_timeout(200)
        page.screenshot(path=str(shots / "lineart-guides.png"))
    seen = []
    for _ in range(4):
        page.click('[data-combo="mirror"] [data-role="main"]')
        seen.append(state(page, "mirrors.spiral || 'off'"))
    check("guides: Mirror goes through its four ways", seen == ["x", "y", "both", "off"], str(seen))
    # each guide is mirrored for itself: the button is for the one switched on last
    page.click('[data-combo="mirror"] [data-role="main"]')
    page.click('[data-combo="overlay"] [data-role="toggle"]')
    entry("curve").click()
    page.wait_for_function("() => /^Mirror S-curve/.test(document.querySelector('[data-combo=\"mirror\"] [data-role=\"main\"]').title)")
    page.keyboard.press("Escape")
    page.click('[data-combo="mirror"] [data-role="main"]')
    page.click('[data-combo="mirror"] [data-role="main"]')
    check("guides: Mirror changes only the last one", state(page, "mirrors") == {"spiral": "x"}, str(state(page, "mirrors")))
    page.click('[data-combo="mirror"] [data-role="main"]')
    check("guides: each with its own mirroring", state(page, "mirrors") == {"spiral": "x", "curve": "x"}, str(state(page, "mirrors")))
    check("guides: the settings file has both", json.loads(saved(page, "settings")[1])["view"]["mirrors"] == {"spiral": "x", "curve": "x"})
    page.click('[data-combo="overlay"] [data-role="toggle"]')
    entry("curve").click()
    page.wait_for_function("() => /^Mirror golden spiral: Left/.test(document.querySelector('[data-combo=\"mirror\"] [data-role=\"main\"]').title)")
    page.keyboard.press("Escape")
    for _ in range(3):
        page.click('[data-combo="mirror"] [data-role="main"]')
    check("guides: the one before takes over", state(page, "mirrors") == {"curve": "x"}, str(state(page, "mirrors")))
    page.keyboard.press("h")
    page.wait_for_function("() => !CS.lineart.picksShown")
    hidden = np.asarray(Image.open(io.BytesIO(saved(page, "shown.png")[1])).convert("RGB")).astype(int)
    check("guides: H hides them", (hidden == plain).all())
    page.keyboard.press("h")
    page.wait_for_function("() => CS.lineart.picksShown")
    check("guides: they are in the settings file", json.loads(saved(page, "settings")[1])["view"] == {"mode": "analysis", "study": "card", "guides": ["spiral"], "mirrors": {}})
    page.click('[data-combo="overlay"] [data-role="toggle"]')
    entry("spiral").click()
    page.wait_for_function("() => !CS.lineart.guides.length")
    page.keyboard.press("Escape")

    name, data = saved(page, "settings")
    record = json.loads(data)
    check("analysis: the mode is in the settings file", record["view"] == {"mode": "analysis", "study": "card"}, str(record.get("view")))

    # back, with the key; the other mode shows what it had
    page.keyboard.press("a")
    page.wait_for_function("() => CS.lineart.mode === 'lineart'")
    check("analysis: A goes back to the drawing", state(page, "shown") == "result" and shown('[data-combo="view"]') and "PNG" in page.inner_text('[data-combo="save"] [data-role="main"]'))
    give = lambda r: page.set_input_files('[data-role="file"]', files=[{"name": "s.json", "mimeType": "application/json", "buffer": json.dumps(r).encode()}])  # noqa: E731
    give(record | {"sha256": "0" * 64, "name": "other.png"})
    page.locator(".toast", has_text="Left out").first.wait_for()
    wait_drawn(page)
    check("analysis: settings of another card keep the mode", state(page, "mode") == "lineart")
    give(record)
    check("analysis: those of this card bring it back", wait_drawn(page, "CS.lineart.mode === 'analysis'"))
    give({k: v for k, v in record.items() if k != "view"})
    check("analysis: older settings belong to a drawing", wait_drawn(page, "CS.lineart.mode === 'lineart'"))

    # phone, and the next visit
    mode("analysis")
    check("analysis: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    page.set_viewport_size({"width": 390, "height": 780})
    page.click('[data-tab-button="steps"]')
    check("analysis: on a phone the pictures are a tab", page.inner_text('[data-tab-button="steps"]') == "Pictures" and page.locator('.side-panel [data-study="card"].step-strip__step').is_visible())
    if shots:
        page.screenshot(path=str(shots / "lineart-analysis-phone.png"))
    page.set_viewport_size({"width": 1280, "height": 760})
    page.reload()
    page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
    check("analysis: the mode is kept for the next visit", state(page, "mode") == "analysis" and shown('.step-strip [data-study="card"]'))


def color_card(path: Path) -> Path:
    """A flat card with colours at known places: a red block with a thin line, a block of black and white dots, and clear corners."""
    img = np.full((670, 480, 4), (200, 180, 60, 255), np.uint8)
    img[60:260, 40:220] = (200, 30, 30, 255)
    img[300, 40:440] = (200, 30, 30, 255)  # a fringe
    yy, xx = np.mgrid[60:260, 260:440]
    img[60:260, 260:440, :3] = np.where((xx + yy)[..., None] % 2, 255, 0)
    img[400:600, 40:440] = (30, 60, 200, 255)
    img[620:, 440:] = 0
    Image.fromarray(img).save(path)
    return path


def pipette(page: Page, url: str, _image: Path, shots: Path | None) -> None:
    """Analysis: picking colours, what is told about them, statistics, highlighting, and saving."""
    with tempfile.TemporaryDirectory() as tmp:
        image = color_card(Path(tmp) / "colors.png")
        page.goto(url)
        page.wait_for_selector(".backend-group--connected", timeout=20_000)
        page.set_input_files('[data-role="file"]', str(image))
        wait_drawn(page)
        page.click('[data-role="mode"] [data-value="analysis"]')

        def holds(js: str) -> bool:
            """Waits until `js` holds and is drawn: the panel follows the state in the next animation frame."""
            page.wait_for_function(f"() => {{ const c = CS.lineart.colors; return {js}; }}", timeout=10_000)
            page.after_action()
            return True

        shown = lambda sel: page.locator(sel).first.is_visible()  # noqa: E731
        tab = lambda name: page.click(f'[data-tab-button="{name}"]')  # noqa: E731
        text = lambda sel: page.locator(sel).first.inner_text()  # noqa: E731

        def spot(u: float, v: float) -> tuple[float, float]:
            box, p = page.locator('[data-role="canvas"]').bounding_box(), page.evaluate("([u, v]) => CS.lineart.stage.place(0, u, v)", [u, v])
            return box["x"] + p["x"], box["y"] + p["y"]

        # a click picks; the tab Colours tells about it
        page.mouse.move(*spot(0.25, 0.2))
        check("pipette: the loupe names the colour", holds("document.querySelector('.loupe--visible') && document.querySelector('.pick-label').textContent.startsWith('#c81e1e red')"))
        page.mouse.click(*spot(0.25, 0.2))
        check("pipette: a click picks the colour and shows it", holds("c.picks.length === 1 && c.picks[0].rgb.join() === '200,30,30'") and shown('[data-role="colors"]') and "#c81e1e" in text(".picked-color") and "200, 30, 30" in text(".picked-color"))
        check("pipette: no strip for a single colour", not shown('[data-role="colors"] .pick-strip'))
        page.mouse.click(*spot(0.73, 0.24))
        check("pipette: dots are mixed as light, and reported", holds("c.picks.length === 2 && c.picks[1].parts") and all(180 < v < 196 for v in state(page, "colors.picks[1].rgb")) and "Mixed area" in text('[data-role="pick"]'), str(state(page, "colors.picks[1].rgb")))
        page.mouse.click(*spot(0.5, 0.75))
        page.mouse.click(*spot(0.97, 0.97))
        page.locator(".toast", has_text="clear").first.wait_for()
        check("pipette: nothing is picked where the card is clear", state(page, "colors.picks.length") == 3)
        if shots:
            page.mouse.move(*spot(0.3, 0.42))
            page.screenshot(path=str(shots / "lineart-colors.png"))

        # going through them, and the sampled area
        page.keyboard.press("ArrowLeft")
        page.keyboard.press("ArrowLeft")
        check("pipette: the arrow keys go through the colours", holds("c.current === 0") and shown('[data-role="colors"] .pick-strip'))
        page.mouse.click(*spot(0.5, 0.75))
        check("pipette: a click on a marker chooses it", holds("c.current === 2 && c.picks.length === 3"))
        before = state(page, "colors.area")
        page.mouse.move(*spot(0.25, 0.3))
        page.keyboard.down("Shift")
        page.mouse.wheel(0, -120)
        page.keyboard.up("Shift")
        check("pipette: Shift and the wheel change the area of the next colours only, and do not zoom", holds(f"c.area > {before} && c.picks[2].d === {before}") and page.evaluate("document.querySelector('.pick-label').textContent").endswith(f" {state(page, 'colors.area')} px") and page.evaluate("CS.lineart.stage.shown.a.y") > 0)
        kept = state(page, "colors.area")
        page.mouse.move(*spot(0.5, 0.75))
        page.keyboard.down("Shift")
        page.mouse.wheel(0, -120)
        page.keyboard.up("Shift")
        check("pipette: over the marker of the chosen colour they change that one", holds(f"c.picks[2].d > {before} && c.area === {kept}") and f"area {state(page, 'colors.picks[2].d')} px" in text(".pick-label") and shown(".loupe--visible"))
        page.mouse.move(*[v + 2 for v in spot(0.5, 0.75)])
        stays = shown(".loupe--visible")
        page.mouse.move(*spot(0.3, 0.5))
        page.mouse.move(*spot(0.5, 0.75))
        check("pipette: the loupe shows that until the pointer leaves the marker", stays and not shown(".loupe--visible"))
        slide(page, "colors-area", 0)
        output = '.setting:has([name="colors-area"]) output'
        check("pipette: the slider changes the chosen colour only, down to one pixel", holds("c.picks[2].d === 1 && c.area > 1") and text(output) == "1 px" and "Of colour 3" in text('[data-role="area-note"]'))
        page.focus('[name="colors-area"]')
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowRight")
        check("pipette: the slider keeps its place where several places are the same area", page.input_value('[name="colors-area"]') == "2")
        page.click('[data-role="colors"] [data-deselect]')
        check("pipette: a colour can be deselected", holds("c.current === -1 && c.picks.length === 3") and "pick next" in text('[data-role="area-note"]') and not shown(".picked-color"))
        slide(page, "colors-area", 0)
        check("pipette: then the slider is for the next colours", holds(f"c.area === 1 && c.picks[0].d === {before}") and text(output) == "1 px")
        page.click('[data-role="colors"] [data-reset="colors-area"]')
        page.mouse.click(*spot(0.5, 0.75))
        chosen = holds("c.current === 2")
        page.mouse.click(*spot(0.5, 0.75))
        check("pipette: a second click on a marker deselects it", chosen and holds("c.current === -1 && c.picks.length === 3"))
        # the eye
        inside = """([u, v]) => { const c = document.querySelector('[data-role="canvas"]'), p = CS.lineart.stage.place(0, u, v), k = c.width / c.clientWidth;
          return [...c.getContext('2d').getImageData(Math.round((p.x + 11) * k), Math.round(p.y * k), 1, 1).data].join(); }"""
        ringed = page.evaluate(inside, [0.5, 0.75])
        page.keyboard.press("h")
        hidden = holds("CS.lineart.picksShown === false") and page.evaluate(inside, [0.5, 0.75])
        check("pipette: H hides the markers", hidden not in (False, ringed) and page.get_attribute('[data-action="marks-toggle"]', "aria-pressed") == "true" and state(page, "marksShown") is True)
        page.mouse.click(*spot(0.5, 0.75))
        check("pipette: a new colour shows them again", holds("CS.lineart.picksShown && c.picks.length === 4 && c.current === 3"), f"{ringed} {hidden}")
        page.click('[data-role="colors"] [data-remove="3"]')
        holds("c.current === 2")
        page.mouse.click(*spot(0.3, 0.75))
        holds("c.picks.length === 4")
        page.click(".toast:last-child .toast__button")
        check("pipette: Undo keeps what was picked since then", holds("c.picks.length === 5 && Math.abs(c.picks[3].x - c.picks[4].x) > 0.1 && c.current === 4"))
        page.click('[data-role="colors"] [data-remove="4"]')
        holds("c.picks.length === 4")
        page.click('[data-role="colors"] [data-remove="3"]')
        holds("c.current === 2")
        page.click('[data-role="colors"] [data-reset="colors-area"]')

        # comparing with pens
        page.select_option('[name="colors-compare"]', "test")
        check("pipette: the closest pens, with their match", holds("c.compare === 'test'") and "B7" in text('[data-role="pick"] .match') and "%" in text('[data-role="pick"] .match') and shown('[data-role="colors"] [data-show-pens]'), text('[data-role="pick"]'))
        page.click('[data-role="colors"] [data-show-pens]')
        page.uncheck('dialog[open] [data-pen="B7"]')
        page.click("dialog[open] .dialog__close")
        page.wait_for_function("() => !document.querySelector('[data-role=\"pick\"] .match').textContent.includes('B7')")
        check("pipette: pens without a tick do not count", True)

        # the same colour on the picture, with and without fringes
        page.locator('[data-role="colors"] [data-pick="0"]').click()
        page.check('[name="colors-same"]')
        share = 200 * 180 / (480 * 670 - 50 * 40)
        check("pipette: the same colour is highlighted, without the thin line", holds("c.mask") and abs(state(page, "colors.mask.shown") - share) < 1e-4 and state(page, "colors.mask.left") > 0.001 and "left out" in text('[data-role="colors"] [data-role="share"]'), str(state(page, "colors.mask")))
        page.uncheck('[name="colors-calm"]')
        check("pipette: with fringes all of it", holds(f"c.mask.left === 0 && c.mask.shown > {share + 0.001}"))
        page.check('[name="colors-calm"]')

        # statistics
        tab("stats")
        check("statistics: the largest main colours first", holds("!c.mask") and [t.split()[0] for t in page.locator('[data-role="main"] [data-main]').all_inner_texts()][:2] == ["#c8b43c", "#1e3cc8"], str(page.locator('[data-role="main"] [data-main]').all_inner_texts()))
        check("statistics: transparency is told", "Transparency: 0.6 %" in text('[data-role="diagrams"]'), text('[data-role="diagrams"]')[-200:])
        place = lambda: page.evaluate("document.querySelector('[data-role=\"stats\"] [data-role=\"main\"]').offsetTop")  # noqa: E731
        places = [place()]
        page.locator('[data-main="1"]').hover()
        check("statistics: pointing at a main colour shows it on the card and in the diagrams", holds("c.mask && c.peekMain === 1") and abs(state(page, "colors.mask.shown") - 200 * 400 / (480 * 670 - 2000)) < 1e-3 and "#1e3cc8 is marked" in text('[data-role="main-note"]'), str(state(page, "colors.mask")))
        places.append(place())
        page.locator('[data-main="1"]').click()
        page.mouse.move(*spot(0.5, 0.5))
        check("statistics: a click keeps it, in place of the picked colour", holds("c.pinned === 1 && c.current === -1 && c.mask"))
        page.locator('[data-role="stats"] .pick-strip [data-pick="0"]').click()
        page.mouse.move(*spot(0.5, 0.5))
        check("statistics: a picked colour takes its place, and is highlighted", holds("c.pinned === -1 && c.current === 0 && c.peek === -1 && c.mask") and abs(state(page, "colors.mask.shown") - share) < 1e-4, str(state(page, "colors.mask")))
        page.locator('[data-role="stats"] .pick-strip [data-pick="0"]').click()
        check("statistics: a second click takes the choice away", holds("c.current === -1"))
        places.append(place())
        page.locator('[data-role="picked-list"] [data-pick="0"]').hover()
        check("statistics: a picked colour has a row, too; pointing at it shows it on the card", holds("c.peek === 0 && c.current === -1 && c.mask"))
        badge = page.locator('[data-role="main"] [data-main="1"] [data-pick="2"], [data-role="main"] [data-pick]').first
        number = badge.get_attribute("data-pick")
        badge.click()
        check("statistics: so do the numbers beside the main colours", holds(f"c.current === {number} && c.pinned === -1 && c.mask"))
        badge.click()
        check("statistics: and a second click ends it", holds("c.current === -1"))
        longest = "() => { const p = document.querySelector('[data-role=\"stats\"] [data-role=\"share\"]'), was = p.textContent; p.textContent = '88.8 % of the drawn part shown, 88.8 % left out as fringes and specks.'; const top = document.querySelector('[data-role=\"stats\"] [data-role=\"main\"]').offsetTop; p.textContent = was; return top; }"
        places.append(page.evaluate(longest))
        check("statistics: the list stays in place while the texts above it change", len(set(places)) == 1, str(places))
        page.locator('[data-role="stats"] .chart__hit').first.hover()
        check("statistics: a value of a diagram is told", holds("!document.querySelector('.chart-tip').hidden && document.querySelector('.chart-tip').textContent.startsWith('Lightness 0 to 2')"))
        red = page.locator('[aria-label^="How often each value"] .chart__hit').nth(20)
        lines = "() => [...document.querySelectorAll('.chart__slice')].filter((l) => getComputedStyle(l).visibility === 'visible').length"
        before = page.evaluate(lines)
        red.hover(force=True)
        check("statistics: a line shows which values of red, green and blue are told", before == 0 and page.evaluate(lines) == 1 and "red" in text(".chart-tip"))
        if shots:
            page.screenshot(path=str(shots / "lineart-slice.png"))
        page.mouse.click(*spot(0.3, 0.3))
        check("statistics: picking stays in this tab, and darkens nothing", holds("c.picks.length === 4 && !c.mask") and shown('[data-role="stats"]'))
        if shots:
            page.screenshot(path=str(shots / "lineart-statistics.png"))
        name, data = saved(page, "stats.json")
        found = json.loads(data)["statistics"]
        check("statistics: as JSON", name == "colors-statistics.json" and abs(sum(c["share"] for c in found["colors"]) - 1) < 1e-3 and len(found["brightness"]["histogram"]) == 50)

        # the frame comes before the pipette
        tab("settings")
        page.select_option('[data-role="study-window"]', "hand")
        wait_drawn(page, "Array.isArray(CS.lineart.settings.window)")
        page.mouse.click(*spot(0.5, 0.5))
        page.wait_for_timeout(200)  # nothing to wait for: nothing may happen
        check("pipette: no colours are picked while the frame is set", state(page, "colors.picks.length") == 4 and page.is_disabled('.toolbar [data-combo="pick"] [data-role="main"]') and "Drag the frame" in text('[data-role="status"]'))
        tab("stats")
        page.select_option('[name="stats-region"]', "drawn")
        check("statistics: of the drawn part", holds("c.region === 'drawn'") and "Transparency" not in text('[data-role="diagrams"]'))
        page.mouse.click(*spot(0.5, 0.5))
        check("pipette: with another tab it works again", holds("c.picks.length === 5"))

        # Off, and removing
        choose(page, "pick", "off")
        page.mouse.click(*spot(0.6, 0.5))
        page.wait_for_timeout(200)
        check("pipette: Off", state(page, "colors.picks.length") == 5 and not shown(".loupe--visible"))
        choose(page, "pick", "pick")
        tab("colors")
        page.click('[data-role="colors"] [data-remove="all"]')
        gone = holds("c.picks.length === 0")
        page.click(".toast:last-child .toast__button")  # one from before may still be there
        check("pipette: removing can be undone", gone and holds("c.picks.length === 5"))

        # saving, and back
        name, data = saved(page, "picks.png")
        check("pipette: a colour card", name == "colors-picked-colours.png" and Image.open(io.BytesIO(data)).height > 5 * 100)
        name, data = saved(page, "picks.json")
        record = json.loads(data)
        check("pipette: the colours as JSON", [p["hex"] for p in record["picked"]][0] == "#c81e1e" and record["picked"][0]["closest"]["code"] == "R3" and len(record["view"]["picks"]) == 5, str(record.get("picked"))[:300])
        give = lambda r: page.set_input_files('[data-role="file"]', files=[{"name": "p.json", "mimeType": "application/json", "buffer": json.dumps(r).encode()}])  # noqa: E731
        page.set_input_files('[data-role="file"]', str(image))
        holds("c.picks.length === 0")
        wait_drawn(page)
        give(record | {"sha256": "0" * 64, "name": "other.png"})
        page.locator(".toast", has_text="the picked colours").first.wait_for()
        wait_drawn(page)
        check("pipette: another card's colours are left out", state(page, "colors.picks.length") == 0)
        give(record)
        check("pipette: on their card they come back", holds("c.picks.length === 5") and wait_drawn(page) and state(page, "colors.picks[0].rgb") == [200, 30, 30])

        # the library
        tab("colors")
        keep_in_library(page)
        page.goto(url.replace("lineart.html", "library.html"))
        page.wait_for_function("() => document.body.innerText.includes('picked colours')", timeout=20_000)
        item = page.evaluate("""async () => { const { appLibrary } = await import('./lib/library.js'); return (await (await appLibrary()).items()).find((i) => i.made?.kind === 'picks').id; }""")
        page.goto(f"{url}?item={item}")
        page.wait_for_function("() => window.CS?.lineart?.info", timeout=LONG)
        check("pipette: kept in the library, they open on their card", holds("c.picks.length === 5") and state(page, "mode") == "analysis" and shown('[data-role="colors"]') and state(page, "study") == "card")

        # the shown picture, on a phone with fingers
        page.keyboard.press("3")
        page.wait_for_function("() => CS.lineart.study === 'tones' && CS.lineart.pictures.includes('study_tones')")
        page.wait_for_function("() => !document.querySelector('[name=\"colors-of\"]').disabled")
        page.select_option('[name="colors-of"]', "shown")
        page.mouse.click(*spot(0.35, 0.5))
        check("pipette: the colour of the shown picture", holds("c.picks.length === 6 && c.picks[5].of === 'tones' && c.picks[5].rgb.every((v) => v === c.picks[5].rgb[0])"), str(state(page, "colors.picks")))
        page.select_option('[name="colors-of"]', "card")
        page.set_viewport_size({"width": 390, "height": 780})
        touch = page.context.new_cdp_session(page)
        page.wait_for_function("() => document.querySelector('[data-role=\"canvas\"]').clientWidth <= 390")
        (x, y), (x1, y1) = spot(0.3, 0.5), spot(0.6, 0.55)
        send = lambda kind, *points: touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": a, "y": b} for a, b in points]})  # noqa: E731
        send("touchStart", (x, y))
        for i in range(1, 5):
            send("touchMove", (x + (x1 - x) * i / 4, y + (y1 - y) * i / 4))
        up = page.locator(".loupe--visible").first.is_visible()
        still = state(page, "colors.picks.length") == 6
        send("touchEnd")
        check("pipette: a finger moves the loupe, and lets go to pick", up and still and holds("c.picks.length === 7 && Math.abs(c.picks[6].x - 0.6) < 0.02"))
        if shots:
            page.screenshot(path=str(shots / "lineart-colors-phone.png"))
        page.set_viewport_size({"width": 1280, "height": 760})


def shading(page: Page, url: str, image: Path, shots: Path | None) -> None:
    """The step Shading with its two pictures, their use in the later steps, and the tones of Analysis."""
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    page.set_input_files('[data-role="file"]', str(image))
    wait_drawn(page)
    greys = lambda data: Image.open(io.BytesIO(data)).convert("RGB").getcolors(maxcolors=1 << 24)  # noqa: E731
    on = lambda sel: page.locator(sel).is_visible()  # noqa: E731
    toolbar_view = lambda: page.inner_text('.toolbar [data-combo="view"]')  # noqa: E731
    drawing = saved(page, "result.png")[1]

    # the two pictures
    page.keyboard.press("6")
    check("shading: step 6 shows the tones", wait_drawn(page, "CS.lineart.shown === 'shading' && CS.lineart.shade === 'tones'") and "Tones" in toolbar_view() and on('details[data-step="shading"] [name="tones"]'))
    name, data = saved(page, "tones.png")
    check("shading: four greys, and nothing else", name == f"{image.stem}-tones.png" and 2 <= len(greys(data)) <= 4 and all(r == g == b for _, (r, g, b) in greys(data)), f"{name} {len(greys(data))}")
    page.select_option('[name="tone_from"]', "red")
    check("shading: greys from another way", wait_drawn(page, "CS.lineart.settings.tone_from === 'red'") and saved(page, "tones.png")[1] != data)
    page.select_option('[name="tone_from"]', "lightness")
    slide(page, "tones", 9)
    check("shading: the last position is black and white", wait_drawn(page, "CS.lineart.settings.tones === 0") and "smooth" in page.locator('.setting:has([name="tones"]) output').inner_text()
          and page.is_disabled('[name="tone_area"]') and len(greys(saved(page, "tones.png")[1])) > 8)
    page.select_option('[data-role="shade"]', "light")
    check("shading: the list above the settings changes the picture; the tones have no effect on it", wait_drawn(page, "CS.lineart.shade === 'light' && CS.lineart.pictures.includes('light')") and on('[name="light"]') and page.is_disabled('[name="tones"]'))
    slide(page, "light", 80)
    check("shading: a slider changes the picture that is shown", wait_drawn(page, "CS.lineart.settings.light === 80 && CS.lineart.pictures.includes('light')") and state(page, "shade") == "light")
    if shots:
        page.screenshot(path=str(shots / "lineart-light.png"))
    name, _ = saved(page, "light.png")
    page.select_option('[data-role="shade"]', "tones")
    check("shading: and back to the tones", wait_drawn(page, "CS.lineart.shade === 'tones'") and page.is_enabled('[name="tones"]') and not on('[name="light"]') and name == f"{image.stem}-light-and-shadow.png", name)
    check("shading: none of it changes the drawing", saved(page, "result.png")[1] == drawing)

    # in the later steps
    slide(page, "tones", 3)
    page.check('[name="tones_as_colors"]')
    check("shading: tones as colours show Colours and lines", wait_drawn(page, "CS.lineart.shown === 'result' && CS.lineart.view === 'colors' && CS.lineart.pictures.includes('colors')"))
    page.select_option('[data-role="shade"]', "light")
    check("shading: with the tones as colours, light and shadow lie on them", wait_drawn(page, "CS.lineart.shade === 'light'") and page.is_disabled('[name="light_base"]'))
    slide(page, "tones", 2)
    check("shading: and the tones can be tried there", wait_drawn(page, "CS.lineart.settings.tones === 2 && CS.lineart.pictures.includes('light')") and state(page, "shade") == "light" and page.is_enabled('[name="tones"]'))
    slide(page, "tones", 3)
    if shots:
        page.wait_for_timeout(400)
        page.screenshot(path=str(shots / "lineart-light-on-tones.png"))
    page.select_option('[data-role="shade"]', "tones")
    page.click('details[data-step="numbers"] summary')
    page.check('[name="numbers"]')
    check("shading: colour by numbers in these greys", wait_drawn(page, "CS.lineart.legend && CS.lineart.legend.colors.length <= 3"), str(state(page, "legend")))
    check("shading: the note leads to the tones", "Tones in step 6" in page.inner_text('[data-role="note-numbers"]'))
    page.uncheck('[name="tones_as_colors"]')
    wait_drawn(page, "CS.lineart.legend && CS.lineart.settings.tones_as_colors === false")
    page.select_option('[data-role="shade"]', "light")
    page.check('[name="light_on_numbers"]')
    check("shading: hints on the page of numbers", wait_drawn(page, "CS.lineart.shown === 'numbers' && CS.lineart.settings.light_on_numbers") and b"hatching" in saved(page, "numbers.svg")[1])
    if shots:
        page.screenshot(path=str(shots / "lineart-hints.png"))
    page.uncheck('[name="numbers"]')
    wait_drawn(page, "!CS.lineart.settings.numbers")

    # Analysis has tones of its own
    page.keyboard.press("a")
    page.click('.step-strip [data-study="tones"]')
    check("shading: Analysis has its own tones", wait_drawn(page, "CS.lineart.study === 'tones' && CS.lineart.pictures.includes('study_tones')") and page.input_value('[name="study_tones"]') == "4" and page.input_value('[name="tones"]') == "3")
    page.wait_for_function("""() => { const c = document.querySelector('.step-strip [data-thumb="study-tones"]'); return c.width === 200 && c.height !== 200; }""")
    copy = '[data-role="study-settings"] [data-copy-tones]'
    slide(page, "study_tones", 6)
    check("shading: trying them there leaves line art alone", wait_drawn(page, "CS.lineart.settings.study_tones === 6") and state(page, "settings.tones") == 3 and state(page, "mode") == "analysis" and on(copy))
    if shots:
        page.screenshot(path=str(shots / "lineart-analysis-tones.png"))
    page.click(copy)
    check("shading: Use in line art copies them, once", wait_drawn(page, "CS.lineart.settings.tones === 6") and state(page, "mode") == "analysis" and page.locator(copy).is_hidden())
    page.keyboard.press("Control+z")
    check("shading: undo goes to the mode where it can be seen", wait_drawn(page, "CS.lineart.settings.tones === 3 && CS.lineart.mode === 'lineart' && CS.lineart.shown === 'shading' && CS.lineart.shade === 'tones'"))
    page.keyboard.press("Control+z")
    check("shading: and back for the next one", wait_drawn(page, "CS.lineart.settings.study_tones === 4 && CS.lineart.mode === 'analysis' && CS.lineart.study === 'tones'"))
    page.keyboard.press("a")
    page.click('details[data-step="shading"] [data-copy-tones]')
    check("shading: Take from Analysis", wait_drawn(page, "CS.lineart.settings.tones === 4 && CS.lineart.shown === 'shading'"))

    # kept pictures open as they were
    ids = """async () => { const db = await new Promise((r) => { const q = indexedDB.open('cs-library'); q.onsuccess = () => r(q.result); });
      return new Promise((r) => { const q = db.transaction('items').objectStore('items').getAll(); q.onsuccess = () => r(Object.fromEntries(q.result.filter((i) => i.made).map((i) => [i.made.kind, i.id]))); }); }"""
    keep_in_library(page)
    choose(page, "view", "light")
    wait_drawn(page, "CS.lineart.shade === 'light' && CS.lineart.pictures.includes('light')")
    keep_in_library(page)
    page.keyboard.press("a")
    slide(page, "study_tones", 2)  # the same picture would be the same file, which the library has once
    wait_drawn(page, "CS.lineart.settings.study_tones === 2 && CS.lineart.pictures.includes('study_tones')")
    keep_in_library(page)
    kept = page.evaluate(ids)
    check("shading: each picture has versions of its own", set(kept) == {"tones", "light", "study_tones"}, str(kept))
    for kind, that in (("tones", "mode === 'lineart' && c.shown === 'shading' && c.shade === 'tones'"), ("light", "mode === 'lineart' && c.shown === 'shading' && c.shade === 'light'"),
                       ("study_tones", "mode === 'analysis' && c.study === 'tones'")):
        page.goto(f"{url}?item={kept.get(kind)}")
        page.wait_for_function("() => window.CS && CS.lineart", timeout=20_000)
        check(f"shading: a kept picture opens as it was ({kind})", wait_drawn(page, f"((c) => c.{that})(CS.lineart)"))


def backend(page: Page, url: str, image: Path, shots: Path | None) -> None:
    page.goto(url)
    page.wait_for_selector(".backend-group--connected", timeout=20_000)
    check("backend: nothing can be saved before a card is open", page.locator('[data-combo="save"] [data-role="main"]').is_disabled())
    page.evaluate("""() => { const l = document.querySelector('[data-role="busy"]'); window.__said = [];
        new MutationObserver(() => { if (!l.hidden && window.__said.at(-1) !== l.textContent) window.__said.push(l.textContent); })
            .observe(l, { attributes: true, childList: true, characterData: true, subtree: true }); }""")
    page.set_input_files('[data-role="file"]', str(image))
    check("backend: opening a card draws it without a question", wait_drawn(page), str(errors))
    page.wait_for_function("() => !CS.lineart.working")
    said = page.evaluate("() => window.__said")
    named = [t for t in said if t not in ("Drawing…", "Colours…")]  # the models, which CI does not have
    check("backend: the picture says what runs, with the models", said[0] == "Drawing…" and bool(named) == models.available("subject") and not any("once" in t for t in named), str(said))
    filled = page.evaluate("() => [...document.querySelectorAll('.step-strip [data-step] [data-thumb]')].filter((c) => c.width === 200 && c.height !== 200).map((c) => c.dataset.thumb)")
    # the subject needs a model (CI has none); the seventh, colour by numbers, is off
    check("backend: every step has its picture", filled == [s for s in ("card", "text", "subject", "colors", "lines", "shading", "result") if s != "subject" or "subject" in state(page, "info.pictures")], str(filled))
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
    page.click('.step-strip [data-step="text"]')
    check("backend: a click on a step shows it", state(page, "shown") == "text" and page.evaluate("() => document.querySelector('details[data-step=\"text\"]').open"))
    page.click('details[data-step="lines"] summary')
    check("backend: opening a group keeps the picture", state(page, "shown") == "text")
    slide(page, "shortest", 200)
    check("backend: a setting that the shown step does not depend on shows its own step", wait_drawn(page) and state(page, "shown") == "lines", str(state(page, "shown")))
    page.keyboard.press("7")
    check("backend: a number key shows a step", state(page, "shown") == "result")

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
        page.keyboard.press("7")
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
    page.click('.step-strip [data-step="result"]')
    coloured = ("() => { const c = document.querySelector('.step-strip [data-thumb=\"result\"]'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;"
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
    check("backend: joining colours shows the view with colours", wait_drawn(page, "CS.lineart.settings.join_colors === 50 && CS.lineart.shown === 'result' && CS.lineart.view === 'colors' && CS.lineart.pictures.includes('colors')"))
    page.click('[data-reset="join_colors"]')
    wait_drawn(page, "CS.lineart.settings.join_colors === 0")
    choose(page, "view", "result")
    page.click('[data-tab-button="layers"]')
    page.check('[data-layer="flat"] [data-role="on"]')
    check("backend: a layer of one's own is no step any more", wait_drawn(page) and page.locator("[data-step].step-strip__step--on").count() == 0)
    page.check('[data-layer="planes"] [data-role="on"]')
    check("backend: what the lines enclose is a layer", wait_drawn(page, "CS.lineart.pictures.includes('planes')"))
    page.click('.step-strip [data-step="result"]')
    check("backend: a step sets the layers again", not page.is_checked('[data-layer="flat"] [data-role="on"]') or page.wait_for_function(
        "() => !document.querySelector('[data-layer=\"flat\"] [data-role=\"on\"]').checked", timeout=5000) is not None)

    # the step pictures keep their height in a low window; the strip scrolls to the chosen one
    size = page.viewport_size
    page.set_viewport_size({"width": 1280, "height": 560})
    page.keyboard.press("8")
    page.wait_for_function("() => CS.lineart.shown === 'numbers'")
    low = page.locator('.step-strip [data-thumb="card"]').bounding_box()["height"]
    check("backend: in a low window the step pictures stay high enough, and the strip scrolls", low >= 72
          and page.evaluate("() => { const l = document.querySelector('.step-strip .step-strip__list'), a = l.getBoundingClientRect(), b = l.lastElementChild.getBoundingClientRect(); return l.scrollTop > 0 && b.bottom <= a.bottom + 1; }"), str(low))
    page.keyboard.press("7")
    page.set_viewport_size(size)

    # laptop and phone width
    check("backend: the toolbar fits at 1280 px", page.evaluate("() => { const t = document.querySelector('.toolbar'); return t.scrollWidth <= t.clientWidth; }"))
    page.set_viewport_size({"width": 390, "height": 780})
    page.click('[data-tab-button="steps"]')
    check("backend: on a phone the steps are a tab", page.locator('.side-panel [data-step="subject"]').last.is_visible() and page.locator(".step-strip").is_hidden())
    page.click('.side-panel .step-strip__step[data-step="colors"]')
    check("backend: and work there", state(page, "shown") == "colors")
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
    page.wait_for_function("() => document.querySelector('[data-action=\"marks-toggle\"]').getAttribute('aria-pressed') !== null && document.querySelector('[data-role=\"marks\"]').hidden", timeout=5000)  # drawn on the next frame
    check("backend: hidden marks stay hidden at the next visit", state(page, "marksShown") is False)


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
        page.keyboard.press("8")
        page.check('[name="numbers"]')
        wait_drawn(page, "CS.lineart.legend")
        page.select_option('[data-role="palette"]', "ohuhu-kahuku-120")
        check("static: the palette that the project ships", wait_drawn(page, "CS.lineart.legend.colors.every((c) => c.pen)") and state(page, "palettes.pens('ohuhu-kahuku-120').length") == 120)
        load_palette(page, "static")
        _, data = saved(page, "numbers.svg")
        check("static: colour by numbers as SVG", ElementTree.fromstring(data).tag.endswith("svg"))

        choose(page, "view", "light")
        both = wait_drawn(page, "CS.lineart.shown === 'shading' && CS.lineart.pictures.includes('light')")
        choose(page, "view", "tones")
        both = both and wait_drawn(page, "CS.lineart.shade === 'tones' && CS.lineart.pictures.includes('tones')")
        check("static: tones, and light and shadow", both and len(Image.open(io.BytesIO(saved(page, "tones.png")[1])).convert("RGB").getcolors(1 << 24)) <= 4)

        page.keyboard.press("a")
        page.keyboard.press("2")
        laid = wait_drawn(page, "CS.lineart.study === 'layout' && CS.lineart.pictures.includes('layout')")
        check("static: the card layout", laid and b'<rect id="card"' in saved(page, "layout.svg")[1])
        page.keyboard.press("a")
        page.wait_for_function("() => CS.lineart.mode === 'lineart'")

        page.click('[data-role="engine-menu"]')
        page.click('.combo-button__menu:not([hidden]) [data-value="models"]')
        page.wait_for_selector("dialog[open] .detect-dialog__models", timeout=10_000)
        listed = page.evaluate("() => [...document.querySelectorAll('dialog[open] [data-panel-action=\"use\"]')].map((x) => x.dataset.model)")
        check("static: the dialog lists the models of the line art only", not {"finder", "identity", "print"} & set(listed) and {"click", "drawing", "figure", "depth"} <= set(listed), str(listed))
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
    ap.add_argument("--sections", nargs="*", choices=("backend", "analysis", "pipette", "shading", "numbers", "settings", "presets", "measuring", "static"), default=["backend", "analysis", "pipette", "shading", "numbers", "settings", "presets", "measuring", "static"])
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
        if "analysis" in args.sections:
            with_backend(browser, analysis, args.image, args.shots)
        if "pipette" in args.sections:
            with_backend(browser, pipette, args.image, args.shots)
        if "shading" in args.sections:
            with_backend(browser, shading, args.image, args.shots)
        if "numbers" in args.sections:
            with_backend(browser, numbers_and_pens, args.image, args.shots)
        if "settings" in args.sections:
            with_backend(browser, settings, args.image, args.shots)
        if "presets" in args.sections:
            with_backend(browser, presets, args.image, args.shots)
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
