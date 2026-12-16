#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "playwright>=1.45",
# ]
# ///
"""End-to-end check of the web corner picker (web/) in headless Chromium.

Not part of the pytest suite (slow, needs a browser and the example photos). It starts
its own bridge (scripts/serve_picker.py) on a free port with a temporary copy of
data/annotations.jsonl, so data/ is never written.

Setup once:   uv run --with playwright playwright install --only-shell chromium
Run:          uv run tests/e2e_picker.py [--image examples/image07.jpg] [--skip-reconnect] [--shots DIR]

Sections: bridge mode (restore, hint, clicks, menu, trash, pin, layers, minimap, exports,
save, restore by content), standalone file:// mode, navigation (drag, touch, trackpad
swipe and pinch, mouse wheel), phone layout with touch, and the
bridge reconnect schedule (~40 s; skip with --skip-reconnect).
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
results: dict[str, bool] = {}
errors: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""), flush=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(port: int, annotations: Path) -> subprocess.Popen:
    # through uv: the bridge has its own inline dependencies (numpy, OpenCV, ...)
    cmd = ["uv", "run", "--quiet", str(ROOT / "scripts" / "serve_picker.py"), "examples", "--port", str(port),
           "--annotations", str(annotations)]
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.5)
            return proc
        except Exception:
            if proc.poll() is not None:
                raise RuntimeError("bridge did not start")
            time.sleep(0.2)
    proc.terminate()
    raise RuntimeError("bridge did not answer")


def watch(page, expect_network_errors: bool = False) -> None:
    def on_console(m):
        if m.type == "error" and not (expect_network_errors and m.text.startswith("Failed to load resource: net::")):
            errors.append(m.text)
    page.on("console", on_console)
    page.on("pageerror", lambda e: errors.append(str(e)))


def quad(page):
    return page.evaluate("() => { const d = CS.picker.derive(CS.app.store.getState()); return d.quad && d.quad.map(p => [p.x, p.y]); }")


def counts(page):
    return page.evaluate("() => Object.values(CS.app.store.getState().points).map(p => p.length)")


def maxdist(a, b) -> float:
    return max(math.dist(p, q) for p, q in zip(a, b))


def side_points(q):
    """Two points on each side of a quad (TL TR BR BL), in picker edge order."""
    out = []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        for t in (0.3, 0.7):
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def place(page, q, tap: bool = False) -> None:
    box = page.locator(".viewer__canvas").bounding_box()
    for x, y in side_points(q):
        s = page.evaluate("([x, y]) => CS.app.viewer.toScreen({x, y})", [x, y])
        if tap:
            page.touchscreen.tap(box["x"] + s["x"], box["y"] + s["y"])
        else:
            page.mouse.click(box["x"] + s["x"], box["y"] + s["y"])
        page.wait_for_timeout(30)


# --------------------------------------------------------------------------- sections

def bridge_mode(browser, base: str, image: str, truth, ann: Path, shots: Path | None) -> None:
    page = browser.new_page(viewport={"width": 1400, "height": 900}, accept_downloads=True)
    watch(page)
    shot = (lambda name: page.screenshot(path=str(shots / name))) if shots else (lambda name: None)

    page.goto(f"{base}/?image={image}")
    page.wait_for_selector(".status-chip--connected", timeout=10000)
    check("status chip connected", True)
    page.wait_for_selector("dialog[open]", timeout=15000)
    page.click("dialog .dialog__button--primary")  # the saved annotation
    page.wait_for_timeout(300)
    q = quad(page)
    check("restoring the annotation reproduces its quad", q is not None and maxdist(q, truth) < 0.01,
          f"max {maxdist(q, truth):.4f} px" if q else "no quad")
    shot("01_restored.png")

    page.wait_for_function("() => { const h = CS.app.store.getState().hint; return h && (h.quad || h.error); }", timeout=90000)
    page.click('[data-action="hint-adopt"]')
    page.wait_for_timeout(200)
    q = quad(page)
    check("adopted detection", q is not None, f"max corner distance to the annotation {maxdist(q, truth):.2f} px" if q else "")
    shot("02_hint_adopted.png")

    page.click('[data-action="clear"]')
    place(page, truth)
    q = quad(page)
    scale = page.evaluate("() => CS.app.viewer.getView().scale")
    check("8 clicked points give the corners", q is not None and maxdist(q, truth) < 3 / scale,
          f"max {maxdist(q, truth):.2f} px at scale {scale:.2f}" if q else "")
    check("the active edge advances after 2 points", counts(page) == [2, 2, 2, 2], str(counts(page)))

    page.click('[data-action="aid"][data-aid="both"]')
    page.wait_for_timeout(600)
    out = page.evaluate("() => { const c = document.querySelector('.preview-panel__canvas'); return [c.hidden, c.width, c.height]; }")
    check("output preview 750x1048", out == [False, 750, 1048], str(out))
    check("mini preview visible", page.locator(".mini-preview--visible").count() == 1)
    shot("03_manual_both.png")

    box = page.locator(".viewer__canvas").bounding_box()
    s = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.top[0])")
    page.mouse.click(box["x"] + s["x"], box["y"] + s["y"])
    check("tap on a point opens the radial menu", page.locator(".radial-menu--open .radial-menu__item").count() == 6)
    page.wait_for_timeout(200)
    shot("04_radial_menu.png")
    page.click('.radial-menu__item[data-edge="left"]')
    check("the menu moves the point to the left edge", counts(page) == [1, 2, 2, 3], str(counts(page)))
    page.keyboard.press("Control+z")
    check("undo", counts(page) == [2, 2, 2, 2], str(counts(page)))

    s = page.evaluate("() => CS.app.viewer.toScreen(CS.app.store.getState().points.right[1])")
    page.mouse.move(box["x"] + s["x"], box["y"] + s["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + s["x"] + 30, box["y"] + s["y"] + 30, steps=4)
    check("loupe while dragging", page.locator(".loupe--visible").count() == 1)
    tz = page.locator(".trash-zone").bounding_box()
    page.mouse.move(tz["x"] + tz["width"] / 2, tz["y"] + tz["height"] / 2, steps=8)
    check("trash zone highlights", page.locator(".trash-zone--hover").count() == 1)
    shot("05_trash.png")
    page.mouse.up()
    check("a point dropped on the trash is deleted", counts(page) == [2, 1, 2, 2], str(counts(page)))
    check("loupe and trash hidden after the drop", page.locator(".loupe--visible, .trash-zone--visible").count() == 0)
    page.keyboard.press("Control+z")
    check("one undo per drag", counts(page) == [2, 2, 2, 2], str(counts(page)))

    s = page.evaluate("() => CS.app.viewer.toScreen(CS.picker.derive(CS.app.store.getState()).corners.TL)")
    page.mouse.move(box["x"] + s["x"], box["y"] + s["y"])
    page.mouse.down()
    page.mouse.move(box["x"] + s["x"] - 25, box["y"] + s["y"] - 15, steps=5)
    page.mouse.up()
    dist = page.evaluate("() => CS.picker.derive(CS.app.store.getState()).pinDistance.TL")
    check("a dragged corner is pinned, with its distance", bool(dist) and dist > 5, f"{dist:.1f} px" if dist else "")
    page.click('[data-tab-button="info"]')
    page.wait_for_timeout(100)
    check("the info panel shows the offset", page.locator(".info-panel__offset").count() == 1)
    shot("06_pinned.png")

    page.keyboard.press("l")
    check("line mode toggles", page.evaluate("() => CS.app.store.getState().lineMode") == "segments")
    page.keyboard.press("l")

    page.click('[data-tab-button="layers"]')
    page.wait_for_selector('[data-layer="edges"]', timeout=10000)
    page.check('[data-layer="edges"]')
    page.wait_for_function("() => document.querySelector('.layer-panel__row--on:not(.layer-panel__row--loading)')", timeout=30000)
    page.fill('[data-layer-opacity="edges"]', "0.9")
    page.check('[data-layer="candidates"]')
    page.wait_for_timeout(1500)
    check("two layers enabled", page.locator(".layer-panel__row--on").count() == 2)
    shot("07_layers.png")
    page.uncheck('[data-layer="edges"]')
    page.uncheck('[data-layer="candidates"]')

    check("zoom factor shown at fit", page.locator(".minimap--fit .minimap__zoom").is_visible())
    page.click(".minimap__zoom")
    page.wait_for_timeout(100)
    label = page.locator(".minimap__zoom").inner_text()
    check("overview visible when zoomed in", page.locator(".minimap__canvas").is_visible(), label)
    v0 = page.evaluate("() => CS.app.viewer.getView()")
    mb = page.locator(".minimap__canvas").bounding_box()
    page.mouse.click(mb["x"] + 5, mb["y"] + 5)
    v1 = page.evaluate("() => CS.app.viewer.getView()")
    check("clicking the overview pans", (v0["tx"], v0["ty"]) != (v1["tx"], v1["ty"]))
    shot("08_zoomed.png")
    page.keyboard.press("f")

    with page.expect_download() as dl:
        page.click('[data-action="export-json"]')
    rec = json.loads(Path(dl.value.path()).read_text())
    check("JSON export", rec["quad"] and len(rec["quad"]) == 4 and rec["orientation"] == "pipeline" and "TL" in rec["pinned"],
          dl.value.suggested_filename)
    with page.expect_download() as dl:
        page.click('[data-action="export-png"]')
    check("PNG export", dl.value.suggested_filename.endswith("_card.png"), dl.value.suggested_filename)
    page.click('[data-action="save"]')
    page.wait_for_selector(".toast--ok", timeout=5000)
    row = [json.loads(line) for line in ann.read_text().splitlines() if image in line][-1]
    check("save writes the annotation with points", row["checked_by"] == "manual (web picker)"
          and sum(map(len, row["points"].values())) == 8)

    page.goto(f"{base}/?image={image}")
    page.wait_for_selector("dialog[open]", timeout=15000)
    labels = page.locator("dialog .dialog__button").all_inner_texts()
    check("reload offers the saved picks once (autosave identical)", len(labels) == 2, " | ".join(labels))
    page.click("dialog .dialog__button--primary")
    page.wait_for_timeout(200)
    check("restored picks keep the pinned corner", page.evaluate("() => !!CS.app.store.getState().pinned.TL"))
    page.close()


def file_mode(browser, image: Path, truth, tmp: Path, shots: Path | None) -> None:
    ctx = browser.new_context(viewport={"width": 1300, "height": 850}, accept_downloads=True)
    page = ctx.new_page()
    watch(page)
    page.goto((ROOT / "web" / "index.html").as_uri())
    page.wait_for_timeout(300)
    check("file:// chip says no backend", page.locator(".status-chip--unavailable").count() == 1)
    check("bridge buttons marked unavailable", page.locator('[data-action="save"].toolbar__button--unavailable').count() == 1)
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    info = page.evaluate("() => CS.app.store.getState().image")
    check("image loads from a file", info["orientation"] == "browser", f'{info["width"]}x{info["height"]}')
    place(page, truth)
    check("corners from 8 clicks (file://)", quad(page) is not None)
    page.click('[data-action="hint-adopt"]')
    page.wait_for_timeout(200)
    check("a bridge feature explains itself offline", page.locator(".toast").count() >= 1)
    with page.expect_download() as dl:
        page.click('[data-action="export-png"]')
    out = tmp / "file_card.png"
    dl.value.save_as(out)
    check("PNG export (file://)", out.stat().st_size > 10_000, f"{out.stat().st_size} bytes")
    if shots:
        page.screenshot(path=str(shots / "10_file_mode.png"))
    renamed = tmp / ("renamed_copy" + image.suffix)
    shutil.copy(image, renamed)
    page.wait_for_timeout(600)  # autosave
    page.reload()
    page.set_input_files('[data-role="file"]', str(renamed))
    page.wait_for_selector("dialog[open]", timeout=5000)
    check("restore offered for the same content under another name", True,
          page.locator("dialog .dialog__button--primary").inner_text())
    page.click("dialog .dialog__button--primary")
    n = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")
    check("8 points restored", n == 8, str(n))
    ctx.close()


def phone_mode(browser, image: Path, truth, shots: Path | None) -> None:
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    watch(page)
    page.goto((ROOT / "web" / "index.html").as_uri())
    page.set_input_files('[data-role="file"]', str(image))
    page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
    page.wait_for_timeout(200)
    if page.locator("dialog[open]").count():
        page.click("dialog .dialog__button:has-text('Start fresh')")
    place(page, truth, tap=True)
    check("taps place points on a phone", counts(page) == [2, 2, 2, 2], str(counts(page)))
    page.click('[data-action="aid"][data-aid="preview"]')
    page.wait_for_timeout(300)
    if shots:
        page.screenshot(path=str(shots / "11_phone.png"))
    ctx.close()


def navigation(browser, image: Path) -> None:
    """Pan and zoom: drags (mouse, touch) and trackpad swipes pan; wheel notches and pinches zoom."""
    for touch in (False, True):
        ctx = browser.new_context(viewport={"width": 390, "height": 844} if touch else {"width": 1200, "height": 800},
                                  has_touch=touch, is_mobile=touch)
        page = ctx.new_page()
        watch(page)
        page.goto((ROOT / "web" / "index.html").as_uri())
        page.evaluate("() => localStorage.clear()")
        page.set_input_files('[data-role="file"]', str(image))
        page.wait_for_function("() => !!CS.app.store.getState().image", timeout=10000)
        page.wait_for_timeout(200)
        box = page.locator(".viewer__canvas").bounding_box()
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        view = lambda: page.evaluate("() => CS.app.viewer.getView()")  # noqa: E731
        v0 = view()
        if touch:
            cdp = ctx.new_cdp_session(page)
            send = lambda t, pts: cdp.send("Input.dispatchTouchEvent", {  # noqa: E731
                "type": t, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
            send("touchStart", [(cx, cy)])
            for k in range(1, 11):
                send("touchMove", [(cx + 8 * k, cy + 5 * k)])
            send("touchEnd", [])
        else:
            page.mouse.move(cx, cy)
            page.mouse.down()
            page.mouse.move(cx + 80, cy + 50, steps=10)
            page.mouse.up()
        v1 = view()
        n = page.evaluate("() => Object.values(CS.app.store.getState().points).flat().length")
        kind = "touch" if touch else "mouse"
        check(f"{kind} drag pans without placing a point", (round(v1["tx"] - v0["tx"]), round(v1["ty"] - v0["ty"])) == (80, 50) and n == 0)
        if not touch:
            def step(fn):
                a = view()
                fn()
                page.wait_for_timeout(400)  # past the trackpad stickiness window
                z = view()
                return z["scale"] / a["scale"], (round(z["tx"] - a["tx"]), round(z["ty"] - a["ty"]))
            page.mouse.move(cx, cy)
            f, d = step(lambda: page.mouse.wheel(30, 20))
            check("trackpad diagonal swipe pans", f == 1 and d == (-30, -20), f"{f:.3f} {d}")
            f, d = step(lambda: page.mouse.wheel(0, 20))
            check("trackpad vertical swipe pans", f == 1 and d == (0, -20), f"{f:.3f} {d}")
            f, d = step(lambda: page.mouse.wheel(0, -100))
            check("mouse wheel notch zooms", f > 1.05, f"x{f:.3f}")

            def pinch():
                page.keyboard.down("Control")
                page.mouse.wheel(0, -10)
                page.keyboard.up("Control")
            f, d = step(pinch)
            check("trackpad pinch (ctrl+wheel) zooms", f > 1.05, f"x{f:.3f}")
        ctx.close()


def reconnect(browser, ann: Path) -> None:
    port = free_port()
    srv = start_server(port, ann)
    try:
        ctx = browser.new_context(viewport={"width": 1300, "height": 850})
        page = ctx.new_page()
        watch(page, expect_network_errors=True)  # the pings fail while the backend is down
        page.goto(f"http://127.0.0.1:{port}/")
        page.wait_for_selector(".status-chip--connected", timeout=10000)
        check("connected", True)
        srv.terminate()
        srv.wait(10)
        t0 = time.time()
        page.click('[data-action="bridge-check"]')
        page.wait_for_selector(".status-chip--reconnecting", timeout=10000)
        check("amber when the backend stops", True, f"{time.time() - t0:.1f} s")
        page.wait_for_selector(".status-chip--offline", timeout=60000)
        check("grey after the fast retries", True, f"{time.time() - t0:.1f} s after stop")
        failures = page.evaluate("() => CS.app.store.getState().bridge.failures")
        check("6 failed pings before offline", failures == 6, str(failures))
        srv = start_server(port, ann)
        check("stays offline until the next slow ping", page.locator(".status-chip--offline").count() == 1)
        page.click('[data-action="bridge-check"]')
        page.wait_for_selector(".status-chip--connected", timeout=10000)
        check("a manual check reconnects", True)
        ctx.close()
    finally:
        srv.terminate()
        srv.wait(10)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--image", default="examples/image07.jpg", help="annotated example photo (relative to the project)")
    p.add_argument("--skip-reconnect", action="store_true", help="skip the ~40 s reconnect check")
    p.add_argument("--shots", type=Path, help="write screenshots to this folder")
    args = p.parse_args()

    image = ROOT / args.image
    rows = [json.loads(line) for line in (ROOT / "data" / "annotations.jsonl").read_text().splitlines()
            if line.strip() and not line.startswith("#")]
    truth = next((r["quad"] for r in rows if r["path"] == args.image), None)
    if not image.exists() or truth is None:
        print(f"needs {args.image} in examples/ and in data/annotations.jsonl", file=sys.stderr)
        return 2
    if args.shots:
        args.shots.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        ann = tmp / "annotations.jsonl"
        shutil.copy(ROOT / "data" / "annotations.jsonl", ann)
        port = free_port()
        srv = start_server(port, ann)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                print("-- bridge mode")
                bridge_mode(browser, f"http://127.0.0.1:{port}", args.image, truth, ann, args.shots)
                print("-- standalone file:// mode")
                file_mode(browser, image, truth, tmp, args.shots)
                print("-- navigation")
                navigation(browser, image)
                print("-- phone layout")
                phone_mode(browser, image, truth, args.shots)
                if not args.skip_reconnect:
                    print("-- reconnect")
                    reconnect(browser, ann)
                browser.close()
        finally:
            srv.terminate()
            srv.wait(10)

    print("browser errors:", errors or "none")
    failed = [k for k, ok in results.items() if not ok]
    print(f"{len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {failed}" if failed else ""))
    return 0 if not failed and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
