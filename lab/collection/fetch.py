"""Polite, resumable download of card images, set symbols and logos from TCGdex. Rules and rates: README.md.

  uv run lab/collection/fetch.py cards LIST          # large images; LIST: a file with one card id (uid) per line
  uv run lab/collection/fetch.py cards LIST --dry-run
  uv run lab/collection/fetch.py symbols             # set symbols and English set logos -> out/collection/

Card images go into the collection's own cache with a row in its manifest, as its downloader (which this one is
made from) does it, so both projects see them and neither loads one twice. Stop with Ctrl-C and start again at any
time. Only one download runs at a time: a second call waits for the first.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from io import BytesIO
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import COLLECTION, IMAGES, MANIFEST, ROOT, Card, cards

BASE = "https://assets.tcgdex.net"
USER_AGENT = "image-fetch/1.0"
OUT = ROOT / "out" / "collection"
CARD_PAUSE = 1.0  # s after each large image (about 330 kB); never less
FILE_PAUSE = 1.5  # s after each symbol or logo
RETRIES = 5
# Sets whose images are stored under the set they belong to (shiny vault, galleries, classic collection).
SUBSETS = {"sv", "tg", "gg", "cc"}
# The language of a card's image: the first that is listed.
LANGS = {"data": ("en", "fr", "de", "it", "es", "pt"), "data-asia": ("ja", "zh-tw", "zh-cn", "ko", "th", "id")}


# ---------------------------------------------------------------- requests


@dataclass
class Answer:
    status: int
    body: bytes
    headers: dict[str, str]


class Http:
    """GET with a pause after each request; waits and tries again on 429, 5xx and network errors."""

    def __init__(self, base: str = BASE, pause: float = CARD_PAUSE, sleep: Callable[[float], None] = time.sleep):
        self.base, self.pause, self.sleep = base, pause, sleep

    def get(self, path: str) -> Answer:
        request = urllib.request.Request(f"{self.base}/{path}", headers={"User-Agent": USER_AGENT})
        for attempt in range(RETRIES + 1):
            wait = min(60.0, 2.0 ** attempt)
            try:
                with urllib.request.urlopen(request, timeout=60) as r:
                    answer = Answer(r.status, r.read(), {k.lower(): v for k, v in r.headers.items()})
            except urllib.error.HTTPError as exc:
                answer = Answer(exc.code, b"", {k.lower(): v for k, v in exc.headers.items()})
                wait = retry_after(answer.headers.get("retry-after")) or wait
            except OSError:  # no connection, timeout
                if attempt == RETRIES:
                    raise
                self.sleep(wait)
                continue
            if (answer.status != 429 and answer.status < 500) or attempt == RETRIES:
                self.sleep(self.pause)
                return answer
            self.sleep(wait)
        raise AssertionError("not reached")


def retry_after(value: str | None) -> float | None:
    """Seconds to wait, from a number or a date."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
        except (TypeError, ValueError):
            return None


