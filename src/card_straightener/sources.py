from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup


EBAY_CDN_PATTERN = re.compile(r"https?:\\?/\\?/(?:www\.)?i\.ebayimg\.com[^\"'\\s<>]+", re.I)
EBAY_IMAGE_PATTERN = re.compile(r"(?:https?:)?//i\.ebayimg\.com/images/g/([^/]+)/([^?\"'\\s]+)", re.I)


def canonical_ebay_image_url(url: str) -> str:
    url = url.strip().replace("\\/", "/")
    if url.startswith("//"):
        url = "https:" + url
    url = re.sub(r"/s-l\d+(?:-\w+)?\.jpg(?:$|[?#])", "/s-l1600.jpg", url)
    parts = urlsplit(url)
    return urlunsplit((parts.scheme or "https", parts.netloc, parts.path, "", ""))


def ebay_asset_key(url: str) -> str:
    match = EBAY_IMAGE_PATTERN.search(url)
    if match:
        return match.group(1)
    return canonical_ebay_image_url(url)


def extract_image_urls(html: str, listing_url: str = "") -> list[str]:
    html = html.replace("\\/", "/")
    urls: list[str] = []

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(["img", "source"]):
        for attribute in ("src", "srcset", "data-src", "data-original"):
            value = tag.get(attribute)
            if not value:
                continue
            if " " in value and attribute == "srcset":
                value = value.split()[0]
            if "i.ebayimg.com" in value:
                urls.append(urljoin(listing_url or "https://www.ebay.com", value))

    for match in re.finditer(
        r"(?:https?:)?//i\.ebayimg\.com/images/g/[^/\"'\\s<>]+/[^?\"'\\s<>]+",
        html,
        re.I,
    ):
        urls.append(match.group(0))

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            payload = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        stack = [payload]
        while stack:
            item = stack.pop()
            if isinstance(item, dict):
                for key, value in item.items():
                    if key.lower() in {"image", "thumbnailurl", "contenturl"}:
                        stack.extend(value if isinstance(value, list) else [value])
                continue
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, str) and "i.ebayimg.com" in item:
                urls.append(urljoin(listing_url or "https://www.ebay.com", item))

    canonical: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if "i.ebayimg.com" not in url:
            continue
        canonical_url = canonical_ebay_image_url(url)
        key = ebay_asset_key(canonical_url)
        if key not in seen:
            seen.add(key)
            canonical.append(canonical_url)
    return canonical


def read_listing_or_jsonl(source: str | Path) -> list[tuple[str, str]]:
    path = Path(source)
    if path.is_file():
        listing_urls: list[tuple[str, str]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            try:
                item = json.loads(stripped)
            except json.JSONDecodeError:
                listing_urls.append((stripped, stripped))
                continue
            if item.get("official") is True:
                direct_url = str(item.get("url") or "")
                listing_urls.append((direct_url, str(item.get("name") or "")))
                continue
            listing_urls.append(
                (
                    str(item.get("page") or item.get("listing") or item.get("url") or ""),
                    str(item.get("name") or ""),
                )
            )
        return [item for item in listing_urls if item[0]]

    url = str(source)
    return [(url, "")]


def read_reference_jsonl(path: str | Path) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            item = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            items.append(item)
    return items


def fetch_listing_images(
    listing_url: str,
    timeout: float = 20.0,
) -> list[str]:
    path_suffix = Path(urlsplit(listing_url).path).suffix.lower()
    if path_suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}:
        return [canonical_ebay_image_url(listing_url) if "i.ebayimg.com" in listing_url else listing_url]

    response = requests.get(
        listing_url,
        timeout=timeout,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    response.raise_for_status()
    response.encoding = response.encoding or "utf-8"
    return extract_image_urls(response.text, listing_url)


def download_image(
    image_url: str,
    output_path: str | Path,
    timeout: float = 30.0,
) -> None:
    response = requests.get(
        image_url,
        timeout=timeout,
        headers={"User-Agent": "Mozilla/5.0"},
        stream=True,
    )
    response.raise_for_status()
    content_type = response.headers.get("Content-Type", "")
    if content_type and not content_type.startswith("image/"):
        raise ValueError(f"URL did not return an image: {content_type}")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        for chunk in response.iter_content(chunk_size=1024 * 128):
            if chunk:
                handle.write(chunk)
