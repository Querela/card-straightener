// The settings of the print bleed page (src/web/bleed/settings.js).
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  bleedSpec, DEFAULTS, defaultFor, FIELDS, fromStored, guidesFromStored, METHODS, PRESETS, presetOf, shows, toOptions, toRecord, toStored, withChange, withPreset,
} from '../../src/web/bleed/settings.js';

test('bleed settings: every row has a default, and every choice exists', () => {
  for (const f of FIELDS) assert.ok(f.name in DEFAULTS, f.name);
  assert.ok(METHODS.some((m) => m.value === DEFAULTS.method));
});

test('bleed settings: the bleed keeps its size in another unit', () => {
  const mm = withChange(DEFAULTS, 'unit', 'mm');
  assert.equal(mm.all, 3.175);
  assert.equal(bleedSpec(mm), '3.175mm');
  assert.equal(withChange(mm, 'unit', 'in').all, 0.125);
  assert.equal(withChange(DEFAULTS, 'unit', 'px', { dpi: 600, width: 1488 }).all, 75);
  assert.equal(defaultFor(mm, 'all'), 3.175); // so ↺ is not offered only because of the unit
});

test('bleed settings: the sides start with the common value and keep their own', () => {
  const own = withChange(withChange(DEFAULTS, 'perSide', true), 'left', 0);
  assert.equal(bleedSpec(own), '0.125in 0.125in 0.125in 0in');
  assert.equal(bleedSpec(withChange(own, 'perSide', false)), '0.125in');
  assert.equal(withChange(withChange(own, 'perSide', false), 'perSide', true).left, 0);
  assert.deepEqual([shows(own, 'all'), shows(own, 'top'), shows(DEFAULTS, 'top')], [false, true, false]);
});

test('bleed settings: presets', () => {
  assert.equal(presetOf(DEFAULTS), 0);
  for (const [i, p] of PRESETS.entries()) assert.equal(presetOf(withPreset(withChange(DEFAULTS, 'perSide', true), p)), i);
  assert.equal(presetOf(withChange(DEFAULTS, 'all', 0.2)), -1);
});

test('bleed settings: storage, also from before 0.9.0', () => {
  const s = withChange(withChange(DEFAULTS, 'method', 'smear'), 'band', 12);
  assert.deepEqual(toStored(s), { method: 'smear', band: 12 });
  assert.deepEqual(fromStored(toStored(s)), s);
  const old = { perSide: true, guides: true, all: '3', top: '2', right: '', bottom: '3', left: '3', smear_radius: '2', inpaint_radius: '99', inset: '4', band: '', unit: 'mm', method: 'mirror', color_mode: 'nonsense', corners: 'round', resolution: '600' };
  assert.deepEqual(fromStored(old), { ...DEFAULTS, perSide: true, all: 3, top: 2, bottom: 3, left: 3, inset: 4, unit: 'mm', method: 'mirror', corners: 'round', resolution: '600' });
  for (const bad of [null, 'x', 3]) assert.deepEqual(fromStored(bad), DEFAULTS);
  assert.deepEqual([guidesFromStored(true), guidesFromStored(false), guidesFromStored(undefined), guidesFromStored(['safe', 'x'])], [['cut', 'safe'], [], ['cut', 'safe'], ['safe']]);
});

test('bleed settings: options for the computation', () => {
  assert.deepEqual(toOptions(DEFAULTS), { bleed: '0.125in', method: 'auto', color_mode: 'along', inset: 0, band: null, corners: 'auto', dpi: null, smear_radius: 2, inpaint_radius: 5 });
  assert.equal(toOptions({ ...DEFAULTS, resolution: '300' }).dpi, 300);
});

test('bleed settings: a file has all of them, and they come back as they were', () => {
  assert.deepEqual(Object.keys(toRecord(DEFAULTS)).sort(), Object.keys(DEFAULTS).sort());
  const s = { ...DEFAULTS, unit: 'mm', perSide: true, all: 3, top: 1, right: 2, bottom: 3, left: 4, method: 'color', color_mode: 'sides', smear_radius: 4, inpaint_radius: 9, corners: 'none', inset: 2, band: 12, resolution: '600' };
  for (const k of Object.keys(DEFAULTS)) assert.notDeepEqual(/** @type {any} */ (s)[k], DEFAULTS[k], `${k} is not tested`);
  assert.deepEqual(fromStored(JSON.parse(JSON.stringify(toRecord(s)))), s);
  assert.equal(fromStored(toRecord({ ...DEFAULTS, all: null })).all, 0); // an empty field is no bleed, not the default
});
