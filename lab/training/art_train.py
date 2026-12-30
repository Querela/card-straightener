"""Own small network that recognises the art of a card: MobileNetV4-small, 128 numbers per card, one class per art (ArcFace).

    lab/training/.venv/bin/python lab/training/art_train.py sheet              # made-up photos to look at -> out/training/art/sheet.jpg
    lab/training/.venv/bin/python lab/training/art_train.py speed              # 1 min: how long an epoch takes
    lab/training/.venv/bin/python lab/training/art_train.py train --epochs 40  # stop and start again at any time (same arguments)
    lab/training/.venv/bin/python lab/training/art_train.py train --name NEW --resume art --epochs 2  # further, with all pictures there are now (update.py)
    lab/training/.venv/bin/python lab/training/art_train.py eval [test]        # Miror cards, outline off by 0 to 5 %

Trained only on the scans of the collection. The Miror photos are for measuring: "tune" during the work, "test" once at the end.
"""

import argparse
import hashlib
import json
import math
import os
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from art_photo import SIZE, photo, warp
from gallery import OUT, art, chinese, extra, first_seen, pictures
from seeded_eval import wait_for_memory
from torch import nn

FOLDER = OUT / "art"
MEAN, STD = torch.tensor([0.485, 0.456, 0.406]).view(3, 1, 1), torch.tensor([0.229, 0.224, 0.225]).view(3, 1, 1)
DIMS, SCALE, MARGIN = 128, 32.0, 0.3
RATE, RATE_ARTS = 1.5e-3, 0.3  # learning rates: network, directions of the arts
FURTHER = 0.3  # share of these rates when a trained network goes on with more cards
BATCH = 64
CHECK = 300  # s between checkpoints
PROBE = (0, 100, 200, 400)  # steps with a spot check, then once per epoch
WORSE = 0.15  # so much below the best spot check (or below the start after the last step of PROBE), twice in a row: stop
OFFS = (0, .01, .02, .03, .05)


def cards() -> list[tuple[str, str]]:
    """(uid, file) of all pictures: the collection's, and those loaded from malie.io (missing.py), and the Chinese ones (chinese.py)."""
    return [(u, str(f)) for u, _, _, f in pictures()] + [(u, f) for u, f, _ in extra()] + [(e["uid"], e["file"]) for e in chinese() if e["file"]]


def key(item: tuple[str, str]) -> str:
    """Names a picture and its content; a picture that was replaced nearly always has another size. Without its folder, so that the
    project can be moved."""
    return f"{item[0]} {Path(item[1]).name} {os.stat(item[1]).st_size}"


def weights() -> str:
    """Names the state of the network in use (art.pt)."""
    state = torch.load(FOLDER / "art.pt", weights_only=True)["net"]
    return hashlib.sha256(b"".join(t.numpy().tobytes() for t in state.values())).hexdigest()


def save_index(vectors: np.ndarray, keys: list[str]) -> None:
    """The vectors of the network in use, with its state and the picture each row belongs to."""
    about = json.dumps({"weights": weights(), "keys": keys}).encode()
    for name, write in (("index.npy", lambda f: np.save(f, vectors)), ("index.json", lambda f: f.write(about))):
        with (FOLDER / (name + ".new")).open("wb") as f:
            write(f)
        (FOLDER / (name + ".new")).replace(FOLDER / name)


def load_index() -> np.ndarray:
    """One vector per picture of `cards()`, in its order. An error if pictures were added since: the rows would not fit any more."""
    if json.loads((FOLDER / "index.json").read_text()) != {"weights": weights(), "keys": [key(i) for i in cards()]}:
        raise SystemExit("the pictures or the network have changed since the vectors were made: run update.py vectors")
    return np.load(FOLDER / "index.npy")


def small(items):
    """The scans in the size of the network."""
    return (cv2.resize(read(f), SIZE, interpolation=cv2.INTER_AREA) for _, f in items)


def read(file: str) -> np.ndarray:
    img = cv2.imread(file, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"cannot read {file}")
    return cv2.resize(img, (245, 337), interpolation=cv2.INTER_AREA) if img.shape[0] > 500 else img


