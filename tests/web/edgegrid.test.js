// The Edges tab's geometry (src/web/picker/edgegrid.js): tile windows as edge_grid.jpg places them,
// the readout's wording and signs, grid steps, and the tile pixels against the output.
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  cardMapper, cardOutline, gridSteps, roundEven, sideTiles, signed, spot, tilePixels, tileReadout, tileWindow,
} from '../../src/web/picker/edgegrid.js';
import { cardSize, rectify, samplePixel } from '../../src/web/lib/warp.js';

/** @type {[number, number]} */
const SIZE = [750, 1048];

test('roundEven rounds halves to even, as Python', () => {
  assert.deepEqual([187.5, 562.5, 2.5, 3.5, 3, 4.2].map(roundEven), [188, 562, 2, 4, 3, 4]);
});

test('tile windows match edge_grid_image (half 40, corners 20 px further in)', () => {
  const tl = tileWindow(spot('top', 'TL', SIZE));
  assert.deepEqual([tl.ax0, tl.ax1, tl.ay0, tl.ay1, tl.x0, tl.y0, tl.n], [-40, 60, -40, 60, -40, -40, 100]);
  const br = tileWindow(spot('right', 'BR', SIZE));
  assert.deepEqual([br.ax0, br.ax1, br.ay0, br.ay1, br.x0, br.y0, br.n], [-60, 40, -60, 40, 690, 988, 100]);
  const top75 = tileWindow(spot('top', 0.75, SIZE));
  assert.equal(top75.name, 'top 75% from left');
  assert.deepEqual([top75.ax0, top75.ax1, top75.ay0, top75.ay1, top75.x0, top75.y0, top75.n], [-40, 40, -40, 40, 522, -40, 80]);
  const left25 = tileWindow(spot('left', 0.25, SIZE));
  assert.equal(left25.name, 'left 25% from top');
  assert.deepEqual([left25.sx, left25.sy, left25.x0, left25.y0], [-1, 0, -40, 222]);
});

test('each side has its two corners around its quarter points, in reading order', () => {
  const names = (s) => sideTiles(s, SIZE).map((t) => t.name);
  assert.deepEqual(names('top'), ['TL', 'top 25% from left', 'top 50% from left', 'top 75% from left', 'TR']);
  assert.deepEqual(names('right'), ['TR', 'right 25% from top', 'right 50% from top', 'right 75% from top', 'BR']);
  assert.deepEqual(names('bottom'), ['BL', 'bottom 25% from left', 'bottom 50% from left', 'bottom 75% from left', 'BR']);
  assert.deepEqual(names('left'), ['TL', 'left 25% from top', 'left 50% from top', 'left 75% from top', 'BL']);
  assert.equal(sideTiles('top', SIZE, 20)[1].n, 40);
  assert.equal(sideTiles('top', SIZE, 80)[0].n, 200);
});

test('readout: distance from the outline (+ = outward) and position along the side', () => {
  const top25 = tileWindow(spot('top', 0.25, SIZE));
  // pixel 6 px below the top outline (inside the card), 20 px right of the tile's centre
  assert.equal(tileReadout(top25, 60, 46), 'top 25% from left: -6 at +20');
  const left25 = tileWindow(spot('left', 0.25, SIZE));
  assert.equal(tileReadout(left25, 34, 60), 'left 25% from top: +6 at +20');
  const right = tileWindow(spot('right', 0.5, SIZE));
  assert.equal(tileReadout(right, 52, 40), 'right 50% from top: +12 at 0');
  const br = tileWindow(spot('bottom', 'BR', SIZE));
  assert.equal(tileReadout(br, 58, 48), 'BR: bottom -12, right -2');
  const tl = tileWindow(spot('top', 'TL', SIZE));
  assert.equal(tileReadout(tl, 0, 0), 'TL: top +40, left +40');
  assert.equal(signed(0), '0');
});

test('grid steps keep lines and labels apart at the tile size', () => {
  assert.deepEqual(gridSteps(80, 150), { grid: 5, label: 20 });
  assert.deepEqual(gridSteps(40, 150), { grid: 5, label: 10 });
  assert.deepEqual(gridSteps(160, 150), { grid: 10, label: 50 });
  assert.deepEqual(gridSteps(80, 400), { grid: 1, label: 10 });
});

test('the outline has rounded corners of the given radius', () => {
  const pts = cardOutline(SIZE, 35);
  assert.equal(pts.length, 64);
  assert.ok(Math.abs(pts[0].x) < 1e-9 && Math.abs(pts[0].y - 35) < 1e-9, 'TL arc starts on the left side');
  assert.ok(Math.abs(pts[15].x - 35) < 1e-9 && Math.abs(pts[15].y) < 1e-9, 'and ends on the top side');
});

/** A white photo with a dark card whose top edge is `inset` px inside the quad's top side. */
function photo(width, height, quad, inset) {
  const data = new Uint8ClampedArray(width * height * 4).fill(255);
  for (let y = Math.ceil(quad[0].y + inset); y <= quad[2].y; y++) {
    for (let x = Math.ceil(quad[0].x); x <= quad[1].x; x++) {
      const k = (y * width + x) * 4;
      data[k] = data[k + 1] = data[k + 2] = 30;
    }
  }
  return { data, width, height };
}

test('a card edge 6 px inside the outline reads -6, and the tiles show the output\'s pixels', () => {
  const { w, h } = cardSize(300);
  /** @type {[number, number]} */
  const size = [w, h];
  const quad = [{ x: 50, y: 40 }, { x: 50 + w, y: 40 }, { x: 50 + w, y: 40 + h }, { x: 50, y: 40 + h }];
  const src = photo(420, 520, quad, 6);
  const map = cardMapper(quad, size, null);
  const t = sideTiles('top', size)[2];
  const px = tilePixels(src, map, t);
  const i = 40; // the tile's centre column
  let j = 0;
  while (j < t.n && px.data[(j * t.n + i) * 4] > 128) j++;
  assert.equal(tileReadout(t, i, j), 'top 50% from left: -6 at 0');
  globalThis.ImageData ??= class { constructor(w, h) { this.width = w; this.height = h; this.data = new Uint8ClampedArray(w * h * 4); } };
  const out = rectify(src, quad, { width: 300 });
  for (const [ti, tj] of [[40, 40], [10, 70], [79, 50]]) {
    const k = (tj * t.n + ti) * 4, o = ((t.y0 + tj) * out.width + (t.x0 + ti)) * 4;
    assert.deepEqual([...px.data.slice(k, k + 4)], [...out.data.slice(o, o + 4)], `pixel ${ti},${tj}`);
  }
});

test('samplePixel leaves points off the photo alone', () => {
  const src = { data: new Uint8ClampedArray(4 * 4).fill(200), width: 2, height: 2 };
  const out = new Uint8ClampedArray(4);
  assert.equal(samplePixel(src.data, 2, 2, -0.6, 0, out, 0), false);
  assert.deepEqual([...out], [0, 0, 0, 0]);
  assert.equal(samplePixel(src.data, 2, 2, 1.5, 1.5, out, 0), true);
  assert.deepEqual([...out], [200, 200, 200, 200]);
});
