"""Keeps the recognition of card info up to date when there are new sets, languages or pictures. Each step can be repeated; README.md has the whole
procedure, with the steps before (card list, pictures, groups) and after it.

    lab/training/.venv/bin/python lab/training/update.py status            # what is new since the last time, and what to do next (10 s)
    lab/training/.venv/bin/python lab/training/update.py vectors           # vectors of new pictures only; of all after training (2 min)
    lab/training/.venv/bin/python lab/training/update.py measure           # are new arts found as well as trained ones? (1 min); --name RUN: with another network
    lab/training/.venv/bin/python lab/training/update.py release models-2  # collects the files of a release, with checksums; publishes nothing
"""

import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import date
from pathlib import Path

import cv2
import numpy as np
import torch
from art_photo import photo
from art_train import FOLDER, Net, embed, key, load_index, read, save_index, small, weights
from art_train import cards as pictured
from gallery import OUT, ROOT, art, cards
from link import LIMIT, all_names

HISTORY = Path(__file__).with_name("updates.jsonl")
PHOTOS = 1500  # made-up photos of each kind: a difference of 1 % is clear
WORSE = 0.02  # train again if arts that were not in the training are found so much less often than the others


def network(name: str) -> tuple[Net, set[str]]:
    """A trained network, and the arts it was trained with (by their cards, as linking may name an art after another card)."""
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    state = torch.load(FOLDER / f"{name}.pt", weights_only=True)
    net = Net(pretrained=False)
    net.load_state_dict(state["net"])
    return net, {art(u) for u in state["cards"]}


def of_set(uid: str) -> str:
    return f"{'Asia ' if uid.startswith('data-asia') else ''}{cards()[uid]['set']}"


def vectors_there() -> dict[str, np.ndarray]:
    """Picture -> vector, of those the network in use has made; none if it has been trained since."""
    about = json.loads((FOLDER / "index.json").read_text())
    return dict(zip(about["keys"], np.load(FOLDER / "index.npy"))) if about["weights"] == weights() else {}


def status() -> None:
    items, known = pictured(), set(vectors_there())
    new = [i for i in items if key(i) not in known]
    trained = network("art")[1]
    print(f"{len(cards())} cards, {len(items)} pictures; {len(new)} pictures without a vector, {len(known - {key(i) for i in items})} vectors without their picture")
    if new:
        print("  new by set:", dict(Counter(of_set(u) for u, _ in new).most_common(20)))
    untrained = {art(u) for u, _ in items} - trained
    print(f"{len(untrained)} arts the network was not trained with")
    # Cards nobody has a picture of are only found by number and name: the newest sets first, as their pictures come later.
    seen, lacking, days = {art(u) for u, _ in items}, Counter(), {}
    for uid, c in cards().items():
        if art(uid) not in seen and "/tcgp/" not in uid:
            lacking[of_set(uid)] += 1
            days[of_set(uid)] = c.get("date") or ""
    print("newest sets with cards without any picture:", {s: lacking[s] for s in sorted(lacking, key=lambda s: days[s], reverse=True)[:8]})
    print("next:", "vectors" if new else "measure" if untrained else "nothing to do, unless the card list was refreshed (then link.py --register, export_known.py)")


def vectors() -> None:
    items = pictured()
    keys = [key(i) for i in items]
    old = vectors_there()
    new = [n for n, k in enumerate(keys) if k not in old]
    if new:
        old |= zip([keys[n] for n in new], embed(network("art")[0], small([items[n] for n in new]), len(new)).astype(np.float32))
    save_index(np.stack([old[k] for k in keys]), keys)
    print(f"{len(new)} vectors made, {len(items) - len(new)} kept; next: link.py --register")


