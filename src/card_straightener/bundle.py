"""Our package as the browser loads it (plan 17): a zip of `card_straightener/` without `cli/`.

Used by `scripts/build_offline.py` (the static build) and by the bridge, which serves a zip of the
current source, so the browser detection there always runs the code being edited. No NumPy here:
the build script also runs with a plain python3.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent


def package_zip(package: Path = PACKAGE) -> bytes:
    """The modules of the package and its subpackages except `cli/` and their data files, with fixed timestamps: the same
    sources give the same bytes, and so the same file name (`package_name`)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted([*package.rglob("*.py"), *package.rglob("*.npz")]):
            name = f.relative_to(package)
            if name.parts[0] == "cli":
                continue
            info = zipfile.ZipInfo(f"card_straightener/{name.as_posix()}", date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())
    return buf.getvalue()


def package_entry(data: bytes) -> dict:
    """The manifest entry of a package zip (offline.json `runtime.package`)."""
    digest = hashlib.sha256(data).hexdigest()
    return {"path": f"pyodide/card_straightener-{digest[:8]}.zip", "size": len(data), "sha256": digest}
