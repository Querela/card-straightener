// @ts-nocheck
/* What a preset holds in each app: the names of all settings, and that values survive saving and reading. */
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { BUILT_IN, cleanParts, presetOfPage, PRESET_DEFAULTS, SETTING_FIELDS, VIEW_FIELDS, viewOfPage } from '../../src/web/lineart/presets.js';
import { DEFAULTS, defaultOf, fromStored, PER_CARD } from '../../src/web/lineart/settings.js';
import * as info from '../../src/web/info/presets.js';
import * as picker from '../../src/web/picker/settings.js';
import { createStore } from '../../src/web/picker/picker.js';
import * as bleed from '../../src/web/bleed/presets.js';
import * as bleedSettings from '../../src/web/bleed/settings.js';
import { changedFields, layered } from '../../src/web/lib/presets.js';

const again = (/** @type {any} */ v) => JSON.parse(JSON.stringify(v));

test('line art: every setting that changes the drawing is in the list of a preset, with words for its value', () => {
  const names = SETTING_FIELDS.map((f) => f.name), { settings, view } = PRESET_DEFAULTS;
  assert.equal(new Set(names).size, names.length);
  const missing = Object.keys({ ...DEFAULTS, ...settings }).filter((k) => !names.includes(k) && !['marks', 'color_names', 'pens', 'palette_name'].includes(k)); // legend stands for the last ones
  assert.deepEqual(missing, []);
  assert.ok(!('marks' in settings) && !('mark_poor' in settings));
  for (const f of SETTING_FIELDS) assert.ok(f.group && f.text(settings[f.name] ?? null, settings), f.name);
  for (const f of VIEW_FIELDS) assert.ok(f.text(view[f.name] ?? null, view), f.name);
  // the groups come one after the other, so that each has its name once in the table
  const groups = SETTING_FIELDS.map((f) => f.group).filter((g, i, all) => g !== all[i - 1]);
  assert.equal(new Set(groups).size, groups.length, groups.join());
  assert.ok(BUILT_IN.every((p) => p.name && Object.keys(p.settings).length === 4));
});

test('line art: marks and a frame of the card are not in a preset, the art window is', () => {
  const page = { ...fromStored({ colors: 9, study_hidden: ['text'] }), window: [0.1, 0.1, 0.9, 0.9], marks: [{ kind: 'subject', x: 0.5, y: 0.5 }] };
  const settings = presetOfPage(page, null);
  assert.equal(settings.window, null);
  assert.ok(!('marks' in settings));
  assert.deepEqual(changedFields(SETTING_FIELDS, settings, PRESET_DEFAULTS.settings).map((f) => f.name), ['colors', 'study_hidden']);
  assert.equal(presetOfPage({ ...page, window: 'art' }, null).window, 'art');
  assert.deepEqual(cleanParts({ settings: again(settings) }), { settings });
});

test('line art: pens go along with colour by numbers, and tell two legends apart', () => {
  const pens = { name: 'Mine', colors: [{ code: 'A', hex: '112233' }, { code: 'B', hex: '445566' }] };
  const page = { ...fromStored({ palette: 'file:Mine' }), numbers: true }, settings = presetOfPage(page, pens);
  assert.deepEqual([settings.palette_name, settings.pens], ['Mine', pens.colors]);
  assert.deepEqual(cleanParts({ settings: again(settings) }), { settings });
  const legend = SETTING_FIELDS.filter((f) => f.name === 'palette');
  assert.equal(legend[0].text(settings.palette, settings), 'Mine (2 pens)');
  assert.equal(changedFields(legend, settings, { ...settings, palette: 'file:Other', palette_name: 'Other' }).length, 0);
  assert.equal(changedFields(legend, settings, { ...settings, pens: [pens.colors[0]] }).length, 1);
  assert.equal(presetOfPage({ ...page, numbers: false }, pens).pens, undefined);
});

test('line art: the view, and what is damaged in it', () => {
  const view = viewOfPage({ view: 'light', below: 0.3, layers: null, mark_poor: false, guides: ['thirds', 'spiral'], mirrors: { spiral: 'x', triangle: 'y' } });
  assert.deepEqual(view.mirrors, { spiral: 'x' }); // of the ones that are on
  assert.deepEqual(cleanParts({ view: again(view) }), { view });
  assert.deepEqual(VIEW_FIELDS.map((f) => f.text(view[f.name], view)), ['Light and shadow', '30 %', 'off', 'off', 'Thirds, Golden spiral (left–right)']);
  assert.deepEqual(cleanParts({ view: { view: 'x', below: 7, layers: { lines: 1, nothing: 1, art: 'a' }, guides: ['no'], mirrors: 4 } }).view, { ...PRESET_DEFAULTS.view, layers: { lines: 1 } });
  assert.equal(PRESET_DEFAULTS.view.mark_poor, defaultOf('mark_poor'));
  assert.deepEqual(PER_CARD, ['window', 'marks']); // another one would have to stay out of the presets, too
});