def measure(name: str) -> dict:
    """Made-up photos of arts that were in the training and of those that were not, looked up among all pictures."""
    net, trained = network(name)
    items = pictured()
    index = load_index() if name == "art" else embed(net, small(items), len(items))
    arts = np.array([art(u) for u, _ in items])
    rng = np.random.default_rng(47)
    result: dict = {"date": date.today().isoformat(), "network": name, "cards": len(cards()), "pictures": len(items)}
    for kind, there in (("trained", True), ("new", False)):
        rows = np.flatnonzero([(a in trained) == there and "/tcgp/" not in u for a, (u, _) in zip(arts, items)])
        if not len(rows):
            continue
        chosen = rng.choice(rows, PHOTOS, replace=len(rows) < PHOTOS)
        made = (photo(read(items[i][1]), lambda: read(items[int(rng.integers(len(items)))][1]), rng) for i in chosen)
        s = embed(net, made, PHOTOS) @ index.T
        # Equal scans with the same name count as right: link.py leaves energies apart, so their reprints are arts of their own.
        right = np.array([arts[j] == arts[i] or bool(index[j] @ index[i] >= LIMIT and all_names(items[j][0]) & all_names(items[i][0])) for i, j in zip(chosen, s.argmax(1))])
        own = np.array([row[arts == arts[i]].max() for row, i in zip(s, chosen)])
        other = np.array([row[arts != arts[i]].max() for row, i in zip(s, chosen)])
        result[kind] = {"arts": len(set(arts[rows])), "right": round(float(right.mean()), 4), "likeness, lowest 5 %": round(float(np.quantile(own, .05)), 3),
                        "ahead of the next art, median": round(float(np.median(own - other)), 3)}
        wrong = Counter(of_set(items[i][0]) for i in chosen[~right])
        print(f"{kind}: {result[kind]}; wrong in: {dict(wrong.most_common(6))}", flush=True)
    if "new" in result and "trained" in result:
        less = result["trained"]["right"] - result["new"]["right"]
        print(f"new arts are found {less:.1%} less often:", "train further (README.md)" if less > WORSE else "no training needed")
    with HISTORY.open("a") as f:
        f.write(json.dumps(result) + "\n")
    print("the last ones:", *HISTORY.read_text().splitlines()[-3:], sep="\n  ")
    return result


NOTICE = """Files of Card Straightener for the recognition of cards (`{tag}`).

- `art-8bit.onnx`: our own network, trained by this project; it started from timm's MobileNetV4-small ImageNet weights (Apache License 2.0)
- `known-cards.npz`: our own list of known cards: names, sets and numbers from TCGdex (MIT, TCGdex-MIT.txt), malie.io and tcg.mik.moe, and 128 numbers per picture. No pictures
- `number.onnx`: the number reader of CardCorpus (Apache License 2.0, CardCorpus-NOTICE.txt), converted to ONNX, the weights are the same

What this project made of these is under the Apache License 2.0 (Apache-2.0.txt).

_Pokémon and Pokémon character names are trademarks of Nintendo, Creatures and GAME FREAK. This project is not produced, endorsed or supported by them._
"""


def release(tag: str) -> None:
    """Collects the files of a release and its notices, and compares them with models.py. Publishes nothing."""
    from card_straightener.models import MODELS, OWN

    target = OUT / "release" / tag
    if target.exists():
        raise SystemExit(f"{target} is there; a published release is never changed, use the next number (or delete the folder if it was not published)")
    if lacking := [f for f in ("cards.json", "art/art.pt", "art/index.json", "models/art-8bit.onnx") if not (OUT / f).exists()]:
        raise SystemExit(f"{OUT} lacks {', '.join(lacking)}. The training data is not in git: copy out/training from the folder where the "
                         "training ran, or make it anew (lab/training/README.md)")
    load_index()  # stops if the vectors do not fit the pictures
    target.mkdir(parents=True)
    wanted = {Path(f.path).name: f.sha256 for m in MODELS.values() for f in m["files"] if f.url.startswith(f"{OWN}/")}
    fits = OWN.endswith(f"/{tag}")
    for name in ("art-8bit.onnx", "known-cards.npz", "number.onnx"):
        shutil.copy2(OUT / "models" / name, target)
        digest = hashlib.sha256((target / name).read_bytes()).hexdigest()
        fits &= digest == wanted.get(name)
        print(f"{name:16} {(target / name).stat().st_size / 1e6:4.1f} MB  {digest}{'' if digest == wanted.get(name) else '  <- another one in models.py'}")
    for name in ("Apache-2.0.txt", "CardCorpus-NOTICE.txt", "TCGdex-MIT.txt"):
        shutil.copy2(ROOT / "src" / "web" / "public" / "licenses" / name, target)
    (target / "NOTICE.txt").write_text(NOTICE.format(tag=tag))
    print(f"-> {target}")
    print("models.py fits: ready to publish (docs/publishing-models.md)" if fits else f"models.py does not fit yet: set OWN to {tag} and the checksums above, then delete the folder and repeat")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("status", "vectors", "measure", "release"))
    p.add_argument("tag", nargs="?", help="of the release")
    p.add_argument("--name", default="art")
    a = p.parse_args()
    if a.what == "release":
        if not a.tag:
            p.error("release needs a name, e.g. models-2")
        release(a.tag)
    elif a.what == "vectors":
        vectors()
    elif a.what == "measure":
        measure(a.name)
    else:
        status()


if __name__ == "__main__":
    main()