def tensor(img: np.ndarray) -> torch.Tensor:
    return (torch.from_numpy(img[..., ::-1].copy()).permute(2, 0, 1).float() / 255 - MEAN) / STD


class Photos(torch.utils.data.Dataset):
    """Made-up photos, another one of each card in each epoch."""

    def __init__(self, items, labels):
        self.items, self.labels, self.epoch = items, labels, 0

    def __len__(self):
        return len(self.items)

    def __getitem__(self, key):
        i, epoch = key
        cv2.setNumThreads(1)
        rng = np.random.default_rng((44, epoch, i))
        return tensor(photo(read(self.items[i][1]), lambda: read(self.items[int(rng.integers(len(self.items)))][1]), rng)), self.labels[i]


class Order(torch.utils.data.Sampler):
    """Each card once per epoch, in an order that only depends on the epoch; begins at `start` (steps) after a restart."""

    def __init__(self, n: int, epoch: int, start: int):
        self.order = np.random.default_rng((45, epoch)).permutation(n)[start * BATCH:]
        self.epoch = epoch

    def __iter__(self):
        return iter([(int(i), self.epoch) for i in self.order])

    def __len__(self):
        return len(self.order)


class Net(nn.Module):
    """RGB (normalised) -> 128 numbers of length 1."""

    def __init__(self, pretrained: bool = True):
        super().__init__()
        import timm

        self.body = timm.create_model("mobilenetv4_conv_small.e2400_r224_in1k", pretrained=pretrained, num_classes=0, global_pool="")
        with torch.no_grad():
            self.body.eval()
            c, h, w = self.body.forward_features(torch.zeros(1, 3, SIZE[1], SIZE[0])).shape[1:]
            self.body.train()
        # Not one average over the card: where something is matters, so the cells are kept, with few channels.
        self.head = nn.Sequential(nn.Conv2d(c, 64, 1, bias=False), nn.BatchNorm2d(64), nn.ReLU(), nn.Flatten(),
                                  nn.Dropout(0.1), nn.Linear(64 * h * w, DIMS, bias=False), nn.BatchNorm1d(DIMS))

    def forward(self, x):
        return nn.functional.normalize(self.head(self.body.forward_features(x)))


class ArcFace(nn.Module):
    """One direction per art; the right one must be nearer by an angle MARGIN than any other."""

    def __init__(self, classes: int):
        super().__init__()
        self.weight = nn.Parameter(nn.functional.normalize(torch.randn(classes, DIMS)))

    def forward(self, v, y, margin: float):
        cos = v @ nn.functional.normalize(self.weight).T
        own = cos.gather(1, y[:, None]).clamp(-1 + 1e-6, 1 - 1e-6)
        angle = (torch.acos(own) + margin).clamp(max=math.pi)
        return nn.functional.cross_entropy(SCALE * cos.scatter(1, y[:, None], torch.cos(angle)), y)


def labels_of(items) -> tuple[list[int], int]:
    number: dict[str, int] = {}
    return [number.setdefault(art(u), len(number)) for u, _ in items], len(number)


def loader(items, labels, epoch: int, start: int = 0):
    return torch.utils.data.DataLoader(Photos(items, labels), BATCH, sampler=Order(len(items), epoch, start), num_workers=2, drop_last=True,
                                       multiprocessing_context="fork", prefetch_factor=3, timeout=300)  # s: an error instead of waiting for ever


