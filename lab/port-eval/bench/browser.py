#!/usr/bin/env python3
"""Plan 13 bench in headless Chromium: one variant over the baseline's images.

Serves the repo root over http://127.0.0.1 (a plain static server, like GitHub Pages), opens
lab/port-eval/bench/page.html, and writes out/port-eval/results/<variant>-chromium.jsonl.

Setup once:  uv run --group e2e playwright install --only-shell chromium
  uv run --group e2e python lab/port-eval/bench/browser.py pyodide --stages slice,full
  uv run --group e2e python lab/port-eval/bench/browser.py opencvjs --stages slice [--build opencvjs-plain]
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "out" / "port-eval"


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript",
                      ".wasm": "application/wasm"}

    def log_message(self, *args):
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variant", choices=["pyodide", "opencvjs"])
    ap.add_argument("images", nargs="*")
    ap.add_argument("--stages", default="slice")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--build", default="", help="opencv.js build folder under dist/port-eval (default opencvjs-simd)")
    args = ap.parse_args()
    stems = args.images or sorted(p.name for p in (OUT / "python").iterdir() if (p / "slice.json").exists())
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    build = args.build.removeprefix("opencvjs-").removeprefix("pyodide-")  # same naming as run.mjs: opencvjs-plain-chromium
    name = f"{args.variant}{'-' + build if build else ''}-chromium"
    url = (f"http://127.0.0.1:{port}/lab/port-eval/bench/page.html?variant={args.variant}&stages={args.stages}"
           f"&repeat={args.repeat}&images={','.join(stems)}" + (f"&build={args.build}" if args.build else ""))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("console", lambda m: print("console:", m.text) if m.type == "error" else None)
        page.goto(url)
        page.wait_for_function("window.benchResult !== undefined", timeout=3_600_000)
        result = page.evaluate("window.benchResult")
        version = browser.version
        browser.close()
    server.shutdown()
    if result.get("error"):
        print(result["error"])
    path = OUT / "results" / f"{name}.jsonl"
    with path.open("w") as fh:
        for row in result["rows"]:
            row["runtime"] = f"Chromium {version} (headless)"
            fh.write(json.dumps(row) + "\n")
            print(row["image"], row.get("slice_s"), row.get("full_s"))
    print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
