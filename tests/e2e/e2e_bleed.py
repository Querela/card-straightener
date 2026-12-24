"""End-to-end check of the print bleed page (src/web/bleed.html, on a static server) in headless Chromium.

Not part of the pytest suite (needs a browser and an example scan). Checks: opening a card, the
bleed size per resolution and unit, per-side bleed, the compare view, the download (size and dpi),
and that the page's result equals the Python implementation for the same settings.

Setup once:   uv run --group e2e playwright install --only-shell chromium
Run:          uv run --group e2e tests/e2e/e2e_bleed.py [--synthetic | --image examples/SM8_EN_149.png] [--shots DIR]
              E2E_WEB_ROOT=dist/web uv run --group e2e tests/e2e/e2e_bleed.py   # the build (npm run build)
"""

from __future__ import annotations

import argparse
import base64
import io
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from static_server import StaticServer

from card_straightener.bleed import BleedOptions, add_bleed
from card_straightener.imageio import load_image

ROOT = Path(__file__).resolve().parents[2]

results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def wait_result(page) -> dict:
    page.wait_for_function("() => window.CS.bleedApp.result && !window.CS.bleedApp.busy", timeout=20000)
    page.wait_for_timeout(50)
    page.wait_for_function("() => !window.CS.bleedApp.busy", timeout=20000)
    return page.evaluate("() => { const r = window.CS.bleedApp.result; "
                         "return {w: r.image.width, h: r.image.height, pad: r.pad, dpi: r.dpi, method: r.method}; }")


def set_field(page, name: str, value: str) -> None:
    el = page.locator(f'[name="{name}"]')
    if el.evaluate("e => e.tagName") == "SELECT":
        el.select_option(value)
    else:
        el.fill(value)
    page.wait_for_timeout(400)  # debounce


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
        # a failed resource is reported by its response below (the source has no about.json: the footer stays empty)
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource:") else None)
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 and not r.url.endswith("/about.json") else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(static_url + "bleed.html")
        page.evaluate("() => localStorage.clear()")
        page.reload()

        check("download disabled without an image", page.locator('[data-action="download"]').is_disabled())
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
        page.locator('[data-preset="3 mm"]').click()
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
        page.locator('[data-view="compare"]').click()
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
            page.locator('[data-action="download"]').click()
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
                               " && !window.CS.bleedApp.busy")
        check("bleed too large for a new card: no old result", page.evaluate("() => window.CS.bleedApp.result === null")
              and page.locator('[data-action="download"]').is_disabled() and page.locator('[data-role="canvas"]').is_hidden())
        set_field(page, "all", "10")
        r = wait_result(page)
        check("a fitting bleed brings the result back", (r["w"], r["h"]) == (80, 104)
              and page.locator('[data-action="download"]').is_enabled(), str(r))

        # phone width: the panel moves below
        page.set_viewport_size({"width": 400, "height": 800})
        page.wait_for_timeout(200)
        box = page.locator(".bleed-panel").bounding_box()
        check("phone layout: panel below the image", box is not None and box["y"] > 200, str(box))
        if args.shots:
            page.screenshot(path=str(args.shots / "bleed-phone.png"))
        browser.close()

    check("no console errors", not errors, "; ".join(errors[:3]))
    failed = [k for k, v in results.items() if not v]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
