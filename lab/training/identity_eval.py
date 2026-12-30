"""Yardstick for the identity: how well do existing methods recognise the Miror cards?

    lab/training/.venv/bin/python lab/training/identity_eval.py art      # same art: pHash and DINOv2-S against the collection
    lab/training/.venv/bin/python lab/training/identity_eval.py print    # language, number and set code: the CardCorpus readers

Input: out/training/miror (miror_cards.py) and gallery.py. The halves (`half`) are fixed by a hash of the file name;
limits may be set on "tune" only. Results per photo: out/training/identity-<method>.json, identity-print.json.
"""

import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from gallery import OUT, ROOT, art, cards, vectors
from PIL import Image

from card_straightener.imageio import read_jsonl

LANGUAGES = {"deu": "de", "jpn": "ja", "eng": "en", "kor": "ko", "ita": "it", "fra": "fr", "spa": "es", "s-chn": "zh-Hans", "t-chn": "zh-Hant", "chn": "zh"}
WEST = {"de", "en", "it", "fr", "es"}
ART_BOX = (0.08, 0.10, 0.92, 0.53)  # as in the grouping project, whose vectors are compared


def half(file: str) -> str:
    return "tune" if hashlib.sha256(("identity" + file).encode()).digest()[0] % 2 else "test"


def queries() -> list[dict]:
    """The photos with their truth: `uid` (of the western counterpart for Asian cards), language, half."""
    from common import cards as collection
    from truth import number_key, set_key

    known = {}
    for c in collection(images=False):
        if c.folder == "data":
            known.setdefault((set_key(c.set["id"]), number_key(c.number)), c.uid)
    out = []
    for r in read_jsonl(ROOT / "examples_miror" / "truth.jsonl"):
        name, number = r["card"].rsplit("-", 1)
        image = OUT / "miror" / (Path(r["file"]).stem + ".png")
        if image.exists():
            out.append(r | {"uid": known[set_key(name), number_key(number)], "lang": LANGUAGES[r["language"]], "half": half(r["file"]), "image": image})
    return out


def art_vectors(images: list[Image.Image], method: str, model=[]) -> np.ndarray:  # noqa: B006
    if method == "phash16":
        from imagehash import phash

        v = np.stack([phash(im, hash_size=16).hash.reshape(-1) for im in images]).astype(np.float32) * 2 - 1
    else:
        import timm
        import torch
        from torchvision import transforms as T

        if not model:
            torch.set_num_threads(4)
            model.append(timm.create_model("vit_small_patch14_dinov2.lvd142m", pretrained=True, num_classes=0, img_size=224).eval())
            model.append(T.Compose([T.Resize((224, 224), T.InterpolationMode.BICUBIC, antialias=True), T.ToTensor(),
                                    T.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))]))
        with torch.inference_mode():
            v = torch.cat([model[0](torch.stack([model[1](im) for im in images[i:i + 16]])) for i in range(0, len(images), 16)]).numpy()
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def same_art() -> None:
    """Pictures are opened at 300 px and in one list only: all of them at full size took 1.4 GB (killed once)."""
    qs = queries()
    full = [Image.open(q["image"]).convert("RGB").resize((300, 419), Image.LANCZOS) for q in qs]
    w, h = full[0].size
    box = (round(ART_BOX[0] * w), round(ART_BOX[1] * h), round(ART_BOX[2] * w), round(ART_BOX[3] * h))
    truth = [art(q["uid"]) for q in qs]
    results = [{"file": q["file"], "uid": q["uid"], "lang": q["lang"], "half": q["half"]} for q in qs]
    for method in sys.argv[2:] or ("phash16", "dinov2_s"):
        both = 0
        for view in ("full", "art"):
            t = time.time()
            v = art_vectors(full if view == "full" else [im.crop(box) for im in full], method)
            ms = 1000 * (time.time() - t) / len(full)
            np.save(OUT / f"miror-{method}-{view}.npy", v)
            uids, gallery = vectors(method, view)
            s = v @ gallery.T
            both = both + s / 2
            show(f"{method} {view}", s, uids, truth, results, ms)
        show(f"{method} both", both, uids, truth, results, 0)
        (OUT / f"identity-{method}.json").write_text(json.dumps(results, indent=1))