test('print bleed: every setting is in the list, and values survive', () => {
  const { settings, view } = bleed.PRESET_DEFAULTS;
  assert.deepEqual(bleed.SETTING_FIELDS.map((f) => f.name).sort(), Object.keys(bleedSettings.DEFAULTS).sort());
  for (const f of bleed.SETTING_FIELDS) assert.ok(f.group && f.text(settings[f.name] ?? null, settings), f.name);
  assert.deepEqual(bleed.VIEW_FIELDS.map((f) => f.text(view[f.name], view)), ['Result', 'Cut line, Safe area']);
  const mine = bleedSettings.toRecord(bleedSettings.fromStored({ perSide: true, top: 2, right: 3, bottom: 2, left: 3, unit: 'mm', method: 'mirror' }));
  assert.deepEqual(bleed.cleanParts({ settings: again(mine), view: { view: 'compare', guides: [] } }), { settings: mine, view: { view: 'compare', guides: [] } });
  assert.deepEqual(bleed.cleanParts({ settings: { method: 'x', all: -1 }, view: { view: 'x', guides: ['cut', 'no'] } }), { settings, view: { view: 'single', guides: ['cut'] } });
});

test('print bleed: an amount brings its unit and the other sides along', () => {
  const now = bleedSettings.toRecord(bleedSettings.fromStored({ perSide: true, top: 1, right: 1, bottom: 1, left: 1, unit: 'mm', inset: 4 }));
  const { settings } = bleed.PRESET_DEFAULTS, wide = { ...settings, all: 0.25 };
  const changed = changedFields(bleed.SETTING_FIELDS, wide, settings).map((f) => f.name);
  assert.deepEqual(changed, ['all']);
  assert.deepEqual(layered(now, wide, changed, bleed.TOGETHER), { ...wide, inset: 4 });
  // with one amount for each side, the one for all of them does not count
  assert.deepEqual(changedFields(bleed.SETTING_FIELDS, now, { ...now, all: 9 }), []);
});

test('picker: settings and view survive, a wrong width means the original resolution', () => {
  const { settings, view } = picker.PRESET_DEFAULTS;
  assert.deepEqual(picker.SETTING_FIELDS.map((f) => f.name).sort(), Object.keys(settings).sort());
  assert.deepEqual(picker.VIEW_FIELDS.map((f) => f.name).sort(), Object.keys(view).sort());
  assert.deepEqual(picker.cleanParts({ settings: {}, view: {} }), { settings, view });
  const mine = { ...settings, check: !settings.check, official: true, resolution: 'custom', width: 900, radius: 50, margin: -4, fill: true };
  assert.deepEqual(picker.cleanParts({ settings: again(mine) }), { settings: mine });
  assert.deepEqual(picker.cleanParts({ settings: { ...mine, width: 9 } }).settings, { ...mine, resolution: 'original', width: null });
  assert.deepEqual(changedFields(picker.SETTING_FIELDS, mine, settings).map((f) => f.text(mine[f.name], mine)), [settings.check ? 'off' : 'on', 'on', 'Custom', '900 px', '-4 px', 'on', '50 %']);
});

test('picker: a view goes to the store and back', () => {
  const store = createStore(), view = { lines: 'segments', mask: 'inside', preview: true, hidden: ['curves', 'saved'], scale: 2, main: false, others: true };
  for (const v of [view, picker.PRESET_DEFAULTS.view]) {
    for (const action of picker.viewActions(store.getState(), v)) store.dispatch(action);
    assert.deepEqual(picker.viewOf(store.getState()), v);
    assert.deepEqual(picker.cleanParts({ view: again(v) }), { view: v });
  }
});

test('card info: only the view, in words, and what is damaged in it', () => {
  const view = { width: 2, labels: 'off', hidden: ['border', 'text:name', 'type'], beside: true, loupe: false };
  assert.deepEqual(info.cleanParts({ settings: { a: 1 }, view: again(view) }), { view });
  assert.deepEqual(info.VIEW_FIELDS.map((f) => f.text(view[f.name], view)), ['2×', 'Off', 'Border, Name, Energy type', 'on', 'off']);
  assert.deepEqual(info.cleanParts({ view: { width: 99, labels: 'x', hidden: [4], online: 'on' } }).view, info.PRESET_DEFAULTS.view);
  assert.deepEqual(info.VIEW_FIELDS.map((f) => f.name).sort(), Object.keys(info.PRESET_DEFAULTS.view).sort());
});
