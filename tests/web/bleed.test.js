// Tests for src/web/lib/bleed.js: node --test tests/web/ (or npm test)
// Parity with the Python implementation via tests/fixtures/bleed-fixtures.json (written by tests/python/test_bleed.py).
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  addBleed, cardDpi, formatPad, knownMask, parseLengths, reflectIndex, roundedKnown,
} from '../../src/web/lib/bleed.js';
import fx from '../fixtures/bleed-fixtures.json' with { type: 'json' };

const bytes = (b64) => new Uint8Array(Buffer.from(b64, 'base64'));
const input = { data: bytes(fx.input.rgba), width: fx.input.width, height: fx.input.height };
const EXACT = new Set(['replicate', 'mirror', 'color', 'smear']);

/** Fixture options with JS names (identical) and the "opaque input" cases without alpha. */
function caseInput(c) {
  if (c.alpha) return input;
  const data = input.data.slice();
  for (let i = 3; i < data.length; i += 4) data[i] = 255;
  return { ...input, data };
}

test('parseLengths: units, fractions, presets, 1-4 values (same as Python)', () => {
  for (const c of fx.lengths) assert.deepEqual(parseLengths(c.spec, c.dpi, c.width), c.px, c.spec);
  for (const s of fx.bad_lengths) assert.throws(() => parseLengths(s, 300, 744), undefined, s);
});

test('cardDpi: 63 mm card width', () => {
  assert.ok(Math.abs(cardDpi(744) - 299.96) < 0.01);
});

test('formatPad', () => {
  assert.equal(formatPad([3, 3, 3, 3]), '3 px');
  assert.equal(formatPad([3, 2, 3, 2]), '3 / 2 px');
  assert.equal(formatPad([1, 2, 3, 4]), '1 / 2 / 3 / 4 px');
});

test('roundedKnown: corners out, symmetric', () => {
  const w = 100, h = 140, m = roundedKnown(w, h, 0.1);
  assert.equal(m[0], 0); assert.equal(m[w - 1], 0); assert.equal(m[w * h - 1], 0);
  assert.equal(m[50], 1); assert.equal(m[70 * w], 1);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) assert.equal(m[y * w + x], m[(h - 1 - y) * w + (w - 1 - x)]);
});

test('reflectIndex matches OpenCV BORDER_REFLECT', () => {
  const got = [];
  for (let i = -4; i < 8; i++) got.push(reflectIndex(i, 4));
  assert.deepEqual(got, [3, 2, 1, 0, 0, 1, 2, 3, 3, 2, 1, 0]);
});

test('knownMask: inset erodes from every side', () => {
  const opaque = { width: 10, height: 12, data: new Uint8Array(4 * 120).fill(255) };
  const m = knownMask(opaque, 'none', 3);
  assert.equal(m.reduce((a, b) => a + b, 0), 4 * 6);
  assert.throws(() => knownMask(opaque, 'square'));
});

for (const c of fx.cases) {
  test(`addBleed parity with Python: ${c.name}`, () => {
    const r = addBleed(caseInput(c), c.options);
    assert.deepEqual(r.pad, c.pad);
    assert.equal(r.method, c.method);
    assert.equal(r.image.width, c.width);
    assert.equal(r.image.height, c.height);
    const want = bytes(c.rgb);
    let maxDiff = 0, sumDiff = 0, n = 0;
    for (let i = 0, j = 0; i < r.image.data.length; i += 4, j += 3) {
      assert.equal(r.image.data[i + 3], 255);
      for (let k = 0; k < 3; k++) {
        const d = Math.abs(r.image.data[i + k] - want[j + k]);
        maxDiff = Math.max(maxDiff, d); sumDiff += d; n++;
      }
    }
    if (EXACT.has(c.method)) assert.equal(maxDiff, 0, `max difference ${maxDiff}`);
    else assert.ok(sumDiff / n < 4, `mean difference ${(sumDiff / n).toFixed(2)} (max ${maxDiff})`);
  });
}

test('addBleed: rejects bad options', () => {
  assert.throws(() => addBleed(input, { method: 'stretch' }));
  assert.throws(() => addBleed(input, { bleed: '100px' }));
  assert.throws(() => addBleed(input, { inset: 40 }));
});

test('auto finds a border narrower than the default band (same card as in test_bleed.py)', () => {
  const w = 200, h = 280, data = new Uint8Array(4 * w * h).fill(255);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const inner = x >= 3 && x < 197 && y >= 3 && y < 277, v = (x * 37 + y * 11) % 256;
      data.set(inner ? [v, v, v] : [250, 210, 40], 4 * (y * w + x));
    }
  }
  const auto = addBleed({ width: w, height: h, data }, { bleed: '8px', corners: 'none' });
  assert.equal(auto.method, 'color');
  assert.deepEqual([...auto.image.data.slice(0, 4)], [250, 210, 40, 255]);
  assert.equal(addBleed({ width: w, height: h, data }, { bleed: '8px', corners: 'none', band: 4 }).method, 'mirror');
});
