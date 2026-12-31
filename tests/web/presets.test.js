// @ts-check
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { changedFields, cleanPresets, createPresetStore, defaultsEntry, freeName, isPresets, layered, merged, none, presetsFile, withoutPreset, withPreset } from '../../src/web/lib/presets.js';

const TIME = '2026-12-31T10:00:00.000Z';
/** @param {string} id @param {any} [more] @returns {any} */
const preset = (id, more = {}) => ({ id: `preset-${id}`, app: 'bleed', name: id, description: '', created: TIME, updated: TIME, settings: { all: 3, unit: 'mm' }, ...more });
const text = (/** @type {any} */ v) => String(v);

test('presets: what is saved can be read again', async () => {
  const defaults = await defaultsEntry('bleed', '0.27.0', { settings: { all: 0.125, unit: 'in' } });
  const data = withPreset(none(), preset('a', { defaults: defaults.id, maker: { version: '0.27.0', output: 1 }, view: { guides: [] } }), defaults);
  assert.deepEqual(cleanPresets(JSON.parse(JSON.stringify(data))), data);
  assert.ok(isPresets(data));
  assert.ok(!isPresets({ app: 'bleed', settings: {}, presets: [] }), 'the settings of a picture');
});

test('presets: what is damaged or unknown is left out', () => {
  const raw = { format: 1, defaults: [{ id: 'x' }, null], presets: [null, 3, preset('ok'), preset('ok', { name: 'the same id' }), preset('no-name', { name: ' ' }), preset('app', { app: 'other' }),
    preset('empty', { settings: undefined }), preset('list', { settings: [1] }), preset('long', { name: 'x'.repeat(500), defaults: 'missing', created: 'never' })] };
  const { presets, defaults } = cleanPresets(raw);
  assert.deepEqual(presets.map((p) => p.id), ['preset-ok', 'preset-long']);
  assert.equal(presets[1].name.length, 80);
  assert.equal(presets[1].defaults, undefined);
  assert.deepEqual(defaults, []);
  assert.deepEqual(cleanPresets('nonsense'), none());
  assert.throws(() => cleanPresets({ format: 99, presets: [] }), /newer version/);
});

test('presets: the same defaults are stored once, and go with the last preset', async () => {
  const one = await defaultsEntry('bleed', '0.27.0', { settings: { all: 1, unit: 'in' } });
  const later = await defaultsEntry('bleed', '0.28.0', { settings: { unit: 'in', all: 1 } }); // another order is no other value
  const other = await defaultsEntry('bleed', '0.28.0', { settings: { all: 2, unit: 'in' } });
  assert.equal(one.id, later.id);
  assert.notEqual(one.id, other.id);
  assert.notEqual(one.id, (await defaultsEntry('lineart', '0.27.0', one.values)).id);
  let data = withPreset(none(), preset('a', { defaults: one.id }), one);
  data = withPreset(data, preset('b', { defaults: later.id }), later);
  assert.deepEqual(data.defaults.map((d) => d.version), ['0.27.0']);
  data = withPreset(data, preset('c', { defaults: other.id }), other);
  assert.equal(data.defaults.length, 2);
  data = withoutPreset(data, 'preset-a');
  assert.equal(data.defaults.length, 2);
  data = withoutPreset(data, 'preset-b');
  assert.deepEqual(data.defaults.map((d) => d.id), [other.id]);
  assert.deepEqual(presetsFile(withPreset(data, preset('d')), [preset('d')]).defaults, [], 'a file has only what it needs');
});

test('presets: a file adds, and replaces nothing', async () => {
  const defaults = await defaultsEntry('bleed', '0.27.0', { settings: { all: 1 } });
  const here = withPreset(none(), preset('a'));
  const file = cleanPresets({ format: 1, defaults: [defaults], presets: [preset('a'), preset('a2', { name: 'A', settings: { all: 9 }, defaults: defaults.id }), preset('l', { app: 'lineart', name: 'a' })] });
  const first = merged(here, file);
  assert.deepEqual(first.added.map((p) => p.name), ['A (2)', 'a']);
  assert.equal(first.known, 1);
  assert.equal(first.data.defaults.length, 1);
  const again = merged(first.data, file);
  assert.deepEqual([again.added.length, again.known], [0, 3], 'the same file twice adds nothing');
  const changed = merged(here, cleanPresets({ format: 1, presets: [preset('a', { settings: { all: 5 } })] }));
  assert.equal(changed.data.presets.length, 2);
  assert.notEqual(changed.added[0].id, 'preset-a');
  assert.equal(changed.data.presets[0].settings?.all, 3);
});

test('presets: names are free within the app', () => {
  const list = [preset('Old cards'), preset('old cards (2)')];
  assert.equal(freeName(list, 'bleed', 'Old cards'), 'Old cards (3)');
  assert.equal(freeName(list, 'bleed', 'Old cards', 'preset-Old cards'), 'Old cards');
  assert.equal(freeName(list, 'info', 'Old cards'), 'Old cards');
});

test('presets: only the changed settings over the current ones, with what belongs to them', () => {
  const fields = ['all', 'unit', 'method', 'band'].map((name) => ({ name, label: name, group: '', text }));
  const defaults = { all: 0.125, unit: 'in', method: 'auto', band: null }, saved = { all: 0.25, unit: 'in', method: 'auto' }; // band did not exist yet
  const names = changedFields(fields, saved, defaults).map((f) => f.name);
  assert.deepEqual(names, ['all']);
  assert.deepEqual(layered({ all: 3, unit: 'mm', method: 'mirror', band: 5 }, saved, names, [['all', 'unit']]), { all: 0.25, unit: 'in', method: 'mirror', band: 5 });
  assert.deepEqual(layered({ palette: 'x', pens: [1] }, { palette: '' }, ['palette'], [['palette', 'pens']]), { palette: '' });
  assert.deepEqual(changedFields([{ ...fields[0], value: (all) => all.all > 0 }], { all: 1 }, { all: 2 }), [], 'a field may compare something else');
});

test('presets: the store keeps the list, and says when it cannot', () => {
  let kept = /** @type {string | null} */ (null), full = false;
  const store = createPresetStore(undefined, { getItem: () => kept, setItem: (_, v) => { if (full) throw new DOMException('full', 'QuotaExceededError'); kept = v; } });
  assert.deepEqual(store.data, none());
  store.set(withPreset(store.data, preset('a')));
  assert.equal(store.data.presets.length, 1);
  full = true;
  assert.throws(() => store.set(none()), /no room/);
  full = false;
  kept = '{"format": 99, "presets": []}';
  assert.deepEqual(store.data, none());
  assert.throws(() => store.set(none()), /newer version/);
  kept = 'broken';
  assert.deepEqual(store.data, none());
});
