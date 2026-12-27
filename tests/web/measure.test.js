// Measuring on a picture: the points, distances to an outline, the texts and the grid (lib/measure.js, ui/measure.js)
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  areaText, boxOffset, constrained, isLive, lengthText, measureHints, measurementJSON, measurementText, offsetMark, readoutText,
  scaledBy, withMode, withoutLast, withoutPoints, withPoint,
} from '../../src/web/lib/measure.js';
import { cardView, drawGrid, MEASURE_KEYS, toImage, toScreen } from '../../src/web/ui/measure.js';

/** @param {string} mode @param {...[number, number]} points */
const measurement = (mode, ...points) => points.reduce((m, [x, y]) => withPoint(m, { x, y }), withMode({ on: false, mode: 'distance', points: [] }, { mode }));
const near = (a, b, message) => assert.ok(Math.abs(a - b) < 1e-9, message || `${a} is not ${b}`);
/** A card of 630 × 880 px: 0.1 mm per px. */
const CARD = { name: 'card.png', mmPerPx: 0.1, offset: (p) => boxOffset(p, [-0.5, -0.5, 629.5, 879.5], 'edge') };

test('a kind clears the points and turns measuring on, leaving keeps them', () => {
  const m = measurement('distance', [1, 2]);
  assert.equal(m.on, true);
  assert.deepEqual(withMode(m), { ...m, on: false });
  assert.deepEqual(withMode(withMode(m)), m);
  assert.deepEqual(withMode(m, { mode: 'distance' }).points, m.points, 'the same kind keeps them');
  assert.deepEqual(withMode(m, { mode: 'polygon' }), { on: true, mode: 'polygon', points: [] });
  assert.equal(withMode(m, { mode: 'circle' }).mode, 'distance', 'an unknown kind is ignored');
});

test('points: one, two and then over, or any number', () => {
  const three = /** @type {[number, number][]} */ ([[1, 1], [2, 2], [3, 3]]);
  assert.deepEqual(measurement('point', ...three).points, [{ x: 3, y: 3 }]);
  assert.deepEqual(measurement('distance', ...three.slice(0, 2)).points.length, 2);
  assert.deepEqual(measurement('distance', ...three).points, [{ x: 3, y: 3 }]);
  const polygon = measurement('polygon', ...three);
  assert.equal(polygon.points.length, 3);
  assert.deepEqual(withoutLast(polygon).points, [{ x: 1, y: 1 }, { x: 2, y: 2 }]);
  assert.deepEqual(withoutPoints(polygon), { on: true, mode: 'polygon', points: [] });
  const empty = withoutPoints(polygon);
  assert.equal(withoutLast(empty), empty, 'nothing to remove is no change');
});

test('Shift keeps to one direction, only while a line follows the pointer', () => {
  const one = measurement('distance', [10, 10]);
  assert.ok(isLive(one) && !isLive(withMode(one)) && !isLive(measurement('distance', [1, 1], [2, 2])) && !isLive(measurement('point', [1, 1])));
  assert.deepEqual(constrained(one, { x: 50, y: 20 }), { x: 50, y: 10 });
  assert.deepEqual(constrained(one, { x: 20, y: 50 }), { x: 10, y: 50 });
  const free = { x: 50, y: 20 };
  assert.equal(constrained(measurement('distance'), free), free);
});

test('points stay at their place when the resolution changes', () => {
  const m = measurement('distance', [-0.5, 9.5], [99.5, 0]);
  assert.deepEqual(scaledBy(m, 2).points, [{ x: -0.5, y: 19.5 }, { x: 199.5, y: 0.5 }]); // the outer edge stays the outer edge
  scaledBy(scaledBy(m, 1.7), 1 / 1.7).points.forEach((p, i) => { near(p.x, m.points[i].x); near(p.y, m.points[i].y); });
  assert.equal(scaledBy(m, 1), m);
});

test('distance to a box: the nearest side, + outward, round corners', () => {
  /** @type {[number, number, number, number]} */
  const box = [0, 0, 100, 200];
  const at = (x, y, r = 0) => boxOffset({ x, y }, box, 'cut line', r);
  assert.deepEqual([at(50, -3), at(50, 5), at(110, 100), at(98, 100), at(50, 204), at(-7, 100)].map((o) => [o.side, o.d]),
    [['top', 3], ['top', -5], ['right', 10], ['right', -2], ['bottom', 4], ['left', 7]]);
  near(at(-3, -4).d, 5, 'a corner outside: straight to it');
  near(at(0, 0).d, 0);
  near(at(0, 0, 10).d, 10 * Math.SQRT2 - 10, 'a round corner is cut off');
  near(at(50, 5, 10).d, -5, 'the radius changes nothing at the sides');
  assert.equal(at(1, 1).ref, 'cut line');
});

