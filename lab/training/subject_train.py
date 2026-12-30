"""Trial: one small network for the subject of the art (line art), taught by the two open models the line art uses now (lineart/subject.py).

    lab/training/.venv/bin/python lab/training/subject_train.py label 3000   # masks of the two teachers, about 2 s per card; goes on where it stopped
    lab/training/.venv/bin/python lab/training/subject_train.py look         # sheet of labels -> out/training/subject/labels.jpg
    lab/training/.venv/bin/python lab/training/subject_train.py train        # goes on where it stopped, checks itself after each epoch
    lab/training/.venv/bin/python lab/training/subject_train.py eval         # 30 cards kept apart and the 10 of lab/lineart-eval -> eval.jpg

There is no truth by hand: overlap is measured against the teachers, so the sheets have to be looked at.
"""

import importlib.util
import sys
import time

import cv2
import numpy as np
import torch
from art_train import MEAN, STD, cards, wait_for_memory
from gallery import OUT, ROOT, art
from gallery import cards as known
from torch import nn

from card_straightener import models
from card_straightener.art import art_window, cut
from card_straightener.debug import put_text
from card_straightener.lineart import subject

FOLDER = OUT / "subject"
LARGE = 1024  # px, long side of the picture the teachers see
SIDE = 320  # px, square, as the input of u2netp
KEPT_APART = 30  # the first ones of the list, never trained with
AGREE = 0.3  # overlap of the two teachers; below it one of them is wrong, and nobody knows which
BATCH, EPOCHS, RATE = 16, 16, 2e-3


def chosen() -> list[tuple[str, str]]:
    """(uid, file): one picture per art, in random order, without energies and without the arts of the cards in examples/."""
    seen, out = {art(u) for u in known() if u.split("/")[-2] + "-" + u.split("/")[-1] in ("sm8-206", "sm9-53", "svp-75", "svp-075", "ex6-63", "swsh9tg-TG17", "2021swsh-6")}, []
    items = cards()
    for i in np.random.default_rng(48).permutation(len(items)):
        uid, file = items[i]
        if known()[uid]["category"] != "Energy" and "/tcgp/" not in uid and art(uid) not in seen:
            seen.add(art(uid))
            out.append((uid, file))
    return out


def picture(file: str) -> np.ndarray:
    """The art, enlarged smoothly as the line art does it: on the blocks of a 200 px picture ISNet finds nothing."""
    card = cv2.imread(file)
    img = cut(card, art_window(card))
    s = LARGE / max(img.shape[:2])
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4 if s > 1 else cv2.INTER_AREA)


def label(count: int) -> None:
    """One file per card: the art and both masks (0: this teacher found nothing)."""
    (FOLDER / "labels").mkdir(parents=True, exist_ok=True)
    begin, done = time.time(), 0
    for n, (_, file) in enumerate(chosen()[:count]):
        target = FOLDER / "labels" / f"{n:05}.npz"
        if target.exists():
            continue
        img = picture(file)
        found = [subject.find(img, (name,)) for name in subject.NAMES]
        np.savez_compressed(target, image=cv2.resize(img, (SIDE, SIDE), interpolation=cv2.INTER_AREA), shape=img.shape[:2],
                            **{k: cv2.resize(m if m is not None else np.zeros(img.shape[:2], np.uint8), (SIDE, SIDE), interpolation=cv2.INTER_NEAREST) for k, m in zip(subject.NAMES, found)})
        done += 1
        if done % 100 == 0:
            each = (time.time() - begin) / done
            print(f"{n + 1} of {count}, {each:.2f} s per card, {each * (count - n - 1) / 60:.0f} min left", flush=True)
            wait_for_memory()


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max((a | b).sum(), 1))


def target(z) -> np.ndarray | None:
    """What the line art would take, or None if the teachers contradict each other or find nothing."""
    a, b = z["subject"], z["figure"]
    if not a.any() and not b.any() or a.any() and b.any() and overlap(a, b) < AGREE:
        return None
    return a | b


def load() -> tuple[np.ndarray, np.ndarray, list[int]]:
    images, masks, numbers, n = [], [], [], {"both": 0, "only subject": 0, "only figure": 0, "nothing": 0, "contradict": 0}
    for file in sorted((FOLDER / "labels").glob("*.npz")):
        with np.load(file) as z:
            m, a, b = target(z), z["subject"].any(), z["figure"].any()
            n["nothing" if not a and not b else "contradict" if m is None else "both" if a and b else "only subject" if a else "only figure"] += 1
            if m is not None:
                images.append(z["image"])
                masks.append(m)
                numbers.append(int(file.stem))
    print(n)
    return np.stack(images), np.stack(masks), numbers