def train(epochs: int, name: str, stop_after: float | None = None, rate: float = RATE, rate_arts: float = RATE_ARTS,
          resume: str | None = None, until: str | None = None) -> None:
    """`resume`: go on from the weights of that run, with the pictures there are now. `until`: only arts seen before that day."""
    torch.set_num_threads(4)
    cv2.setNumThreads(1)  # before the first use: the loaders are forked, and hang if OpenCV already has threads here
    torch.manual_seed(44)
    FOLDER.mkdir(exist_ok=True)
    items = [i for i in cards() if not until or first_seen().get(art(i[0]), "") < until]
    labels, classes = labels_of(items)
    net, arc = Net().to(memory_format=torch.channels_last), ArcFace(classes)
    # The directions of the arts move by plain gradient steps. With Adam all 19,874 moved in every step, also those of arts that were not
    # in the batch: the network forgot what it could (63 % -> 2 % in the spot check after 500 steps).
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=0.02)
    opt_arc = torch.optim.SGD(arc.parameters(), 0.1, momentum=0.0)
    per = len(items) // BATCH
    total = per * epochs
    step, file = 0, FOLDER / f"{name}.pt"
    if file.exists():
        state = torch.load(file, weights_only=True)
        if (state["epochs"], state["classes"]) != (epochs, classes):
            raise SystemExit(f"{file} belongs to a run with other cards or epochs; use another --name")
        net.load_state_dict(state["net"])
        arc.load_state_dict(state["arc"])
        opt.load_state_dict(state["opt"])
        step = state["step"]
    else:  # each art starts at what the network says about its picture now
        if resume:
            net.load_state_dict(torch.load(FOLDER / f"{resume}.pt", weights_only=True)["net"])
        kept = FOLDER / f"start-{resume or 'new'}-{len(items)}.npy"  # the same for every run that starts there, 2 min
        if not kept.exists():
            np.save(kept, embed(net, small(items), len(items)))
        start = np.load(kept)
        arc.weight.data.index_copy_(0, torch.tensor(labels), torch.from_numpy(start))
    probe, history = Probe(items), []
    print(f"{len(items)} pictures, {classes} arts, {per} steps per epoch, from step {step} of {total}", flush=True)

    def save():
        new = file.with_suffix(".new")
        torch.save({"net": net.state_dict(), "arc": arc.state_dict(), "opt": opt.state_dict(), "step": step, "epochs": epochs, "classes": classes,
                    "cards": [u for u, _ in items]}, new)
        new.replace(file)

    begin, saved, first, seen = time.time(), time.time(), step, []
    while step < total:
        epoch = step // per
        for x, y in loader(items, labels, epoch, step % per):
            if step in PROBE or step % per == 0:
                history.append(probe(net))
                print(f"spot check, step {step}: {history[-1]:.1%} of made-up photos recognised", flush=True)
                if len(history) > len(PROBE) and max(history[-2:]) < max(max(history) - WORSE, history[0]):
                    raise SystemExit("stopped: the network gets worse")
            net.train()
            # learning rate: up during the first epoch, then down along a cosine; the margin grows over three epochs, but not again
            now = (FURTHER if resume else 1) * min(1, (step + 1) / per) * (0.5 + 0.5 * math.cos(math.pi * step / total))
            opt.param_groups[0]["lr"], opt_arc.param_groups[0]["lr"] = rate * now, rate_arts * now
            loss = arc(net(x.to(memory_format=torch.channels_last)), y, MARGIN * (1 if resume else min(1, step / (3 * per))))
            opt.zero_grad()
            opt_arc.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            opt.step()
            opt_arc.step()
            step += 1
            seen.append(loss.item())
            if step % 50 == 0:
                each = (time.time() - begin) / (step - first)
                print(f"epoch {step / per:6.2f}  loss {np.mean(seen[-50:]):6.3f}  {each * 1000 / BATCH:.1f} ms per picture, {each * (total - step) / 3600:.1f} h left", flush=True)
            if stop_after and time.time() - begin > stop_after:
                print(f"spot check at the end, step {step}: {probe(net):.1%}")
                print(f"one epoch: {(time.time() - begin) / (step - first) * per / 60:.1f} min")
                return
            if time.time() - saved > CHECK or step == total:
                save()
                saved = time.time()
                wait_for_memory()
            if step % per == 0:
                break
        if step in (per, total) or step % (5 * per) == 0:  # after the first epoch too: do real photos profit as well?
            save()
            evaluate(net, "tune")


class Probe:
    """The spot check: are made-up photos of 300 cards found among the scans of 1500? About 10 s. It measures what the training is
    for, while the loss also changes with the margin."""

    def __init__(self, items):
        rng = np.random.default_rng(46)
        files = [items[i][1] for i in rng.permutation(len(items))[:1500]]
        self.scans = [cv2.resize(read(f), SIZE, interpolation=cv2.INTER_AREA) for f in files]
        self.photos = [photo(read(f), lambda: self.scans[-1], rng) for f in files[:300]]

    def __call__(self, net) -> float:
        a, b = embed(net, iter(self.photos), len(self.photos)), embed(net, iter(self.scans), len(self.scans))
        return float(((a @ b.T).argmax(1) == np.arange(len(a))).mean())


