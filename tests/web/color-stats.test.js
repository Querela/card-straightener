// Tests for src/web/lib/color-stats.js: node --test tests/web/ (or npm test)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  alike, closest, closestMain, countColors, difference, fringeLimits, hexOf, histograms, hslOf, lab, mainColors, nameOf, pixelsOf, rgbOf, sample, shareOf, similar, withoutFringes,
} from '../../src/web/lib/color-stats.js';

const FIXTURE = JSON.parse(readFileSync(new URL('../fixtures/colors.json', import.meta.url), 'utf8'));
const RED = [200, 30, 30], BLUE = [30, 60, 200], WHITE = [255, 255, 255], BLACK = [0, 0, 0];

/** A picture of one colour, and rectangles on it. */
function picture(width, height, color, ...shapes) {
  const data = new Uint8ClampedArray(4 * width * height);
  const fill = ([x0, y0, x1, y1], [r, g, b, a = 255]) => { for (let j = y0; j < y1; j++) for (let i = x0; i < x1; i++) data.set([r, g, b, a], 4 * (j * width + i)); };
  fill([0, 0, width, height], color);
  for (const [box, c] of shapes) fill(box, c);
  return { data, width, height };
}
const near = (a, b, by = 0.01) => assert.ok(Math.abs(a - b) <= by, `${a} is not ${b} ± ${by}`);

test('colours: Lab, differences and names are those of the Python side', () => {
  for (const { a, b, lab: want, difference: d, name } of FIXTURE.pairs) {
    [a, b].forEach((hex, k) => lab(...rgbOf(hex)).forEach((v, i) => near(v, want[k][i], 0.35))); // OpenCV rounds in a table
    near(difference(want[0], want[1]), d, 0.002);
    assert.equal(nameOf(rgbOf(a)), name, a);
  }
});

test('colours: hex, HSL and match', () => {
  assert.equal(hexOf([1, 171, 255]), '#01abff');
  assert.deepEqual(rgbOf('#01abff'), [1, 171, 255]);
  assert.deepEqual([hslOf([255, 0, 0]), hslOf([0, 128, 128]), hslOf([255, 0, 1]), hslOf([128, 128, 128])], [[0, 100, 50], [180, 100, 25], [0, 100, 50], [0, 0, 50]]);
  assert.deepEqual([alike(0), alike(9), alike(30)], [100, 55, 0]);
  const list = [{ code: 'A', hex: 'ff0000' }, { code: 'B', hex: 'c81e1e' }, { code: 'C', hex: '0000ff' }];
  assert.deepEqual(closest(list, RED, 2).map((p) => p.code), ['B', 'A']);
});

test('sample: one pixel, the edge of the picture, clear pixels', () => {
  const px = picture(20, 20, RED, [[0, 0, 5, 5], BLUE]);
  assert.deepEqual(sample(px, 4.9, 4.9, 1), { rgb: BLUE, parts: null });
  assert.deepEqual(sample(px, 5, 5, 1)?.rgb, RED);
  assert.deepEqual(sample(px, 0, 0, 7)?.rgb, BLUE);
  assert.deepEqual(sample(px, 20, 20, 7)?.rgb, RED); // the very corner
  const clear = picture(20, 20, [0, 0, 0, 0], [[10, 0, 20, 20], RED]);
  assert.equal(sample(clear, 3, 10, 5), null);
  assert.deepEqual(sample(clear, 10, 10, 9), { rgb: RED, parts: null }); // clear ones do not darken it
});

test('sample: mixed as light, and two colours are told', () => {
  const dots = picture(40, 40, WHITE);
  for (let i = 0; i < 1600; i++) if ((i + Math.floor(i / 40)) % 2) dots.data.set([0, 0, 0, 255], 4 * i);
  const s = sample(dots, 20, 20, 21);
  s?.rgb.forEach((v) => near(v, 188, 2)); // half the light, not 128
  assert.deepEqual(s?.parts?.map((p) => p.rgb), [WHITE, BLACK].sort((a, b) => (s.parts?.[0].rgb[0] === b[0] ? 1 : -1)));
  s?.parts?.forEach((p) => near(p.share, 0.5, 0.02));
  assert.equal(sample(picture(40, 40, [200, 30, 30], [[0, 0, 20, 40], [190, 40, 35]]), 20, 20, 21)?.parts, null); // two shades of one colour
});

test('statistics: shares, thirds, hues and transparency', () => {
  const px = picture(100, 100, WHITE, [[0, 0, 50, 100], BLACK], [[50, 0, 100, 20], RED], [[90, 90, 100, 100], [0, 0, 0, 0]], [[80, 90, 90, 100], [255, 255, 255, 128]]);
  const colors = countColors(px), h = histograms(colors), sum = (/** @type {number[]} */ l) => l.reduce((a, b) => a + b, 0);
  near(colors.total, 9900 - 100 * (127 / 255), 0.5);
  assert.deepEqual(colors.transparency, { clear: 0.01, partly: 0.01 });
  near(sum(h.lightness), 1, 1e-9);
  h.channels.forEach((c) => near(sum(c), 1, 1e-9));
  near(sum(h.hues) + h.grey, 1, 1e-9);
  near(h.dark, 5000 / colors.total);
  near(h.middle, 1000 / colors.total);
  near(h.hues[0], 1000 / colors.total); // red
  assert.equal(h.lightness.length, 50);
  const part = countColors(px, [0, 0, 0.5, 1]);
  assert.deepEqual([part.total, part.keys.length, part.transparency.clear], [5000, 1, 0]);
});

