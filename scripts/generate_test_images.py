#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "numpy>=1.26",
#   "opencv-python-headless>=4.10",
# ]
# ///

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import cv2
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STANDARD_CARD_RATIO = 63.0 / 88.0


def read_official_references(path: Path) -> list[dict[str, object]]:
    references: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("official") is True:
            references.append(item)
    return references


def random_background(rng: random.Random, width: int, height: int) -> np.ndarray:
    colors = [
        rng.randint(20, 245),
        rng.randint(20, 245),
        rng.randint(20, 245),
    ]
    xx = np.linspace(0, 1, width, dtype=np.float32)[None, :].repeat(height, axis=0)
    yy = np.linspace(0, 1, height, dtype=np.float32)[:, None].repeat(width, axis=1)
    noise = np.random.default_rng(rng.randint(0, 2**31 - 1)).normal(0, 12, (height, width, 1))
    base = np.zeros((height, width, 3), dtype=np.float32)
    for channel in range(3):
        shade = colors[channel] * (1 - 0.3 * xx - 0.15 * yy)
        base[:, :, channel] = shade
    base = np.clip(base + noise, 0, 255).astype(np.uint8)
    return base


def perspective_card(
    rng: random.Random,
    canvas: np.ndarray,
    card: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    height, width = canvas.shape[:2]
    card_width = rng.randint(int(width * 0.38), int(width * 0.68))
    card_height = int(card_width / STANDARD_CARD_RATIO)
    center_x = rng.randint(card_width // 2 + 20, width - card_width // 2 - 20)
    center_y = rng.randint(card_height // 2 + 20, height - card_height // 2 - 20)

    source = np.array(
        [
            [0, 0],
            [card.shape[1], 0],
            [card.shape[1], card.shape[0]],
            [0, card.shape[0]],
        ],
        dtype=np.float32,
    )
    angle = rng.uniform(-18, 18)
    cosine = float(np.cos(np.radians(angle)))
    sine = float(np.sin(np.radians(angle)))
    local = np.array(
        [
            [-card_width / 2, -card_height / 2],
            [card_width / 2, -card_height / 2],
            [card_width / 2, card_height / 2],
            [-card_width / 2, card_height / 2],
        ],
        dtype=np.float32,
    )
    destination = np.zeros_like(local)
    for index, point in enumerate(local):
        destination[index] = [
            center_x + point[0] * cosine - point[1] * sine,
            center_y + point[0] * sine + point[1] * cosine,
        ]

    for index in range(4):
        destination[index] += [
            rng.uniform(-card_width * 0.025, card_width * 0.025),
            rng.uniform(-card_height * 0.025, card_height * 0.025),
        ]

    transform = cv2.getPerspectiveTransform(source, destination)
    warped = cv2.warpPerspective(
        card,
        transform,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )

    mask = np.where(np.any(warped != 0, axis=2), 255, 0).astype(np.uint8)
    foreground = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    foreground_mask = np.where(foreground > 0, 255, 0).astype(np.uint8)
    mask = cv2.bitwise_or(mask, foreground_mask)
    canvas_mask = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR) / 255.0
    result = np.clip(canvas * (1 - canvas_mask) + warped * canvas_mask, 0, 255).astype(np.uint8)
    return result, destination


def add_holder(rng: random.Random, canvas: np.ndarray, quad: np.ndarray) -> np.ndarray:
    height, width = canvas.shape[:2]
    result = canvas.copy()
    if rng.random() > 0.60:
        return result

    bottom_y = int(min(height - 1, quad[:, 1].max() + rng.randint(8, 35)))
    left = int(max(0, quad[:, 0].min() - rng.randint(10, 45)))
    right = int(min(width - 1, quad[:, 0].max() + rng.randint(10, 45)))
    wood = (rng.randint(90, 170), rng.randint(75, 145), rng.randint(55, 120))
    cv2.rectangle(result, (left, bottom_y), (right, min(height - 1, bottom_y + 55)), wood, -1)
    cv2.line(
        result,
        (left + 15, bottom_y + 55),
        (left - 45, height - 1),
        wood,
        max(8, int((right - left) * 0.05)),
    )
    cv2.line(
        result,
        (right - 15, bottom_y + 55),
        (right + 45, height - 1),
        wood,
        max(8, int((right - left) * 0.05)),
    )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate distorted synthetic card images from official card references."
    )
    parser.add_argument(
        "--jsonl",
        type=Path,
        default=PROJECT_ROOT / "examples" / "links.jsonl",
    )
    parser.add_argument("-o", "--output", type=Path, default=PROJECT_ROOT / "out" / "test-images")
    parser.add_argument("--count-per-card", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261216)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.count_per_card < 1:
        print("ERROR: count-per-card must be at least 1", file=sys.stderr)
        return 2

    args.output.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    np.random.seed(args.seed)
    references = read_official_references(args.jsonl)
    if not references:
        print("ERROR: no official references found", file=sys.stderr)
        return 1

    manifest_path = args.output / "ground-truth.jsonl"
    records: list[dict[str, object]] = []
    for reference in references:
        card_path = PROJECT_ROOT / "examples" / str(reference["name"])
        card = cv2.imread(str(card_path), cv2.IMREAD_COLOR)
        if card is None:
            continue
        for index in range(args.count_per_card):
            canvas = random_background(rng, 900, 1200)
            scene, quad = perspective_card(rng, canvas, card)
            scene = add_holder(rng, scene, quad)

            beta = rng.uniform(0.55, 1.45)
            scene = np.clip(scene.astype(np.float32) * beta, 0, 255).astype(np.uint8)
            if rng.random() > 0.45:
                scene = cv2.GaussianBlur(scene, (5, 5), rng.uniform(0.2, 1.2))

            filename = f"{Path(str(reference['name'])).stem}-{index + 1:02d}.jpg"
            target = args.output / filename
            cv2.imwrite(str(target), scene)
            records.append(
                {
                    "source_reference": str(card_path),
                    "output": str(target),
                    "ground_truth_quad": [[float(x), float(y)] for x, y in quad],
                    "ground_truth_ratio": 63.0 / 88.0,
                    "official": True,
                }
            )

    with manifest_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(manifest_path)
    print(len(records))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