@torch.inference_mode()
def embed(net, images, n: int) -> np.ndarray:
    """`images`: an iterator over BGR pictures of the input size."""
    net.eval()
    out, batch = [], []
    for i, im in enumerate(images, 1):
        batch.append(tensor(im))
        if len(batch) == 64 or i == n:
            out.append(net(torch.stack(batch).to(memory_format=torch.channels_last)).numpy())
            batch = []
    return np.concatenate(out)


def evaluate(net, part: str) -> None:
    """First and first five of the right art, with outlines that are off (the same ones as in hash_limits.py: every corner, any direction)."""
    from identity_eval import WEST, queries

    items = cards()
    index = embed(net, small(items), len(items)).astype(np.float32)
    arts = np.array([art(u) for u, _ in items])
    qs = [q for q in queries() if q["half"] == part]
    truth = np.array([art(q["uid"]) for q in qs])
    known, west = np.isin(truth, arts), np.array([q["lang"] in WEST for q in qs])
    views = [cv2.resize(cv2.imread(str(q["image"])), (245, 337), interpolation=cv2.INTER_AREA) for q in qs]
    rng = np.random.default_rng(44)
    for off in OFFS:
        a = rng.uniform(0, 2 * np.pi, (len(qs), 4))
        s = embed(net, (warp(im, off * np.stack([np.cos(b), np.sin(b)], 1)) for im, b in zip(views, a)), len(qs)) @ index.T
        top = [list(dict.fromkeys(arts[o]))[:5] for o in np.argsort(-s, axis=1)[:, :30]]
        right = np.array([t[0] == u for t, u in zip(top, truth)])
        five = np.array([u in t for t, u in zip(top, truth)])
        best = s.max(1)
        print(f"  {part}, corners off {off:4.0%}: first right {right[known].mean():6.1%} (western {right[known & west].mean():.1%}, Asian {right[known & ~west].mean():.1%}), "
              f"among five {five[known].mean():6.1%} | score of right ones, lowest 5 %: {np.quantile(best[right], .05):.2f}, of wrong or unknown, highest 5 %: "
              f"{np.quantile(best[~right], .95) if (~right).any() else 0:.2f}", flush=True)


def sheet() -> None:
    FOLDER.mkdir(exist_ok=True)
    items, rng = cards(), np.random.default_rng(1)
    rows = []
    for i in rng.integers(len(items), size=5):
        img = read(items[i][1])
        rows.append(np.hstack([cv2.resize(img, SIZE), *(photo(img, lambda: read(items[int(rng.integers(len(items)))][1]), rng) for _ in range(8))]))
    cv2.imwrite(str(FOLDER / "sheet.jpg"), np.vstack(rows))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("sheet", "speed", "train", "eval"))
    p.add_argument("part", nargs="?", default="tune", choices=("tune", "test"))
    p.add_argument("--epochs", type=int, default=40)
    p.add_argument("--name", default="art")
    p.add_argument("--minutes", type=float, default=1, help="of the trial `speed`")
    p.add_argument("--rate", type=float, default=RATE)
    p.add_argument("--rate-arts", type=float, default=RATE_ARTS)
    p.add_argument("--resume", help="name of the run whose weights are the start")
    p.add_argument("--until", help="leave out arts first seen on this day or later (2025-09-01), to try how new sets do")
    a = p.parse_args()
    if a.what == "sheet":
        sheet()
    elif a.what == "speed":
        train(a.epochs, "speed", stop_after=60 * a.minutes, rate=a.rate, rate_arts=a.rate_arts)
    elif a.what == "train":
        train(a.epochs, a.name, rate=a.rate, rate_arts=a.rate_arts, resume=a.resume, until=a.until)
    else:
        torch.set_num_threads(4)
        net = Net(pretrained=False)
        net.load_state_dict(torch.load(FOLDER / f"{a.name}.pt", weights_only=True)["net"])
        evaluate(net, a.part)


if __name__ == "__main__":
    main()
