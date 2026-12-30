"""Own network and picture hash together: which art is it, and is the card known at all?

    lab/training/.venv/bin/python lab/training/together.py [tune|test] [straightened cards of extract --official]      # 1 min

"Unknown" is tried by taking the art of each card out of the index: the best score left is what a card we do not have would get.
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from art_train import FOLDER, SIZE, Net, cards, embed, load_index
from gallery import ROOT, all_hashes, art, energies
from identity_eval import ART_BOX, WEST, art_vectors, queries
from PIL import Image


def network() -> Net:
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    net = Net(pretrained=False)
    net.load_state_dict(torch.load(FOLDER / "art.pt", weights_only=True)["net"])
    return net


def known() -> list[str]:
    """The cards of the index: those of the training, and the energies TCGdex does not have."""
    return [u for u, _ in cards()] + [e["uid"] for e in energies()]


def scores(files: list[Path], net) -> dict[str, np.ndarray]:
    """Likeness of each photo to each picture of the index (columns: known()), by the network and by the hash."""
    index = load_index()
    if energies():
        index = np.concatenate([index, embed(net, (cv2.resize(cv2.imread(e["file"]), SIZE, interpolation=cv2.INTER_AREA) for e in energies()), len(energies()))])
    images = [cv2.resize(cv2.imread(str(f)), SIZE, interpolation=cv2.INTER_AREA) for f in files]
    own = embed(net, iter(images), len(images)) @ index.T
    views = []
    for f in files:
        card = Image.open(f).convert("RGB")
        w, h = card.size
        views += [card.resize((300, 420)), card.crop(tuple(round(k * n) for k, n in zip(ART_BOX, (w, h, w, h))))]
    v, column = art_vectors(views, "phash16"), {u: i for i, u in enumerate(known())}
    hashed = np.full_like(own, -1)
    (uids, full), (_, window) = all_hashes("full"), all_hashes("art")
    at = [i for i, u in enumerate(uids) if u in column]
    hashed[:, [column[uids[i]] for i in at]] = ((v[::2] @ full.T + v[1::2] @ window.T) / 2)[:, at]
    return {"network": own, "hash": hashed, "both": own + hashed}


def main(part: str = "tune", folder: str = str(ROOT / "examples_miror" / "straight")) -> None:
    net, items = network(), known()
    arts = np.array([art(u) for u in items])
    qs = [q for q in queries() if q["half"] == part and art(q["uid"]) in set(arts)]
    truth, west = np.array([art(q["uid"]) for q in qs]), np.array([q["lang"] in WEST for q in qs])
    for name, files in (("QuadDet + refinement", [q["image"] for q in qs]), ("extract --official", [Path(folder) / f"{Path(q['file']).stem}-official.png" for q in qs])):
        for how, s in scores(files, net).items():
            first, best = s.argmax(1), s.max(1)
            right = arts[first] == truth
            without = np.where(arts[None] == truth[:, None], -9, s).max(1)  # as if the card were unknown
            limits = np.quantile(without, (.95, .99))
            print(f"{name:21} {how:8} right {right.mean():6.1%} (western {right[west].mean():.1%}, Asian {right[~west].mean():.1%}) | above the best score of 95 / 99 % "
                  f"of unknown cards ({limits[0]:.2f} / {limits[1]:.2f}): {(best[right] > limits[0]).mean():.1%} / {(best[right] > limits[1]).mean():.1%} of the right ones")
            if how == "both" or name.startswith("Quad") and how == "network":
                for i in np.flatnonzero(~right):
                    print(f"      {qs[i]['file']} [{qs[i]['lang']}] list {qs[i]['uid']} {s[i][arts == truth[i]].max():.2f}, found {items[first[i]]} {best[i]:.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
