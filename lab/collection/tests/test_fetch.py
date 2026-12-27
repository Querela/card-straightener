"""The downloader against a server on this computer: uv run pytest lab/collection/tests"""

from __future__ import annotations

import sqlite3
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import Card
from fetch import Http, Index, Store, fetch_cards, fetch_symbol, symbol_paths

# As the grouping project creates it (pkmn_grouper/download.py).
SCHEMA = """CREATE TABLE images (url TEXT PRIMARY KEY, uid TEXT NOT NULL, lang TEXT NOT NULL, serie_id TEXT, set_id TEXT NOT NULL,
card_id TEXT NOT NULL, quality TEXT NOT NULL, fmt TEXT NOT NULL, source TEXT, datas_sha1 TEXT, content_sha1 TEXT, path TEXT, bytes INTEGER,
width INTEGER, height INTEGER, status INTEGER, etag TEXT, last_modified TEXT, fetched_at TEXT, error TEXT)"""
DATAS = {"en": {"sv": {"sv01": {"001": "a" * 40, "002": "b" * 40, "logo": "c"}}, "swsh": {"swsh9": {"TG17": "d" * 40}}},
         "ja": {"sv": {"sv1s": {"003": "e" * 40}}}, "univ": {"sv": {"sv01": {"symbol": "f"}}, "tcgp": {"A1": {"symbol": "g"}}}}


def png() -> bytes:
    out = BytesIO()
    Image.new("RGB", (24, 33), (200, 10, 10)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def server():
    """Answers with the entries of `answers` (path -> list of (status, headers, body); the last one stays)."""
    answers, asked = {}, []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            options = answers.get(self.path, [(404, {}, b"")])
            status, headers, body = options.pop(0) if len(options) > 1 else options[0]
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    s = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    waits = []
    yield answers, asked, waits, Http(f"http://127.0.0.1:{s.server_port}", 1.0, waits.append)
    s.shutdown()


@pytest.fixture
def store(tmp_path):
    db = sqlite3.connect(tmp_path / "manifest.sqlite")
    db.execute(SCHEMA)
    db.commit()
    db.close()
    return Store(tmp_path / "manifest.sqlite", tmp_path / "images")


def card(folder, series, set_id, number):
    return Card(f"{folder}/{series}/{set_id}/{number}", folder, number, {"id": set_id, "serie": {"id": series}}, {"category": "Pokemon"})


def test_index_finds_exact_other_case_and_parent_set():
    index = Index(DATAS)
    assert index.find(card("data", "sv", "sv01", "001")).how == "datas:exact"
    found = index.find(card("data-asia", "SV", "SV1S", "003"))
    assert (found.how, found.file("high", "png")) == ("datas:casefold", "ja/sv/sv1s/003.high.png")
    assert index.find(card("data", "swsh", "swsh9tg", "TG17")).how == "datas:parent-set:swsh9"
    assert index.find(card("data", "sv", "sv01", "999")) is None


def test_loads_once_and_keeps_what_is_there(server, store):
    answers, asked, waits, http = server
    answers["/en/sv/sv01/001/high.png"] = [(200, {"ETag": "x"}, png())]
    wanted = [("data/sv/sv01/001", Index(DATAS).find(card("data", "sv", "sv01", "001")))]
    assert fetch_cards(wanted, store, http)["loaded"] == 1
    row = store.db.execute("SELECT url, path, width, height, status, datas_sha1, etag, error FROM images").fetchone()
    assert row == (f"{http.base}/en/sv/sv01/001/high.png", "en/sv/sv01/001.high.png", 24, 33, 200, "a" * 40, "x", None)
    assert waits == [1.0] and not list(store.images.rglob("*.part"))
    assert fetch_cards(wanted, store, http)["there"] == 1 and len(asked) == 1


def test_waits_when_asked_to_and_stops_on_errors(server, store):
    answers, asked, waits, http = server
    item = Index(DATAS).find(card("data", "sv", "sv01", "001"))
    answers["/en/sv/sv01/001/high.png"] = [(429, {"Retry-After": "7"}, b""), (503, {}, b""), (200, {}, png())]
    assert fetch_cards([("u", item)], store, http)["loaded"] == 1
    assert waits == [7.0, 2.0, 1.0]
    answers["/en/sv/sv01/002/high.png"] = [(403, {}, b"")]
    with pytest.raises(SystemExit):
        fetch_cards([("v", Index(DATAS).find(card("data", "sv", "sv01", "002")))], store, http)


def test_no_picture_leaves_no_file(server, store):
    answers, _, _, http = server
    answers["/en/sv/sv01/001/high.png"] = [(200, {}, b"<html>")]
    assert fetch_cards([("u", Index(DATAS).find(card("data", "sv", "sv01", "001")))], store, http)["failed"] == 1
    assert not list(store.images.rglob("*.png"))


def test_symbols(server, tmp_path):
    answers, asked, _, http = server
    assert symbol_paths(DATAS) == [("symbols/sv01", "univ/sv/sv01/symbol"), ("logos/sv01", "en/sv/sv01/logo")]
    answers["/en/sv/sv01/logo.webp"] = [(200, {}, b"webp")]
    assert fetch_symbol("logos/sv01", "en/sv/sv01/logo", http, tmp_path).suffix == ".webp"
    assert fetch_symbol("symbols/sv01", "univ/sv/sv01/symbol", http, tmp_path) is None
    n = len(asked)
    assert fetch_symbol("symbols/sv01", "univ/sv/sv01/symbol", http, tmp_path) is None and len(asked) == n


def test_the_grouping_project_accepts_the_rows(server, store):
    """Its own check, if the project is linked and importable (its environment has httpx)."""
    source = Path(__file__).resolve().parents[3] / "data" / "collection" / "src"
    pytest.importorskip("httpx")
    sys.path.insert(0, str(source))
    download = pytest.importorskip("pkmn_grouper.download")
    answers, _, _, http = server
    answers["/en/sv/sv01/001/high.png"] = [(200, {}, png())]
    fetch_cards([("u", Index(DATAS).find(card("data", "sv", "sv01", "001")))], store, http)
    theirs = download.Downloader(download.Manifest(store.images.parent / "manifest.sqlite"), "high", "png", http.base, store.images)
    assert theirs.is_current(download.Target("u", "en", [("en", "sv", "sv01", "001")], "a" * 40, "datas:exact"))
