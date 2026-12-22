"""A static server for the end-to-end checks: the web pages without the /api/ bridge (static mode).

Serves src/web/ as the bridge does (a path missing there is looked up in src/web/public/, as Vite
does), or the folder named by E2E_WEB_ROOT, e.g. E2E_WEB_ROOT=dist/web after `npm run build`.
"""

from __future__ import annotations

import functools
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def web_root() -> Path:
    root = os.environ.get("E2E_WEB_ROOT")
    return (ROOT / root).resolve() if root else ROOT / "src" / "web"


class _Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        found = super().translate_path(path)
        if not os.path.exists(found):
            public = os.path.join(self.directory, "public", os.path.relpath(found, self.directory))
            if os.path.exists(public):
                return public
        return found

    def log_message(self, format, *args) -> None:  # quiet
        pass


class StaticServer:
    """`with StaticServer() as url:` serves web_root() on a free port; url ends with a slash."""

    def __init__(self, root: Path | None = None):
        self.root = root or web_root()

    def __enter__(self) -> str:
        handler = functools.partial(_Handler, directory=str(self.root))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.server.server_address[1]}/"

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()