test('texts have mm where the size is known, else px alone', () => {
  assert.equal(lengthText(118, CARD), '118.0 px = 11.8 mm');
  assert.equal(lengthText(118, {}), '118.0 px');
  assert.equal(areaText(5000, CARD), '5000 px² = 50.0 mm²');
  const p = { x: 99.5, y: 300 };
  assert.equal(offsetMark(CARD, p), ' left −100.0 px = −10.0 mm');
  assert.equal(offsetMark({ offset: CARD.offset }, p), ' left −100.0');
  assert.equal(offsetMark({}, p), '');

  const line = measurement('distance', [100, 400], [160, 480]);
  assert.match(measurementText(line, CARD), /^card\.png {2}A \(100\.0, 400\.0\) left −100\.5 px = −10\.\d mm \[edge\] · B .+ · distance 100\.0 px = 10\.0 mm \(dx 60\.0, dy 80\.0, 53\.1°\)$/);
  assert.equal(measurementText(line, {}), 'A (100.0, 400.0) · B (160.0, 480.0) · distance 100.0 px (dx 60.0, dy 80.0, 53.1°)');
  assert.match(measurementText(line, CARD, p, true), /^card\.png {2}\(99\.5, 300\.0\) left/, 'key C: the pointer first');
  const square = measurement('polygon', [0, 0], [100, 0], [100, 100], [0, 100]);
  assert.match(measurementText(square, CARD), /polygon 4 points .+ perimeter 400\.0 px = 40\.0 mm · area 10000 px² = 100\.0 mm²$/);
  assert.equal(measurementText(measurement('distance'), CARD), '');
});

test('JSON is px only', () => {
  assert.equal(measurementJSON(measurement('polygon', [1.04, 2], [3, 4.26])), '[[1,2],[3,4.3]]');
  assert.equal(measurementJSON(measurement('point', [1, 2]), { x: 9, y: 9 }), '[[1,2]]');
  assert.equal(measurementJSON(measurement('point', [1, 2]), { x: 9, y: 9 }, true), '[[9,9]]');
  assert.equal(measurementJSON(measurement('point')), '');
});

test('the readout: the pointer, else the measurement, else what to do', () => {
  const line = measurement('distance', [100, 400], [160, 480]);
  assert.equal(readoutText(line, CARD, { x: 99.5, y: 300 }), 'x 99.5 · y 300.0 · edge left −100.0 px = −10.0 mm');
  assert.equal(readoutText(line, CARD, null), 'A→B 100.0 px = 10.0 mm (dx 60.0, dy 80.0)');
  assert.equal(readoutText(measurement('distance'), CARD, null), 'Click the first point');
  assert.equal(readoutText(withMode(measurement('distance')), CARD, null), 'Move over the picture');
});

test('the status bar names what moves the picture', () => {
  const text = (/** @type {any} */ ctx) => measureHints(measurement('distance'), ctx).flat().map((s) => s.text || `[${s.kbd}]`).join('');
  assert.match(text({ pan: 'drag pans' }), /drag pans · wheel zooms$/);
  assert.doesNotMatch(text({ pan: 'drag pans' }), /right drag/);
  assert.doesNotMatch(text({ touch: true }), /\[/, 'no keys on touch screens');
});

test('the grid counts from the corner of the card, into the bleed below 0', () => {
  const labels = [], xs = [];
  const nothing = () => {};
  const ctx = /** @type {any} */ ({ save: nothing, restore: nothing, beginPath: nothing, stroke: nothing, lineTo: nothing, strokeText: nothing, moveTo: (x) => xs.push(x), fillText: (t, x) => labels.push([t, x]) });
  const view = cardView(100, 100, 2);
  drawGrid(ctx, view, { w: 500, h: 500, dpr: 1 }, [-20.5, -20.5, 79.5, 79.5], '10');
  const names = labels.map(([t]) => Number(t));
  assert.ok(names.includes(0) && names.every((n) => n >= -20 && n < 80), names.join());
  assert.equal(labels.find(([t]) => t === '0')[1], 101, 'in the middle of the first pixel');
  assert.ok(Math.min(...xs) >= 59 && Math.max(...xs) <= 259, 'only over the picture');
  assert.deepEqual(toImage(view, toScreen(view, { x: 7, y: -3 })), { x: 7, y: -3 });
});

test('the keys of measuring are the same everywhere', () => {
  assert.deepEqual([...new Set(MEASURE_KEYS.flatMap((k) => k.key.split(' ')))].sort(), ['C', 'G', 'M', 'X', 'Z']);
});
