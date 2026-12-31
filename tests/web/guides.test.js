// @ts-check
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { GUIDES, guideLines, MIRRORS, mirrorsFor, readGuides } from '../../src/web/lineart/guides.js';

const near = (/** @type {number[]} */ a, /** @type {number[]} */ b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-9);

test('guides lie in the frame', () => {
  for (const { value } of GUIDES) {
    for (const { value: mirror } of MIRRORS) {
      for (const ratio of [0.7, 1, 1.45]) {
        const lines = guideLines([value], { [value]: mirror }, ratio);
        assert.ok(lines.length && lines.flat().every((p) => p.every((v) => v >= -1e-9 && v <= 1 + 1e-9)), `${value} ${mirror} ${ratio}`);
      }
    }
  }
  assert.deepEqual(guideLines([], {}, 1), []);
  assert.equal(guideLines(['thirds', 'cross'], {}, 1).length, 10);
});

test('right angles and the circle depend on the proportions of the frame', () => {
  for (const ratio of [0.7, 1, 1.45]) {
    for (const mirror of ['off', 'x']) {
      const [[a, b], ...others] = guideLines(['golden'], { golden: mirror }, ratio);
      for (const [c, d] of others) assert.ok(Math.abs((b[0] - a[0]) * (d[0] - c[0]) * ratio ** 2 + (b[1] - a[1]) * (d[1] - c[1])) < 1e-9, `${mirror} ${ratio}`);
    }
    const far = guideLines(['circle'], {}, ratio)[0].map(([u, v]) => Math.hypot((u - 0.5) * ratio, v - 0.5));
    assert.ok(Math.max(...far) - Math.min(...far) < 1e-9 && Math.abs(far[0] - 0.4 * Math.min(1, ratio)) < 1e-9, String(ratio));
  }
});

test('the golden spiral', () => {
  const [line] = guideLines(['spiral'], {}, 1);
  assert.ok(near(line[0], [0, 1]) && line.some((p) => near(p, [(Math.sqrt(5) - 1) / 2, 0]))); // from a corner to the golden section of the opposite side
  const steps = line.slice(1).map((p, i) => Math.hypot(p[0] - line[i][0], p[1] - line[i][1]));
  assert.ok(Math.max(...steps) < 0.13 && steps.at(-1) < steps[0] / 5, 'without jumps, and ever smaller');
  const eye = 1 / (1 + ((Math.sqrt(5) - 1) / 2) ** 2), end = /** @type {number[]} */ (line.at(-1));
  assert.ok(Math.hypot(end[0] - eye, end[1] - eye) < 0.03, String(end));
  assert.ok(near(guideLines(['spiral'], { spiral: 'x' }, 1)[0][0], [1, 1]) && near(guideLines(['spiral'], { spiral: 'y' }, 1)[0][0], [0, 0]) && near(guideLines(['spiral'], { spiral: 'both' }, 1)[0][0], [1, 0]));
});

test('only what changes a guide can be chosen for mirroring', () => {
  const values = (/** @type {string | undefined} */ guide) => mirrorsFor(guide).map((m) => m.value);
  assert.deepEqual([values('spiral'), values('triangle'), values('golden'), values('open'), values('thirds'), values(undefined)], [['off', 'x', 'y', 'both'], ['off', 'y'], ['off', 'x'], ['off', 'x'], ['off'], ['off']]);
  // every way that is offered looks different, and no other look is missing
  const drawn = (/** @type {string} */ g, /** @type {string} */ mirror) => guideLines([g], { [g]: mirror }, 1.45).map((l) => [...new Set(l.map((p) => p.map((v) => Math.round(v * 1e6)).join()))].sort().join(' ')).sort().join('|');
  for (const { value: g } of GUIDES) {
    const offered = new Set(values(g).map((m) => drawn(g, m)));
    assert.equal(offered.size, values(g).length, g);
    assert.deepEqual(offered, new Set(MIRRORS.map((m) => drawn(g, m.value))), g);
  }
});

test('each guide is mirrored for itself', () => {
  const both = guideLines(['spiral', 'curve'], { spiral: 'x', triangle: 'y' }, 1);
  assert.deepEqual(both, [...guideLines(['spiral'], { spiral: 'x' }, 1), ...guideLines(['curve'], {}, 1)]);
});

test('guides of a record', () => {
  assert.deepEqual(readGuides({ guides: ['spiral', 'nope', 'thirds', 'spiral'], mirrors: { spiral: 'y', thirds: 'x', curve: 'x', triangle: 'off', nope: 'x' } }), { guides: ['spiral', 'thirds'], mirrors: { spiral: 'y', curve: 'x' } });
  for (const wrong of [undefined, null, 'x', { guides: 'thirds', mirrors: 3 }]) assert.deepEqual(readGuides(wrong), { guides: [], mirrors: {} });
});