test('main colours: shares add up, every pixel has one, and look-alikes are one', () => {
  const px = picture(100, 100, WHITE, [[0, 0, 100, 30], RED], [[0, 30, 100, 32], [203, 31, 29]], [[40, 60, 60, 70], BLUE]);
  const colors = countColors(px), main = mainColors(colors);
  assert.deepEqual(main.list.map((m) => Math.round(m.share * 100)), [66, 32, 2]);
  assert.deepEqual(main.list.map((m) => nameOf(m.rgb)), ['white', 'red', 'violet blue']);
  assert.deepEqual([main.list[0].rgb, main.list[2].rgb], [WHITE, BLUE]); // a flat colour keeps its exact value
  // the share in the list and the pixels on the card are the same count
  main.list.forEach((m, k) => near(shareOf(px, colors, pixelsOf(px, colors, Uint8Array.from(main.of, (o) => Number(o === k)))), m.share, 1e-9));
  assert.equal(closestMain(main, [190, 20, 40])?.index, 1);
  assert.deepEqual(mainColors(countColors(picture(10, 10, [0, 0, 0, 0]))).list, []);
  assert.equal(closestMain(mainColors(countColors(picture(10, 10, [0, 0, 0, 0]))), RED), null);
});

test('same colour: the tolerance widens it, clear pixels never belong to it', () => {
  const px = picture(100, 10, RED, [[50, 0, 80, 10], [215, 60, 50]], [[80, 0, 90, 10], BLUE], [[90, 0, 100, 10], [...RED, 0]]);
  const colors = countColors(px), pick = similar(colors, RED);
  const share = (/** @type {number} */ t) => shareOf(px, colors, pixelsOf(px, colors, pick(t)));
  near(share(2), 50 / 90, 1e-9);
  near(share(12), 80 / 90, 1e-9);
});

test('fringes: the limits mean the same on small and large scans', () => {
  assert.deepEqual(fringeLimits(245, 342), { thick: 2, least: 12 });
  for (const [w, h] of [[245, 342], [734, 1025], [1500, 2094]]) {
    const { thick, least } = fringeLimits(w, h);
    near(least / (w * h), 0.00014, 0.00001);
    assert.ok(thick >= 2 && thick < 2 * w / 245 + 1);
  }
  assert.deepEqual(fringeLimits(20, 20), { thick: 2, least: 1 });
});

for (const k of [1, 3]) {
  test(`fringes: a shape stays, its fringe, a line and a speck go (${245 * k} px wide)`, () => {
    const w = 245 * k, h = 342 * k, px = picture(w, h, WHITE, [[40 * k, 40 * k, 100 * k, 100 * k], RED], [[100 * k, 60 * k, 180 * k, 60 * k + 1], RED], [[20 * k, 200 * k, 200 * k, 200 * k + 1], RED], [[150 * k, 250 * k, 153 * k, 253 * k], RED]);
    const colors = countColors(px), mask = pixelsOf(px, colors, similar(colors, RED)(5));
    const clean = withoutFringes(mask, w, h, fringeLimits(w, h));
    assert.equal(clean.reduce((a, b) => a + b, 0) - (60 * k) ** 2, fringeLimits(w, h).thick - 1); // all of the shape with its corners, and the first px of the line on it
    assert.equal(clean[(60 * k) * w + 140 * k], 0);
    const all = withoutFringes(mask, w, h, { thick: 1, least: 1 });
    assert.deepEqual(all, mask); // no limits: nothing changes
  });
}

test('fringes: the quick way does the same as the plain one, also at the edges', () => {
  /** Squares that fit, grown back by thick - 1, then the pieces. */
  const plain = (mask, w, h, { thick, least }) => {
    const at = (m, x, y) => (x >= 0 && y >= 0 && x < w && y < h ? m[y * w + x] : 0), core = new Uint8Array(w * h), out = new Uint8Array(w * h);
    const square = (x, y, a, b) => { const list = []; for (let j = y + a; j < y + b; j++) for (let i = x + a; i < x + b; i++) list.push([i, j]); return list; };
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (square(x, y, 0, thick).every(([i, j]) => at(mask, i, j))) for (const [i, j] of square(x, y, 0, thick)) core[j * w + i] = 1;
    const grown = Uint8Array.from(mask, (v, e) => Number(v && square(e % w, Math.floor(e / w), 1 - thick, thick).some(([i, j]) => at(core, i, j)))), seen = new Set();
    grown.forEach((v, s) => {
      if (!v || seen.has(s)) return;
      const piece = [s];
      seen.add(s);
      for (const e of piece) for (const [i, j] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) { const x = e % w + i, y = Math.floor(e / w) + j; if (at(grown, x, y) && !seen.has(y * w + x)) { seen.add(y * w + x); piece.push(y * w + x); } }
      if (piece.length >= least) for (const e of piece) out[e] = 1;
    });
    return out;
  };
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (const thick of [1, 2, 3, 5]) for (const share of [0.7, 0.9, 1]) {
    const w = 31, h = 23, mask = Uint8Array.from({ length: w * h }, () => Number(random() < share)), limits = { thick, least: 9 };
    assert.deepEqual(withoutFringes(mask, w, h, limits), plain(mask, w, h, limits), `${thick} px, ${share}`);
  }
});
