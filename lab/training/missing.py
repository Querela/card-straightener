"""Makes the pictures of malie.io known to gallery.py: those of English cards since Scarlet & Violet that TCGdex has none of. They are loaded in the
card data project (data/collection): `pkmn-cards malie fetch --missing`, then `pkmn-cards catalogue build`.

    lab/training/.venv/bin/python lab/training/missing.py                 # counts only
    lab/training/.venv/bin/python lab/training/missing.py --register      # -> out/training/extra.json, extra-phash16.npz (about 1 min)
"""

import argparse
import json
from pathlib import Path

import numpy as np
from common import COLLECTION, query
from gallery import OUT, art, vectors

SAME = 0.6  # likeness of two scans of the same art (a photo of it has about 0.3 and more)


def missing() -> list[tuple[str, Path]]:
    """(uid in TCGdex, picture of malie.io) of the cards without a picture from TCGdex; not the ones with a stamp or another foil, as their art is known."""
    rows = query("""SELECT l.b, i.path FROM card_links l JOIN images i ON i.uid = l.a WHERE l.source = 'malie' AND l.kind = 'same_print' AND l.detail IS NULL AND i.problem IS NULL
                    AND NOT EXISTS (SELECT 1 FROM images t WHERE t.uid = l.b AND t.source = 'tcgdex' AND t.quality = 'low' AND t.problem IS NULL) ORDER BY l.a""")
    return [(uid, COLLECTION / path) for uid, path in rows]


def register(todo: list[tuple[str, Path]]) -> None:
    """Writes extra.json for gallery.py: [uid, file, art]. A card that looks like a known one (picture hash, whole card and art window) gets its art:
    it is a reprint. The files are relative to the project, through its link to the collection."""
    from identity_eval import ART_BOX, art_vectors
    from PIL import Image

    (uids, full), (_, window) = vectors("phash16", "full"), vectors("phash16", "art")
    rows, joined, hashes = [], 0, []
    for uid, file in todo:
        with Image.open(file) as im:
            card = Image.new("RGB", im.size, (128, 128, 128))
            card.paste(im, mask=im.getchannel("A") if im.mode == "RGBA" else None)
        w, h = card.size
        views = [card, card.crop(tuple(round(k * n) for k, n in zip(ART_BOX, (w, h, w, h))))]
        hashes.append(art_vectors(views, "phash16"))
        score = (hashes[-1][:1] @ full.T + hashes[-1][1:] @ window.T)[0] / 2
        same = score.max() >= SAME
        joined += same
        rows.append([uid, str(Path("data/collection") / file.relative_to(COLLECTION)), art(uids[int(score.argmax())]) if same else art(uid)])
    (OUT / "extra.json").write_text(json.dumps(rows))
    np.savez(OUT / "extra-phash16.npz", full=np.stack(hashes)[:, 0], art=np.stack(hashes)[:, 1])
    print(f"registered {len(rows)}, {joined} of them with an art that is known")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--register", action="store_true", help="add the pictures to the known cards (extra.json)")
    args = p.parse_args()
    todo = missing()
    print(len(todo), "cards have a picture only from malie.io")
    if args.register:
        register(todo)
