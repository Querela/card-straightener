// Tests for src/web/lineart/settings.js: node --test tests/web/ (or npm test)
import test from 'node:test';
import assert from 'node:assert/strict';

import { createWheelReader } from '../../src/web/lib/wheel.js';
import { createHistory, DEFAULTS, FIELDS, fromStored, keptWindow, presetOf, PRESETS, stepAfterChange, STEPS, toOptions, valueText, withPreset } from '../../src/web/lineart/settings.js';

test('only changed settings are sent', () => {
  assert.deepEqual(toOptions({ ...DEFAULTS, marks: [] }), {});
  const marks = [{ kind: 'remove', x: 0.5, y: 0.5 }];
  assert.deepEqual(toOptions({ ...DEFAULTS, colors: 8, ink: 0, marks }), { colors: 8, ink: 0, marks });
});

test('stored settings: unknown names and impossible values are dropped', () => {
  assert.deepEqual(fromStored(null), { ...DEFAULTS });
  const s = fromStored({ colors: 9, gap: 'x', width: 1e9, nonsense: 1, upscale: 'on', overflow: true, content: 'all', edges: NaN });
  assert.deepEqual(toOptions(s), { colors: 9, overflow: true });
  assert.equal(fromStored({ upscale: false }).upscale, false);
});

test('presets change only their own settings', () => {
  const s = withPreset({ ...DEFAULTS, gap: 0, colors: 33 }, 'simple');
  assert.equal(presetOf(s), 'simple');
  assert.equal(s.gap, 0);
  assert.equal(presetOf(withPreset(s, 'balanced')), 'balanced');
  assert.equal(presetOf({ ...s, colors: 9 }), null);
});

test('every setting has one control inside the limits of its slider', () => {
  const names = FIELDS.map((f) => f.name);
  assert.equal(new Set(names).size, names.length);
  for (const f of FIELDS) {
    assert.ok(f.name in DEFAULTS && (f.step === 0 || STEPS.some((s) => s.n === f.step)), f.name);
    if (f.kind !== 'range') continue;
    for (const v of [DEFAULTS[f.name], ...Object.values(PRESETS).map((p) => p[f.name])]) {
      if (v != null) assert.ok(v >= f.min && v <= f.max && Number.isInteger((v - f.min) / f.by), `${f.name} = ${v}`);
    }
  }
});

test('the picture shows a step that depends on the changed setting', () => {
  assert.equal(stepAfterChange(5, 6, false), 6); // the result depends on the lines
  assert.equal(stepAfterChange(5, 2, false), 5); // the text step does not: show the lines
  assert.equal(stepAfterChange(2, 2, false), 2);
  assert.equal(stepAfterChange(1, 3, false), 3);
  assert.equal(stepAfterChange(4, 6, false), 4); // with learned lines the colours do not show in the drawing
  assert.equal(stepAfterChange(4, 6, true), 6);
  assert.equal(stepAfterChange(0, 2, false), 6); // quick sliders: the result
  assert.equal(stepAfterChange(0, 5, false), 5);
});

test('history: a moving slider is one step', () => {
  const h = createHistory({ a: 1 });
  h.set({ a: 2 }, 'width: 2', 'width');
  h.set({ a: 3 }, 'width: 3', 'width');
  h.close();
  h.set({ a: 4 }, 'width: 4', 'width');
  h.close();
  h.set({ a: 4 }, 'nothing changed');
  assert.deepEqual(h.pastLabels, ['width: 4', 'width: 3']);
  h.undo();
  assert.equal(h.state.a, 3);
  h.undo();
  assert.equal(h.state.a, 1);
  assert.deepEqual(h.futureLabels, ['width: 3', 'width: 4']);
  h.undo();
  h.redo();
  assert.equal(h.state.a, 3);
  h.set({ a: 9 }, 'other');
  assert.deepEqual(h.futureLabels, []);
  h.undo(Infinity);
  assert.equal(h.state.a, 1);
  h.redo(2);
  assert.equal(h.state.a, 9);
  h.reset({ a: 0 });
  assert.deepEqual(h.pastLabels, []);
});

test('the undo list names the values', () => {
  const field = (/** @type {string} */ name) => /** @type {any} */ (FIELDS.find((f) => f.name === name));
  assert.equal(valueText(field('width'), 120), '120 %');
  assert.equal(valueText(field('ink'), null), 'automatic');
  assert.equal(valueText(field('overflow'), true), 'on');
  assert.equal(valueText(field('upscale'), false), 'never');
});

test('the next card keeps the choice of the art window, not a frame', () => {
  assert.equal(keptWindow({ window: 'art' }), 'art');
  assert.equal(keptWindow({ window: [0, 0, 0.5, 1] }), null);
  assert.equal(fromStored({ window: 'art' }).window, 'art');
  assert.equal(fromStored(null).window, null);
});

test('wheel: a swipe on a trackpad moves, a pinch and a mouse wheel zoom', () => {
  const read = createWheelReader();
  const e = (/** @type {any} */ x) => /** @type {any} */ ({ deltaX: 0, deltaY: 0, deltaMode: 0, ctrlKey: false, timeStamp: 0, ...x });
  assert.deepEqual(read(e({ deltaY: 7, timeStamp: 1000 }), 600), { dx: -0, dy: -7 });
  assert.deepEqual(read(e({ deltaY: 120, wheelDeltaY: -120, timeStamp: 1100 }), 600), { dx: -0, dy: -120 }); // still the same swipe
  assert.ok('zoom' in read(e({ deltaY: 7, ctrlKey: true, timeStamp: 1150 }), 600));
  assert.ok('zoom' in read(e({ deltaY: 100, wheelDeltaY: -120, timeStamp: 5000 }), 600));
  /** @type {any} */ (globalThis).devicePixelRatio = 1.25; // the browser divides both numbers
  assert.ok('zoom' in read(e({ deltaY: 80, wheelDeltaY: -96, timeStamp: 5500 }), 600));
  assert.ok('zoom' in read(e({ deltaY: 40, wheelDeltaY: -96, timeStamp: 5600 }), 600));
  assert.ok('dx' in read(e({ deltaY: 61, wheelDeltaY: -73, timeStamp: 5700 }), 600));
  delete (/** @type {any} */ (globalThis).devicePixelRatio);
  assert.ok('zoom' in read(e({ deltaY: 3, deltaMode: 1, timeStamp: 6000 }), 600));
});