class Net(nn.Module):
    """RGB (normalised), 320 x 320 -> how sure each pixel belongs to the subject (before the sigmoid), 160 x 160."""

    def __init__(self, pretrained: bool = True):
        super().__init__()
        import timm

        self.body = timm.create_model("mobilenetv4_conv_small.e2400_r224_in1k", pretrained=pretrained, features_only=True)
        wide = 48
        self.side = nn.ModuleList(nn.Sequential(nn.Conv2d(c, wide, 1, bias=False), nn.BatchNorm2d(wide)) for c in self.body.feature_info.channels())
        self.mix = nn.ModuleList(nn.Sequential(nn.Conv2d(wide, wide, 5, padding=2, groups=wide, bias=False), nn.Conv2d(wide, wide, 1, bias=False), nn.BatchNorm2d(wide), nn.ReLU())
                                 for _ in self.side)
        self.out = nn.Conv2d(wide, 1, 1)

    def forward(self, x):
        y = None
        for f, side, mix in zip(reversed(self.body(x)), reversed(self.side), reversed(self.mix)):
            f = side(f)
            y = mix(f if y is None else f + nn.functional.interpolate(y, size=f.shape[2:], mode="bilinear", align_corners=False))
        return self.out(y)


def tensors(images: np.ndarray) -> torch.Tensor:
    x = torch.from_numpy(images[..., ::-1].copy()).permute(0, 3, 1, 2).float() / 255
    return ((x - MEAN) / STD).to(memory_format=torch.channels_last)