def show(name: str, scores: np.ndarray, uids: list[str], truth: list[str], results: list[dict], ms: float) -> None:
    arts = np.array([art(u) for u in uids])
    there = np.array([(arts == t).any() for t in truth])  # is a picture of this art known at all?
    order = np.argsort(-scores, axis=1)[:, :20]
    first, five = [], []
    for i, t in enumerate(truth):
        ranked = list(dict.fromkeys(arts[order[i]]))  # each art once
        first.append(ranked[0] == t)
        five.append(t in ranked[:5])
        results[i][name] = {"right": bool(first[-1]), "five": bool(five[-1]), "known": bool(there[i]), "score": round(float(scores[i, order[i, 0]]), 3),
                            "margin": round(float(scores[i, order[i, 0]] - max((scores[i, j] for j in order[i] if arts[j] != ranked[0]), default=0)), 3),
                            "found": uids[order[i, 0]]}
    first, five = np.array(first), np.array(five)
    west = np.array([r["lang"] in WEST for r in results])
    print(f"{name:14} art known {there.mean():.0%} | of these first right {first[there].mean():.1%}, among five {five[there].mean():.1%} | "
          f"western {first[there & west].mean():.1%}, Asian {first[there & ~west].mean():.1%} | {ms:.0f} ms", flush=True)


def printing() -> None:
    """Language, number and set code read by the CardCorpus models."""
    import torch
    from quaddet_eval import CC

    from cardcorpus_scanner.corner import CornerReader
    from cardcorpus_scanner.language import Classifier
    from cardcorpus_scanner.number_reader import Reader

    torch.set_num_threads(4)
    models = CC / "model" / "models"
    number = Reader(models / "number-reader.safetensors", json.loads((models / "number-reader.json").read_text()), [])
    corner = CornerReader(models / "corner-reader.safetensors", models / "corner-reader.json")
    language = Classifier(models / "language-classifier.onnx")
    step = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    out, times = [], Counter()
    for q in queries()[::step]:
        im = Image.open(q["image"]).convert("RGB")
        r = {k: q[k] for k in ("file", "uid", "lang", "half")}
        for key, read in (("language", lambda im=im: language.guess(im)), ("number", lambda im=im: number.read(im)), ("corner", lambda im=im: corner.read(im))):
            t = time.time()
            r[key] = read()
            times[key] += time.time() - t
        out.append(r)
    (OUT / "identity-print.json").write_text(json.dumps(out, indent=1))
    print({k: f"{1000 * v / len(out):.0f} ms" for k, v in times.items()})
    report_print(out)


def report_print(out: list[dict]) -> None:
    by = defaultdict(list)
    for r in out:
        said = r["language"][0]
        by[r["lang"]].append(said == r["lang"] or (r["lang"] == "zh" and said.startswith("zh")))
    print("language:", {k: f"{sum(v)}/{len(v)}" for k, v in sorted(by.items(), key=lambda x: -len(x[1]))}, f"all {np.mean([x for v in by.values() for x in v]):.1%}")
    count = Counter()
    for r in out:
        if r["lang"] not in WEST:
            continue
        c, n = cards()[r["uid"]], r["number"]
        digits = re.sub(r"\D", "", c["number"])
        if not n:
            count["nothing read"] += 1
        elif n["n"] is not None:
            ok = digits and int(digits) == n["n"]
            count["number and total right" if ok and n["d"] == c["total"] else "number right" if ok else "wrong"] += 1
        else:
            got = re.sub(r"\D", "", n["code"].split("/")[0])
            count["code right" if digits and got and int(got) == int(digits) else "code wrong"] += 1
    print("number, western cards:", dict(count), "of", sum(count.values()))
    print("corner:", Counter(r["corner"]["text"] for r in out if r["corner"]["votes"] >= 5).most_common(15))


if __name__ == "__main__":
    same_art() if sys.argv[1] == "art" else printing()
