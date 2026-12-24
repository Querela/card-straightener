"""Find product images on listing pages (primarily eBay) and download them.

eBay serves every listing image from ``i.ebayimg.com/images/g/<ID>/s-l<size>.<ext>``.
The same image appears in many sizes (thumbnails, zoom); they are deduplicated by
``<ID>`` and normalised to the largest standard size ``s-l1600.jpg``. Other sites fall
back to ``og:image``/JSON-LD and ``<img>`` sources.

Parsing is separate from fetching so saved HTML files can be processed offline.
"""

from __future__ import annotations

import json
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from . import __version__

EBAY_IMG = re.compile(r"(?:https?:)?(?:\\?/){2}i\.ebayimg\.com(?:\\?/)images(?:\\?/)g(?:\\?/)([A-Za-z0-9~_-]{8,})"
                      r"(?:\\?/)s-l(\d+)(?:-[a-z0-9]+)?\.(jpg|jpeg|png|webp)", re.I)
EBAY_ITEM = re.compile(r"/itm/(?:[^/]+/)?(\d{9,})")
USER_AGENT = f"Mozilla/5.0 (X11; Linux x86_64) card-straightener/{__version__}"


def ebay_image_url(image_id: str, size: int = 1600) -> str:
    return f"https://i.ebayimg.com/images/g/{image_id}/s-l{size}.jpg"


def ebay_item_id(url: str) -> str | None:
    m = EBAY_ITEM.search(urlsplit(url).path)
    return m.group(1) if m else None


class _ImgCollector(HTMLParser):
    """Collect og:image / twitter:image metas, JSON-LD blocks and <img> sources."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: list[str] = []
        self.imgs: list[str] = []
        self.jsonld: list[str] = []
        self._in_jsonld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and (a.get("property") or a.get("name") or "").lower() in ("og:image", "twitter:image"):
            if a.get("content"):
                self.meta.append(a["content"])
        elif tag in ("img", "source"):
            for key in ("data-zoom-src", "data-src", "src", "srcset"):
                if a.get(key):
                    self.imgs.append(a[key].split(",")[-1].strip().split(" ")[0])
                    break
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_jsonld = True

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_jsonld:
            self.jsonld.append(data)


def _jsonld_images(blocks: list[str]) -> list[str]:
    out = []
    for block in blocks:
        try:
            stack = [json.loads(block)]
        except json.JSONDecodeError:
            continue
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                for k, v in item.items():
                    if k.lower() in ("image", "contenturl", "thumbnailurl"):
                        stack.append(v)
                    elif isinstance(v, (dict, list)):
                        stack.append(v)
            elif isinstance(item, str) and item.startswith(("http", "//")):
                out.append(item)
    return out


def extract_image_urls(html: str, page_url: str = "") -> list[str]:
    """Image URLs of a listing page, in page order, deduplicated."""
    ids: list[str] = []
    for m in EBAY_IMG.finditer(html):
        if m.group(1) not in ids:
            ids.append(m.group(1))
    if ids:
        return [ebay_image_url(i) for i in ids]
    # Generic page: social preview images first, then JSON-LD, then large-looking <img>.
    parser = _ImgCollector()
    parser.feed(html)
    urls = parser.meta + _jsonld_images(parser.jsonld) + [
        u for u in parser.imgs if not re.search(r"(sprite|icon|logo|avatar|pixel)", u, re.I)]
    seen, out = set(), []
    for u in urls:
        full = urljoin(page_url or "https://", u)
        if full not in seen and full.startswith("http"):
            seen.add(full)
            out.append(full)
    return out


def fetch(url: str, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en,de;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def find_images(page_url: str) -> list[str]:
    """Image URLs for a listing page URL (or the URL itself if it is an image)."""
    if EBAY_IMG.search(page_url):
        return extract_image_urls(page_url)
    if Path(urlsplit(page_url).path).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".avif"):
        return [page_url]
    return extract_image_urls(fetch(page_url).decode("utf-8", "replace"), page_url)


def image_name(url: str, page_url: str, index: int) -> str:
    """Stable file name: <ebay item id>-<n>.<ext> or <host>-<n>.<ext>."""
    stem = ebay_item_id(page_url) or (urlsplit(page_url).hostname or "image").replace(".", "_")
    ext = Path(urlsplit(url).path).suffix.lower() or ".jpg"
    return f"{stem}-{index:02d}{ext}"