def changed(images: np.ndarray, masks: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Mirrored, another part of the picture, other light."""
    a, b = [], []
    for img, m in zip(images, masks):
        s = SIDE / (SIDE * rng.uniform(0.7, 1.1))
        room = SIDE * (1 - s)
        t = np.float32([[s, 0, rng.uniform(min(room, 0), max(room, 0))], [0, s, rng.uniform(min(room, 0), max(room, 0))]])
        img, m = cv2.warpAffine(img, t, (SIDE, SIDE), borderMode=cv2.BORDER_REPLICATE), cv2.warpAffine(m, t, (SIDE, SIDE), flags=cv2.INTER_NEAREST)
        if rng.random() < 0.5:
            img, m = img[:, ::-1], m[:, ::-1]
        a.append(np.clip(img * rng.uniform(0.8, 1.2, 3) + rng.uniform(-20, 20), 0, 255).astype(np.uint8))
        b.append(m)
    return np.stack(a), np.stack(b)


@torch.inference_mode()
def predict(net: Net, images: np.ndarray) -> np.ndarray:
    net.eval()
    return np.concatenate([nn.functional.interpolate(net(tensors(images[i:i + 8])), size=(SIDE, SIDE), mode="bilinear").sigmoid().numpy()[:, 0] for i in range(0, len(images), 8)])


def train() -> None:
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    torch.manual_seed(48)
    images, masks, numbers = load()
    apart, check = np.array(numbers) < KEPT_APART, np.arange(len(numbers)) % 20 == 0
    rows, checked = np.flatnonzero(~apart & ~check), np.flatnonzero(~apart & check)
    net = Net().to(memory_format=torch.channels_last)
    opt = torch.optim.AdamW(net.parameters(), RATE, weight_decay=0.02)
    file, first, history = FOLDER / "subject.pt", 0, []
    if file.exists():
        state = torch.load(file, weights_only=True)
        net.load_state_dict(state["net"])
        opt.load_state_dict(state["opt"])
        first, history = state["epoch"], state["history"]
    per = len(rows) // BATCH
    print(f"{len(rows)} cards to train with, {len(checked)} to check, {sum(p.numel() for p in net.parameters()) / 1e6:.1f}M parameters, from epoch {first}", flush=True)
    for epoch in range(first, EPOCHS):
        net.train()
        rng, losses, begin = np.random.default_rng((49, epoch)), [], time.time()
        order = rng.permutation(rows)
        for i in range(per):
            opt.param_groups[0]["lr"] = float(RATE * min(1, (epoch * per + i + 1) / per) * (0.5 + 0.5 * np.cos(np.pi * (epoch * per + i) / (EPOCHS * per))))
            pick = order[i * BATCH:(i + 1) * BATCH]
            a, b = changed(images[pick], masks[pick], rng)
            y = nn.functional.interpolate(net(tensors(a)), size=(SIDE, SIDE), mode="bilinear")[:, 0]
            t = torch.from_numpy(b.copy()).float()
            p = y.sigmoid()
            dice = 1 - (2 * (p * t).sum((1, 2)) + 1) / (p.sum((1, 2)) + t.sum((1, 2)) + 1)
            loss = nn.functional.binary_cross_entropy_with_logits(y, t) + dice.mean()
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            opt.step()
            losses.append(loss.item())
        found = predict(net, images[checked]) > 0.5
        history.append(float(np.mean([overlap(f.astype(np.uint8), masks[k]) for f, k in zip(found, checked)])))
        print(f"epoch {epoch + 1}: loss {np.mean(losses):.3f}, overlap with the teachers {history[-1]:.3f}, {time.time() - begin:.0f} s", flush=True)
        if len(history) > 3 and max(history[-2:]) < max(history) - 0.1:
            raise SystemExit("stopped: the network gets worse")
        torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "epoch": epoch + 1, "history": history}, file)
        wait_for_memory()


def shaded(img: np.ndarray, mask: np.ndarray | None, title: str) -> np.ndarray:
    img = cv2.resize(img, (240, 240), interpolation=cv2.INTER_AREA)
    if mask is not None:
        m = cv2.resize(mask.astype(np.uint8), (240, 240), interpolation=cv2.INTER_NEAREST)[..., None]
        img = np.where(m > 0, img, (img * 0.3 + np.array([0, 0, 90])).astype(np.uint8))
    put_text(img, title, (6, 18), scale=0.45)
    return img


def look(count: int = 36) -> None:
    cells = []
    for file in sorted((FOLDER / "labels").glob("*.npz"))[:count]:
        with np.load(file) as z:
            m = target(z)
            cells.append(np.hstack([shaded(z["image"], None, file.stem), shaded(z["image"], z["subject"], "u2netp"), shaded(z["image"], z["figure"], "ISNet" if m is not None else "ISNet (dropped)")]))
    cells += [np.zeros_like(cells[0])] * (-len(cells) % 3)
    cv2.imwrite(str(FOLDER / "labels.jpg"), np.vstack([np.hstack(cells[i:i + 3]) for i in range(0, len(cells), 3)]))


def evaluate() -> None:
    torch.set_num_threads(4)
    spec = importlib.util.spec_from_file_location("lineart_common", ROOT / "lab" / "lineart-eval" / "common.py")  # lab/collection has a common.py, too
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    net = Net(pretrained=False)
    net.load_state_dict(torch.load(FOLDER / "subject.pt", weights_only=True)["net"])
    rows = []
    for n in range(KEPT_APART):
        with np.load(FOLDER / "labels" / f"{n:05}.npz") as z:
            rows.append((f"{n:05}", z["image"], z["subject"], z["figure"]))
    for name in common.CARDS:
        img = common.enlarge(common.art(name), LARGE)
        found = [subject.find(img, (k,)) for k in subject.NAMES]
        rows.append((name, cv2.resize(img, (SIDE, SIDE), interpolation=cv2.INTER_AREA), *(cv2.resize(m if m is not None else np.zeros(img.shape[:2], np.uint8), (SIDE, SIDE), interpolation=cv2.INTER_NEAREST) for m in found)))
    t = time.perf_counter()
    mine = (predict(net, np.stack([r[1] for r in rows])) > 0.5).astype(np.uint8)
    print(f"{1000 * (time.perf_counter() - t) / len(rows):.0f} ms per card")
    cells, sums = [], {"own": [], "u2netp alone": [], "ISNet alone": []}
    for (name, img, a, b), m in zip(rows, mine):
        both = a | b
        if both.any():
            for k, x in zip(sums, (m, a, b)):
                sums[k].append(overlap(x, both))
        cells.append(np.hstack([shaded(img, None, name[:26]), shaded(img, both, "both open models"), shaded(img, m, "own network")]))
    print({k: f"overlap with both together: mean {np.mean(v):.2f}, below 0.5 on {sum(x < 0.5 for x in v)} of {len(v)}" for k, v in sums.items()})
    cells += [np.zeros_like(cells[0])] * (-len(cells) % 3)
    cv2.imwrite(str(FOLDER / "eval.jpg"), np.vstack([np.hstack(cells[i:i + 3]) for i in range(0, len(cells), 3)]))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "label":
        assert all(models.available(n) for n in subject.NAMES), "both models are needed in .models/"
        label(int(sys.argv[2]))
    elif what in ("look", "train", "eval"):
        {"look": look, "train": train, "eval": evaluate}[what]()
    else:
        raise SystemExit(__doc__)
