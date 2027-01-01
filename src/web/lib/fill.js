// @ts-check
/* A narrow strip of the card that lies outside the photo, continued from the pixels next to it: the same rule and the same
 * pixels as `extract --fill-missing` (pipeline.fill_missing; tests/fixtures/fill-fixtures.json keeps both in step).
 */
import { cardSize, clampMargin, CORNER_RADIUS_RATIO, outputSize, rectify, roundedCoverage } from './warp.js';

/** Share of the card's width that is made up at most, same as FILL_MOST in pipeline.py: more would be guessing. */
const FILL_MOST = 0.06;
const FAR = 1e9; // no known pixel at all

/** @typedef {{share: number, tooMuch: boolean}} Filled share: made-up pixels of the card, 0..1; tooMuch: a wider strip is missing, nothing was filled */

/**
 * Chessboard distance of every pixel to the nearest known one (0: known itself); two passes are exact for this distance.
 * @param {Uint8Array} known @param {number} w @param {number} h
 */
function distances(known, w, h) {
  const d = new Int32Array(w * h);
  for (let i = 0; i < d.length; i++) d[i] = known[i] ? 0 : FAR;
  for (const s of [1, -1]) { // s: from the top left, then from the bottom right
    for (let n = 0; n < d.length; n++) {
      const i = s > 0 ? n : d.length - 1 - n;
      if (!d[i]) continue;
      const x = i % w, y = (i - x) / w, before = y - s >= 0 && y - s < h; // the row that is done
      if (x - s >= 0 && x - s < w) d[i] = Math.min(d[i], d[i - s] + 1);
      if (before) for (let xx = Math.max(0, x - 1); xx <= Math.min(w - 1, x + 1); xx++) d[i] = Math.min(d[i], d[(y - s) * w + xx] + 1);
    }
  }
  return d;
}

/**
 * Continue the card (in place, RGB only) into the pixels that are not `seen`.
 *
 * Flow: 1. how wide the missing strip is, 2. leave out the last pixels of the photo, 3. fill layer by layer.
 * @param {{data: Uint8ClampedArray, width: number, height: number}} img the card without a margin
 * @param {Uint8Array} seen 1: from the photo @param {number} most widest strip to fill, in px
 * @returns {Uint8Array | null | undefined} the made-up pixels; undefined: nothing is missing; null: too much is
 */
function fillMissing(img, seen, most) {
  const { data, width: w, height: h } = img;

  // 1. The width of the strip: the distance of its outermost pixels to the photo.
  const gaps = distances(seen, w, h);
  let widest = 0;
  for (const d of gaps) widest = Math.max(widest, d);
  if (!widest) return undefined;
  if (widest > most) return null;

  // 2. The photo's last pixels are often mixed with its surroundings, so they are made up, too.
  const known = seen.slice();
  for (let i = 0; i < gaps.length; i++) {
    if (gaps[i] !== 1) continue;
    const x = i % w, y = (i - x) / w;
    for (let yy = Math.max(0, y - 1); yy <= Math.min(h - 1, y + 1); yy++) known.fill(0, yy * w + Math.max(0, x - 1), yy * w + Math.min(w, x + 2));
  }
  const depth = distances(known, w, h);

  // 3. Each pixel is the mean of its neighbours in the layers before (as bleed.peel_fill with radius 1).
  /** @type {number[][]} */ const layers = [];
  for (let i = 0; i < depth.length; i++) if (depth[i] && depth[i] < FAR) (layers[depth[i]] ||= []).push(i);
  for (const layer of layers) {
    for (const i of layer || []) { // there is no layer 0
      const x = i % w, y = (i - x) / w, sum = [0, 0, 0];
      let n = 0;
      for (let yy = Math.max(0, y - 1); yy <= Math.min(h - 1, y + 1); yy++) {
        for (let xx = Math.max(0, x - 1); xx <= Math.min(w - 1, x + 1); xx++) {
          const j = yy * w + xx;
          if (depth[j] >= depth[i]) continue;
          n++;
          for (let c = 0; c < 3; c++) sum[c] += data[4 * j + c];
        }
      }
      for (let c = 0; c < 3; c++) data[4 * i + c] = Math.floor(sum[c] / n + 0.5);
    }
  }
  return known.map((k) => (k ? 0 : 1));
}

/**
 * `rectify`, with what is missing of the card filled. The margin stays as it is: only the card is continued.
 * @param {import('./warp.js').Pixels} src @param {import('./warp.js').Point[]} quad @param {NonNullable<Parameters<typeof rectify>[2]>} opts
 * @returns {{image: ImageData | null} & Filled}
 */
function rectifyFilled(src, quad, opts) {
  const { w, h } = cardSize(opts.width || 750), m = clampMargin(opts.margin || 0, w, h), out = outputSize(w, m);
  const inside = new Uint8Array(out.width * out.height);
  const image = rectify(src, quad, { ...opts, inside });
  if (!image) return { image, share: 0, tooMuch: false };

  // the card alone, without the margin; a negative margin has cut off a part of the strip
  const at = Math.max(0, m), cw = Math.min(w, out.width), ch = Math.min(h, out.height);
  const card = { data: new Uint8ClampedArray(4 * cw * ch), width: cw, height: ch }, seen = new Uint8Array(cw * ch);
  for (let y = 0; y < ch; y++) {
    const from = (y + at) * out.width + at;
    card.data.set(image.data.subarray(4 * from, 4 * (from + cw)), 4 * y * cw);
    seen.set(inside.subarray(from, from + cw), y * cw);
  }
  const made = fillMissing(card, seen, FILL_MOST * w - Math.max(0, -m));
  if (!made) return { image, share: 0, tooMuch: made === null };

  const r = (opts.radiusRatio ?? CORNER_RADIUS_RATIO) * w;
  let n = 0;
  for (let i = 0; i < made.length; i++) {
    if (!made[i]) continue;
    n++;
    const x = i % cw + at, y = Math.floor(i / cw) + at, k = 4 * (y * out.width + x);
    image.data.set(card.data.subarray(4 * i, 4 * i + 3), k);
    image.data[k + 3] = opts.transparent ? 255 * roundedCoverage(x, y, m, w, h, r) : 255;
  }
  return { image, share: n / (cw * ch), tooMuch: false };
}

export { FILL_MOST, fillMissing, rectifyFilled };