def write(file: Path, data: bytes) -> None:
    """In one step, so that an interruption leaves no half file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(file.name + ".part")
    part.write_bytes(data)
    part.replace(file)


@contextmanager
def only_one(name: str = "lock") -> Iterator[None]:
    """Waits until no other download from the same server runs (`name`: one lock file per server)."""
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / name).open("w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("waiting for another download to finish", flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        yield


# ---------------------------------------------------------------- what is listed


@dataclass(frozen=True)
class Listed:
    """One image that datas.json lists, by its own path."""

    lang: str
    series: str | None  # None: an old entry without the series
    set: str
    number: str
    sha1: str
    how: str  # how it was found, for the manifest's column `source`

    def path(self, quality: str, kind: str) -> str:
        return "/".join(p for p in (self.lang, self.series, self.set, self.number, f"{quality}.{kind}") if p is not None)

    def file(self, quality: str, kind: str) -> str:
        return f"{self.lang}/{self.series or '_flat'}/{self.set}/{self.number}.{quality}.{kind}"


class Index:
    """Finds a card in datas.json: `{lang: {series: {set: {number: sha1}}}}`, some old entries without the series."""

    def __init__(self, datas: dict):
        self.datas = datas

    @classmethod
    def latest(cls) -> Index:
        files = sorted((COLLECTION / "cache" / "datas").glob("datas.*.json"))
        if not files:
            raise SystemExit("no datas.json in the collection; run `pkmn-grouper assets fetch` there")
        return cls(json.loads(files[-1].read_text()))

    def find(self, card: Card) -> Listed | None:
        for lang in LANGS[card.folder]:
            if found := self._in(lang, card.series, card.set["id"], card.number):
                return found
        return None

    def _in(self, lang: str, series: str, set_id: str, number: str) -> Listed | None:
        """Exact, then without upper and lower case, then without the series, then under the parent set."""
        tree = self.datas.get(lang, {})

        def entry(s: str | None, t: str, n: str, how: str) -> Listed | None:
            node = tree.get(t) if s is None else tree.get(s, {}).get(t)
            sha = node.get(n) if isinstance(node, dict) else None
            return Listed(lang, s, t, n, sha, how) if isinstance(sha, str) else None

        def same(options: Iterable[str], wanted: str) -> list[str]:
            return [o for o in options if o.lower() == wanted.lower()]

        if hit := entry(series, set_id, number, "datas:exact"):
            return hit
        for s in same(tree, series):
            for t in same(tree[s], set_id):
                for n in same(tree[s][t], number) if isinstance(tree[s][t], dict) else ():
                    if hit := entry(s, t, n, "datas:casefold"):
                        return hit
        if hit := entry(None, set_id, number, "datas:legacy-flat"):
            return hit
        for parent in tree.get(series, {}):
            if set_id.startswith(parent) and set_id[len(parent):].lower() in SUBSETS and \
                    (hit := entry(series, parent, number, f"datas:parent-set:{parent}")):
                return hit
        return None


# ---------------------------------------------------------------- card images


class Store:
    """The image folder and the manifest of the collection."""

    def __init__(self, manifest: Path = MANIFEST, images: Path = IMAGES):
        self.images = images
        self.db = sqlite3.connect(manifest, timeout=30)

    def has(self, item: Listed, quality: str, kind: str) -> bool:
        return (self.images / item.file(quality, kind)).exists()

    def add(self, uid: str, item: Listed, quality: str, kind: str, answer: Answer, base: str = BASE) -> None:
        """The file first, then its row: without a row the collection would load it once more, no harm done."""
        with Image.open(BytesIO(answer.body)) as im:  # fails for anything but a picture
            width, height = im.size
        path = item.file(quality, kind)
        write(self.images / path, answer.body)
        row = {"url": f"{base}/{item.path(quality, kind)}", "uid": uid, "lang": item.lang, "serie_id": item.series, "set_id": item.set,
               "card_id": item.number, "quality": quality, "fmt": kind, "source": item.how, "datas_sha1": item.sha1,
               "content_sha1": hashlib.sha1(answer.body).hexdigest(), "path": path, "bytes": len(answer.body), "width": width,
               "height": height, "status": 200, "etag": answer.headers.get("etag"), "last_modified": answer.headers.get("last-modified"),
               "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"), "error": None}
        # Replaces a row only if its file is gone.
        self.db.execute(f"INSERT OR REPLACE INTO images ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
        self.db.commit()


def fetch_cards(wanted: Iterable[tuple[str, Listed]], store: Store, http: Http, quality: str = "high", kind: str = "png") -> Counter:
    """Loads what is not there yet; (uid, listed image) per card."""
    counts: Counter = Counter()
    for uid, item in wanted:
        if store.has(item, quality, kind):
            counts["there"] += 1
            continue
        answer = http.get(item.path(quality, kind))
        if answer.status == 200:
            try:
                store.add(uid, item, quality, kind, answer, http.base)
                counts["loaded"] += 1
                counts["bytes"] += len(answer.body)
            except OSError as exc:
                counts["failed"] += 1
                print(f"{uid}: not a picture ({exc})", flush=True)
        elif answer.status == 404:
            counts["missing"] += 1
        else:
            raise SystemExit(f"{uid}: HTTP {answer.status}, stopped; start again later")
        if counts["loaded"] and counts["loaded"] % 50 == 0:
            print(f"{counts['loaded']} loaded, {counts['bytes'] / 2**20:.0f} MB", flush=True)
    return counts


# ---------------------------------------------------------------- symbols and logos


def symbol_paths(datas: dict) -> list[tuple[str, str]]:
    """(file name, path on the server without its ending) of every listed set symbol and English logo, without
    those of TCG Pocket, which is not printed."""
    out = []
    for folder, lang, key in (("symbols", "univ", "symbol"), ("logos", "en", "logo")):
        for series, sets in datas.get(lang, {}).items():
            if series == "tcgp":
                continue
            out += [(f"{folder}/{t}", f"{lang}/{series}/{t}/{key}") for t, node in sets.items() if isinstance(node, dict) and key in node]
    return out


def fetch_symbol(name: str, path: str, http: Http, folder: Path = OUT) -> Path | None:
    """The local file; PNG, else WebP. If there is neither, an empty file, so that it is asked for only once."""
    for kind in ("png", "webp"):
        file = folder / f"{name}.{kind}"
        if not file.exists():
            answer = http.get(f"{path}.{kind}")
            if answer.status not in (200, 404):
                raise SystemExit(f"{path}: HTTP {answer.status}, stopped; start again later")
            write(file, answer.body if answer.status == 200 else b"")
        if file.stat().st_size:
            return file
    return None


# ----------------------------------------------------------------


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("cards", "symbols"))
    p.add_argument("list", nargs="?", type=Path, help="with cards: a file with one uid per line")
    p.add_argument("--dry-run", action="store_true", help="only count")
    args = p.parse_args()
    if args.what == "cards" and not args.list:
        p.error("cards needs a list")
    index = Index.latest()

    # Symbols.
    if args.what == "symbols":
        paths = symbol_paths(index.datas)
        todo = [x for x in paths if not any((OUT / f"{x[0]}.{k}").exists() for k in ("png", "webp"))]
        print(f"{len(paths)} files, {len(todo)} to load, about {len(todo) * (FILE_PAUSE + 0.2) / 60:.0f} min", flush=True)
        if not args.dry_run:
            with only_one():
                http = Http(pause=FILE_PAUSE)
                got = [fetch_symbol(name, path, http) for name, path in paths]
            print(f"{sum(g is not None for g in got)} there, {got.count(None)} do not exist")
        return

    # Cards.
    uids = list(dict.fromkeys(args.list.read_text().split("\n")))
    by_uid = {c.uid: c for c in cards(images=False)}
    known = [by_uid[u] for u in uids if u in by_uid]
    listed = [(c.uid, item) for c in known if (item := index.find(c))]
    store = Store()
    todo = [x for x in listed if not store.has(x[1], "high", "png")]
    print(f"{len(known)} cards, {len(known) - len(listed)} without a listed image, {len(todo)} to load: "
          f"about {len(todo) * 0.33:.0f} MB, {len(todo) * (CARD_PAUSE + 0.4) / 60:.0f} min", flush=True)
    if not args.dry_run:
        del by_uid, known, listed, index  # 0.4 GB, not needed for the hour that the download may take
        with only_one():
            counts = fetch_cards(todo, store, Http())
        print(f"{counts['loaded']} loaded ({counts['bytes'] / 2**20:.0f} MB), {counts['missing']} do not exist, {counts['failed']} failed")


if __name__ == "__main__":
    main()
