// @ts-nocheck
// Tests for src/web/lib/fill.js: the missing strip of a card.
// Parity with the Python implementation via tests/fixtures/fill-fixtures.json (written by tests/python/test_fill.py).
import test from 'node:test';
import assert from 'node:assert/strict';

import { FILL_MOST, fillMissing, rectifyFilled } from '../../src/web/lib/fill.js';
import { rectify } from '../../src/web/lib/warp.js';
import fx from '../fixtures/fill-fixtures.json' with { type: 'json' };

globalThis.ImageData ??= class {
  constructor(w, h) { Object.assign(this, { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) }); }
};
const [W, H] = fx.size;

/** The same card as `drawn` in test_fill.py. */
function drawn([first, last, bottom]) {
  const data = new Uint8ClampedArray(4 * W * H), seen = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    if (x >= W - (first + Math.floor((last - first) * y / (H - 1))) || y >= H - bottom) continue;
    seen[y * W + x] = 1;
    data.set([(x * 9) % 256, (y * 7) % 256, (x * y) % 256, 255], 4 * (y * W + x));
  }
  return { card: { data, width: W, height: H }, seen };
}

test('fillMissing: the same pixels as on the command line', () => {
  assert.equal(FILL_MOST, fx.most);
  for (const c of fx.cases) {
    const { card, seen } = drawn(c.gap), before = card.data.slice();
    const made = fillMissing(card, seen, FILL_MOST * W);
    assert.deepEqual([...made.keys()].filter((i) => made[i]), c.made, c.name);
    assert.deepEqual(c.made.flatMap((i) => [...card.data.subarray(4 * i, 4 * i + 3)]), c.colors, c.name);
    for (let i = 0; i < made.length; i++) if (!made[i]) assert.equal(card.data[4 * i], before[4 * i]);
  }
});

test('fillMissing: nothing missing, too much missing, nothing known', () => {
  const whole = drawn([0, 0, 0]), much = drawn([4, 4, 0]);
  assert.equal(fillMissing(whole.card, whole.seen, FILL_MOST * W), undefined);
  assert.equal(fillMissing(much.card, much.seen, FILL_MOST * W), null);
  assert.equal(fillMissing(much.card, new Uint8Array(W * H), FILL_MOST * W), null);
});

// a photo in one colour; the card's right side lies `out` px beyond it
const photo = { width: 200, height: 200, data: new Uint8ClampedArray(160000).map((_, i) => [10, 120, 230, 255][i % 4]) };
const quad = (out) => [[100 + out, 20], [199.5 + out, 20], [199.5 + out, 159], [100 + out, 159]].map(([x, y]) => ({ x, y }));
const pixel = (img, x, y) => [...img.data.subarray(4 * (y * img.width + x), 4 * (y * img.width + x) + 4)];

test('rectifyFilled: the card is filled, the margin is not, and the corners stay round', () => {
  const o = { width: 100, margin: 4 }, { image, share, tooMuch } = rectifyFilled(photo, quad(4), o);
  assert.ok(!tooMuch && share > 0.03 && share < 0.07, String(share));
  assert.deepEqual(pixel(rectify(photo, quad(4), o), 102, 70), [0, 0, 0, 0]);
  assert.deepEqual(pixel(image, 102, 70), [10, 120, 230, 255]);
  assert.deepEqual(pixel(image, 106, 70), [0, 0, 0, 0]); // margin
  const round = rectifyFilled(photo, quad(4), { width: 100, transparent: true }).image;
  assert.equal(pixel(round, 99, 0)[3], 0);
  assert.equal(pixel(round, 99, 70)[3], 255);
});

test('rectifyFilled: without a gap, or with a wide one, as rectify', () => {
  for (const [out, much] of [[0, false], [9, true]]) {
    const o = { width: 100, margin: 3 }, filled = rectifyFilled(photo, quad(out), o);
    assert.deepEqual([filled.share, filled.tooMuch], [0, much]);
    assert.deepEqual(filled.image.data, rectify(photo, quad(out), o).data);
  }
  // what a negative margin cuts off counts as missing, too
  assert.equal(rectifyFilled(photo, quad(9), { width: 100, margin: -5 }).tooMuch, true);
  assert.ok(rectifyFilled(photo, quad(5), { width: 100, margin: -2 }).share > 0);
});
