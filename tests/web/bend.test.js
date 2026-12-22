// Parity of src/web/lib/bend.js with the Python outline fit and output warp, via tests/fixtures/bend-fixtures.json
// (written by tests/python/test_outline.py; UPDATE_BEND_FIXTURES=1 rewrites it).
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  arcRadius, fitBend, fitProfile, flat, isActive, outline, polyval, scaleBend, sourceMapper,
} from '../../src/web/lib/bend.js';
import { bendRecord, createStore } from '../../src/web/picker/picker.js';
import { rectify } from '../../src/web/lib/warp.js';
import fx from '../fixtures/bend-fixtures.json' with { type: 'json' };

const close = (a, b, tol, msg = '') => assert.ok(Math.abs(a - b) <= tol, `${msg} ${a} vs ${b} (tol ${tol})`);
const pts = (list) => list.map(([x, y]) => ({ x, y }));
const quad = pts(fx.quad);
const size = fx.size;

for (const c of fx.cases) {
  test(`bend fixture "${c.name}": profiles, radius and output map match Python`, () => {
    const guides = Object.fromEntries(Object.entries(c.bend_points).map(([s, l]) => [s, pts(l)]));
    const bend = fitBend(quad, size, guides);
    bend.profiles.forEach((p, i) => {
      assert.equal(p.length, c.profiles[i].length, `side ${i} degree`);
      p.forEach((v, j) => close(v, c.profiles[i][j], 1e-6, `side ${i} coefficient ${j}`));
    });
    const arcs = Object.fromEntries(Object.entries(c.arcs).map(([k, [x, y]]) => [k, { x, y }]));
    close(arcRadius(quad, size, bend, arcs), c.radius, 1e-6, 'radius');
    for (const [key, b] of [['bent', bend], ['flat', null]]) {
      const map = sourceMapper(quad, size, fx.margin, b);
      fx.pixels.forEach(([x, y], k) => {
        const p = map(x, y);
        close(p.x, c.maps[key][k][0], 1e-3, `${key} x at ${x},${y}`);
        close(p.y, c.maps[key][k][1], 1e-3, `${key} y at ${x},${y}`);
      });
    }
  });
}

test('fitProfile: shape families by point count', () => {
  // 1 point: symmetric bulge through it, zero at the corners
  const one = fitProfile([0.5], [4]);
  close(polyval(one, 0.5), 4, 1e-12); close(polyval(one, 0), 0, 1e-12); close(polyval(one, 1), 0, 1e-12);
  // 2 points at the same t: falls back to a bulge instead of failing
  assert.equal(fitProfile([0.4, 0.4], [2, 2]).length, 3);
  // 6 points on a cubic: a least-squares cubic reproduces it
  const cubic = [1, -2, 0.5, 3];
  const t = [0, 0.2, 0.4, 0.6, 0.8, 1];
  const fit = fitProfile(t, t.map((v) => polyval(cubic, v)));
  assert.equal(fit.length, 4);
  fit.forEach((v, i) => close(v, cubic[i], 1e-9));
});

test('scaleBend and the outline: a rescaled bend maps the same card points; the outline closes', () => {
  const c = fx.cases.find((k) => k.name === 'all');
  const bend = { size, profiles: c.profiles };
  const big = scaleBend(bend, [2 * size[0], 2 * size[1]]);
  const a = sourceMapper(quad, size, 0, bend), b = sourceMapper(quad, big.size, 0, big);
  for (const [x, y] of [[10, 20], [300, 440], [620, 870]]) {
    const p = a(x, y), q = b(2 * x, 2 * y);
    close(p.x, q.x, 1e-9); close(p.y, q.y, 1e-9);
  }
  assert.equal(isActive(bend), true);
  assert.equal(isActive(flat(size)), false);
  const o = outline(quad, size, bend, c.radius);
  assert.equal(o.sides.length, 4); assert.equal(o.arcs.length, 4);
  for (let k = 0; k < 4; k++) { // each arc ends where its side starts, each side ends where the next arc starts
    close(o.arcs[k].at(-1).x, o.sides[k][0].x, 1e-9); close(o.sides[k].at(-1).y, o.arcs[(k + 1) % 4][0].y, 1e-9);
  }
});

// ---------------------------------------------------------------- output warp and export (warp.js)

test('rectify: a zero bend changes nothing, a bend moves the samples; bendRecord only when bent', () => {
  globalThis.ImageData ??= class { constructor(w, h) { this.width = w; this.height = h; this.data = new Uint8ClampedArray(w * h * 4); } };
  // source: a gradient, red = x, green = y
  const sw = 200, sh = 260, data = new Uint8ClampedArray(sw * sh * 4);
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) data.set([x, y, 0, 255], (y * sw + x) * 4);
  const src = { data, width: sw, height: sh };
  const q = [{ x: 20, y: 20 }, { x: 180, y: 25 }, { x: 175, y: 240 }, { x: 25, y: 235 }];
  const plain = rectify(src, q, { width: 100 });
  assert.deepEqual(rectify(src, q, { width: 100, bend: flat([100, 140]) }).data, plain.data);
  const bulge = { size: [150, 210], profiles: [[-24, 24, 0], [0], [0], [0]] }; // top bulges 6 px out (at size 150)
  const bent = rectify(src, q, { width: 100, bend: bulge });
  const g = (img, x, y) => img.data[(y * img.width + x) * 4 + 1];
  assert.ok(g(plain, 50, 0) - g(bent, 50, 0) >= 3, 'the top middle samples further out'); // 6 px at 150 → 4 px at 100
  assert.equal(g(bent, 0, 70), g(plain, 0, 70)); // the left side is unchanged
  // export: only with bend guides
  const store = createStore();
  store.dispatch({ type: 'adoptQuad', quad: [{ x: 0, y: 0 }, { x: 630, y: 0 }, { x: 630, y: 880 }, { x: 0, y: 880 }] });
  assert.deepEqual(bendRecord(store.getState()), {});
  store.dispatch({ type: 'setGuides', bend: { top: [{ x: 315, y: -6 }] }, arc: { TL: { x: 9, y: 9 } } });
  const rec = bendRecord(store.getState());
  assert.deepEqual(rec.bend.size, [630, 880]);
  close(polyval(rec.bend.profiles[0], 0.5), 6, 1e-4);
  assert.ok(rec.radius_ratio > 0.04 && rec.radius_ratio < 0.06);
});
