"""Download the models compared in plan 30 into .models/lineart/ (about 310 MB, one after the other).

Each file is pinned to a revision and checked by SHA-256; what is there already is kept.
  uv run lab/lineart-eval/fetch.py
"""

from __future__ import annotations

import shutil
import time
import urllib.request

from card_straightener import MODELS_DIR
from card_straightener.imageio import file_sha256

DIR = MODELS_DIR / "lineart"
# local name -> (Hugging Face repository, revision, file, sha256)
FILES = {
    "informative-anime.onnx": ("ipsilondev/informative-drawings-onnx", "8b82fc0163faed5e4e2c002c51cfa9cdaddee1cc", "anime.onnx",
                               "d0317ccb8713dfa45dbbfc6f51c038aa4d94d5ae4dd568eb0cfb8c2f91e3bd1c"),
    "informative-contour.onnx": ("ipsilondev/informative-drawings-onnx", "8b82fc0163faed5e4e2c002c51cfa9cdaddee1cc", "contour.onnx",
                                 "df4e518f3a958d2eba69cbc4e1fea63d3b0feb57f6aa4f8315a7575efcbc5e11"),
    "u2netp.onnx": ("nfa04/u2netp-onnx", "8e72726f035efc3d1918c96b020d536f2b69ba0c", "u2netp.onnx",
                    "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"),
    "slimsam-encoder.onnx": ("vikasghodke/quietchip-slimsam-lowmem-onnx", "494e75775fcfad314f18e8b46a50dfc893cbe4da",
                             "onnx/vision_encoder_quantized.onnx",
                             "75601d10da50c75568dc5fb27723fa633a8b1c3db4b3b8e828d8486e2a42ed32"),
    "slimsam-decoder.onnx": ("vikasghodke/quietchip-slimsam-lowmem-onnx", "494e75775fcfad314f18e8b46a50dfc893cbe4da",
                             "onnx/prompt_encoder_mask_decoder_quantized.onnx",
                             "cb90b279f549d2cab7fd6e20c38522438c65d84bdcca3d2a764cff7d857fdce2"),
    "animevideov3-256.onnx": ("Tomoali/realesr-animevideov3-onnx", "903f497f80951d432ca187d50d4df7ccddf822bb",
                              "animevideov3_nchw_256x256_fp32.onnx",
                              "139f166bd2b955c7d4cd31ca2616eb97dacc4365c1c315d880735ce72a0663d9"),
    "manga-line-fp16.onnx": ("hironow/MangaLineExtraction-ONNX", "2cf818fd73462c67c9e5d2c2b338723e98aa29b1", "line-fp16.onnx",
                             "ef72b54c9660a94f9f348821b7c47f067ac0f7a43862e2111d9e261387f3d050"),
    "isnet-anime.onnx": ("skytnt/anime-seg", "493cb60893f47441b26ec4fb9a306bce9e342982", "isnetis.onnx",
                         "f15622d853e8260172812b657053460e20806f04b9e05147d49af7bed31a6e99"),
}


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    for name, (repo, rev, path, sha) in FILES.items():
        target = DIR / name
        if target.exists():
            print(f"ok      {name}", flush=True)
            continue
        t, tmp = time.time(), target.with_suffix(".part")
        req = urllib.request.Request(f"https://huggingface.co/{repo}/resolve/{rev}/{path}", headers={"User-Agent": "card-straightener"})
        with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as out:
            shutil.copyfileobj(resp, out)
        if file_sha256(tmp) != sha:
            tmp.unlink()
            raise SystemExit(f"checksum mismatch: {name}")
        tmp.replace(target)
        print(f"saved   {name}  {target.stat().st_size / 1e6:.1f} MB in {time.time() - t:.0f} s", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
