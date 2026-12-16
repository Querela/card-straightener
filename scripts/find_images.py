#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Find (and optionally download) product images of listing pages, mainly eBay.

Inputs can be listing URLs, a links JSONL (uses "page", or "url" if it is an image), or
saved HTML files (useful when a site blocks scripted requests). Output is JSONL in the
same format as examples/links.jsonl: {"name", "url", "page"}.

  uv run scripts/find_images.py https://www.ebay.de/itm/205390944395
  uv run scripts/find_images.py https://www.ebay.de/itm/205390944395 --download -o out/images
  uv run scripts/find_images.py saved-listing.html --page https://www.ebay.de/itm/205390944395
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from card_straightener.sources import extract_image_urls, fetch, find_images, image_name  # noqa: E402


def pages(inputs: list[str], page_hint: str) -> list[tuple[str, str | None]]:
    """(page url, html or None) pairs from URLs, JSONL files and saved HTML files."""
    out: list[tuple[str, str | None]] = []
    for item in inputs:
        p = Path(item)
        if p.suffix.lower() in (".html", ".htm") and p.exists():
            out.append((page_hint or p.as_uri(), p.read_text(encoding="utf-8", errors="replace")))
        elif p.suffix.lower() == ".jsonl" and p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    row = json.loads(line)
                    page = row.get("page") or row.get("url")
                    if page and page.startswith("http") and (page, None) not in out:
                        out.append((page, None))
        else:
            out.append((item, None))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="listing URLs, links JSONL or saved HTML files")
    ap.add_argument("--page", default="", help="original page URL for a saved HTML file")
    ap.add_argument("--download", action="store_true", help="download the images")
    ap.add_argument("-o", "--output", type=Path, default=Path("out/images"), help="download directory")
    args = ap.parse_args()

    failures = 0
    manifest = None
    if args.download:
        args.output.mkdir(parents=True, exist_ok=True)
        manifest = (args.output / "links.jsonl").open("a", encoding="utf-8")
    for page, html in pages(args.inputs, args.page):
        try:
            urls = extract_image_urls(html, page) if html is not None else find_images(page)
        except OSError as exc:  # HTTP errors, blocked requests, timeouts
            failures += 1
            print(f"error   {page}: {exc} (save the page as HTML and pass the file instead)", file=sys.stderr)
            continue
        for i, url in enumerate(urls, 1):
            record = {"name": image_name(url, page, i), "url": url, "page": page}
            if args.download:
                try:
                    (args.output / record["name"]).write_bytes(fetch(url))
                    manifest.write(json.dumps(record) + "\n")
                except OSError as exc:
                    failures += 1
                    print(f"error   {url}: {exc}", file=sys.stderr)
                    continue
            print(json.dumps(record))
    if manifest:
        manifest.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
