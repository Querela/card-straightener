"""Flat colours: the picture reduced to a few colours in connected areas without specks."""

from __future__ import annotations

import cv2
import numpy as np


def smooth(img: np.ndarray, rounds: int) -> np.ndarray:
    """Repeated bilateral filter: shading and texture go, edges stay."""
    for _ in range(rounds):
        img = cv2.bilateralFilter(img, 9, 35, 7)
    return img


def flatten(img: np.ndarray, colors: int, rounds: int, min_area: float, details: float) -> tuple[np.ndarray, np.ndarray]:
    """(area number per pixel, picture with one colour per area).

    Flow:
      1. Smooth, convert to Lab, find the main colours with k-means on every 4th pixel.
      2. Give each pixel its nearest main colour through a 32x32x32 table (about 20 times faster
         than distances per pixel).
      3. Smooth the borders, merge the small areas except those that stand out (`details`, 0..100).
      4. Colour each area with the mean of the original picture.
    """
    # 1. The main colours; the fixed seed makes the result repeatable.
    lab = cv2.cvtColor(smooth(img, rounds), cv2.COLOR_BGR2LAB)
    sample = lab[::4, ::4].reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(1)
    count = min(colors, len(np.unique(sample, axis=0)))
    _, _, centers = cv2.kmeans(sample, count, None, (3, 30, 0.5), 2, cv2.KMEANS_PP_CENTERS)  # type: ignore[call-overload]

    # 2. The nearest colour of each pixel.
    axis = np.arange(32) * 8 + 4
    cells = np.stack(np.meshgrid(axis, axis, axis, indexing="ij"), -1).reshape(-1, 3).astype(np.float32)
    table = ((cells[:, None] - centers[None]) ** 2).sum(-1).argmin(1).astype(np.uint8)
    q = (lab >> 3).astype(np.int32)
    label = table[(q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]]

    # 3. Clean areas. The filter removes strokes thinner than half its size, so with details it is small.
    areas = merge_small(cv2.medianBlur(label, 9 if details < 25 else 5), min_area, centers, details / 50)

    # 4. Their colours.
    size = np.bincount(areas.ravel())
    mean = np.stack([np.bincount(areas.ravel(), img[..., c].ravel()) for c in range(3)], 1) / size[:, None]
    return areas, np.rint(mean).astype(np.uint8)[areas]


def shared_borders(ids: np.ndarray, n: int) -> list[dict[int, int]]:
    """Per area 0..n-1 its neighbours with the length of the shared border in px."""
    across = np.stack([ids[:, 1:].ravel(), ids[:, :-1].ravel()])
    down = np.stack([ids[1:].ravel(), ids[:-1].ravel()])
    pairs = np.concatenate([across, down], 1)
    pairs = np.sort(pairs[:, pairs[0] != pairs[1]], axis=0)
    codes, counts = np.unique(pairs[0].astype(np.int64) * n + pairs[1], return_counts=True)
    border: list[dict[int, int]] = [{} for _ in range(n)]
    for code, c in zip(codes.tolist(), counts.tolist()):
        a, b = divmod(code, n)
        border[a][b] = border[b][a] = c
    return border


def merge_small(label: np.ndarray, min_area: float, centers: np.ndarray, details: float = 0) -> np.ndarray:
    """Number the connected areas of `label` 0..n-1; an area below `min_area` px joins the neighbour
    with the longest shared border.

    With `details` a small area counts as larger than it is, the more its colour (`centers`, Lab)
    differs from every neighbour: the pupil of an eye stays, a step in a shadow goes. The blurred
    seam between two colours lies between them, so its difference to the nearer one is small.

    Flow:
      1. Number the connected areas.
      2. Measure the shared border of every pair of neighbours.
      3. Merge, smallest first; an area that grew past the limit by merging stays.
      4. Follow the merges to the final area and number those without gaps.
    """
    # 1. Connected areas.
    ids, n = np.zeros(label.shape, np.int32), 0
    color: list[int] = []
    for k in np.unique(label):
        c, cc = cv2.connectedComponents((label == k).astype(np.uint8), connectivity=4)
        ids[cc > 0] = cc[cc > 0] + n - 1
        n += c - 1
        color += [int(k)] * (c - 1)
    size = np.bincount(ids.ravel(), minlength=n).tolist()

    # 2. Shared borders.
    border = shared_borders(ids, n)

    # 3. Merge. The factor is 1 for a difference of 25 in Lab, at most 8.
    apart = np.linalg.norm(centers[:, None] - centers[None], axis=2)
    boost = np.clip((apart / 25) ** 2 * details, 1, 8).tolist()
    target = np.arange(n)
    for a in np.argsort(size, kind="stable").tolist():
        if size[a] >= min_area or not border[a]:
            continue
        if size[a] * min(boost[color[a]][color[x]] for x in border[a]) >= min_area:
            continue
        b = max(border[a], key=lambda x: border[a][x])
        target[a] = b
        size[b] += size[a]
        for x, c in border[a].items():
            del border[x][a]
            if x != b:
                border[b][x] = border[x][b] = border[b].get(x, 0) + c
        border[a] = {}

    # 4. The final areas.
    while not np.array_equal(target[target], target):
        target = target[target]
    return np.unique(target[ids], return_inverse=True)[1].reshape(ids.shape).astype(np.int32)
