// Tests for src/web/lineart/settings.js: node --test tests/web/ (or npm test)
import test from 'node:test';
import assert from 'node:assert/strict';

import { createWheelReader } from '../../src/web/lib/wheel.js';
import { parsePalette } from '../../src/web/lib/palettes.js';
import { createPalettes, legendNotes, paletteHTML, paletteOptions } from '../../src/web/lineart/palettes.js';
import { settingsRecord } from '../../src/web/lib/settings-record.js';
import { countColors, histograms, SPECK } from '../../src/web/lib/color-stats.js';
import { brightnessChart, channelsChart, hueRing, percent } from '../../src/web/lineart/analysis/charts.js';
import { AREAS, areaPosition, areaPx, colorsForFile, readPicks, SPECKS, speckShare, viewOfPicks } from '../../src/web/lineart/analysis/picks.js';
import { areasOf } from '../../src/web/lineart/analysis/highlight.js';
import { settingIcon } from '../../src/web/ui/icons.js';
import { readView, STUDIES } from '../../src/web/lineart/analysis/studies.js';
import { createHistory } from '../../src/web/lib/history.js';
import { DEFAULTS, defaultOf, FIELDS, fromRecord, fromSlider, fromStored, keptWindow, modeOfChange, optionsOf, otherTones, presetOf, PAGE_DEFAULTS, PRESETS, shadingAfterChange, stepAfterChange, STEPS, storedGroups, studyOfChange, tonesShow, toOptions, toRecord, toSlider, toStored, valueText, withPreset } from '../../src/web/lineart/settings.js';

test('only changed settings are sent', () => {
  assert.deepEqual(toOptions({ ...DEFAULTS, marks: [] }), {});
  const marks = [{ kind: 'remove', x: 0.5, y: 0.5 }];
  assert.deepEqual(toOptions({ ...DEFAULTS, colors: 8, ink: 0, marks }), { colors: 8, ink: 0, marks });
});

test('stored settings: unknown names and impossible values are dropped', () => {
  assert.deepEqual(fromStored(null), { ...DEFAULTS, ...PAGE_DEFAULTS });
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
    assert.ok(defaultOf(f.name) !== undefined && (f.step === 'quick' || (f.step === 'analysis' && STUDIES.some((s) => s.id === f.study)) || STEPS.some((s) => s.id === f.step)), f.name);
    if (f.kind !== 'range') continue;
    for (const v of [defaultOf(f.name), ...Object.values(PRESETS).map((p) => p[f.name])]) {
      if (v != null) assert.ok(v >= f.min && v <= f.max && Number.isInteger((v - f.min) / f.by), `${f.name} = ${v}`);
    }
  }
});

test('the picture shows a step that depends on the changed setting', () => {
  const ALL = ['quick', ...STEPS.map((s) => s.id)];
  assert.equal(stepAfterChange('lines', 'result', false), 'result'); // the result depends on the lines
  assert.equal(stepAfterChange('lines', 'text', false), 'lines'); // the text step does not: show the lines
  assert.equal(stepAfterChange('text', 'text', false), 'text');
  assert.equal(stepAfterChange('card', 'subject', false), 'subject');
  assert.equal(stepAfterChange('colors', 'result', false), 'colors'); // with learned lines the colours do not show in the drawing
  assert.equal(stepAfterChange('colors', 'result', true), 'result');
  assert.equal(stepAfterChange('quick', 'text', false), 'result'); // quick sliders: the result
  assert.equal(stepAfterChange('quick', 'lines', false), 'lines');
  assert.deepEqual(ALL.map((s) => stepAfterChange(s, 'numbers', false)), ['result', 'numbers', 'numbers', 'subject', 'numbers', 'lines', 'numbers', 'result', 'numbers']); // colour by numbers: from the flat colours only
  assert.deepEqual(ALL.map((s) => stepAfterChange(s, 'numbers', false, true)), ['numbers', 'numbers', 'numbers', 'numbers', 'numbers', 'numbers', 'numbers', 'result', 'numbers']); // unless colours join within the lines
  assert.equal(stepAfterChange('colors', 'numbers', false, false, true), 'colors'); // tones take the place of the colours
  const before = ['quick', 'card', 'text', 'subject', 'colors', 'lines'];
  assert.deepEqual(before.map((s) => stepAfterChange(s, 'shading', false)), ['result', 'shading', 'shading', 'subject', 'colors', 'lines']); // tones
  assert.deepEqual(before.map((s) => stepAfterChange(s, 'shading', true)), before.map(() => 'shading')); // light and shadow
});

test('history: a moving slider is one step', () => {
  const h = createHistory({ a: 1 });
  h.set({ a: 2 }, 'width: 2', 'setting', 'width');
  h.set({ a: 3 }, 'width: 3', 'setting', 'width');
  h.close();
  h.set({ a: 4 }, 'width: 4', 'setting', 'width');
  h.close();
  h.set({ a: 4 }, 'nothing changed');
  assert.deepEqual(h.pastLabels, ['width: 4', 'width: 3']);
  h.undo();
  assert.equal(h.state.a, 3);
  assert.deepEqual(h.pastSteps, [{ label: 'width: 3', icon: 'setting' }]);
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

const PEN = { code: 'B1', hex: '2878c8' };

test('pens are sent only for colour by numbers with a palette', () => {
  const s = { ...DEFAULTS, ...PAGE_DEFAULTS, palette: 'x', pens_only: true, poor_match: 12 };
  assert.deepEqual(toOptions(s, [PEN]), {}); // switched off
  assert.deepEqual(toOptions({ ...s, numbers: true }, [PEN]), { pens: [PEN], pens_only: true, poor_match: 12 });
  assert.deepEqual(toOptions({ ...s, painted: true, numbered: false }, [PEN]), {}); // the drawing alone does not depend on them
  assert.deepEqual(toOptions({ ...s, numbers: true, painted: true, numbered: false }, []), { painted: true, numbered: false }); // also without pens
  assert.deepEqual(toOptions({ ...s, numbers: true }, []), {}); // the palette is not here
  assert.deepEqual(toOptions({ ...s, numbers: true, palette: 'names' }, []), { color_names: true });
});

test('the choice of the legend is kept, also that of older versions, but not that it is on', () => {
  const s = { ...DEFAULTS, ...PAGE_DEFAULTS, numbers: true, palette: 'ohuhu', painted: true, numbered: false, pens_only: true, mark_poor: false };
  assert.deepEqual(toStored(s), { palette: 'ohuhu', painted: true, numbered: false, pens_only: true, mark_poor: false });
  assert.deepEqual(fromStored(toStored(s)), { ...s, numbers: false });
  assert.equal(fromStored({ numbers: true }).numbers, false); // stored before 0.9
  assert.equal(fromStored({ color_names: true }).palette, 'names');
  assert.equal(fromStored({ pens_only: 'x', palette: 3 }).palette, '');
});

test('palette files are checked', () => {
  const ok = { name: ' My pens ', brand: 'X', colors: [{ code: 'B1', hex: '#2878C8', name: 'sea' }] };
  assert.deepEqual(parsePalette(JSON.stringify(ok)), { name: 'My pens', brand: 'X', colors: [{ code: 'B1', hex: '2878c8', name: 'sea' }] });
  for (const bad of ['', '[]', 'null', '{"name":"x"}', '{"name":"x","colors":[]}', '{"name":"x","colors":[{"code":"a","hex":"red"}]}', '{"name":"x","colors":[null]}',
    '{"name":"x","colors":[{"code":"a","hex":"000000"},{"code":"a","hex":"000001"}]}']) assert.throws(() => parsePalette(bad), Error, bad);
});

test('texts of a palette file cannot add markup or script links', () => {
  const p = { id: 'x"', name: 'n', brand: '<img src=x>', url: 'javascript:alert(1)', colors: [{ code: '"><b>', hex: '000000', name: '<i>' }] };
  const html = paletteHTML(p, new Set(), null);
  assert.ok(!html.includes('<img') && !html.includes('<b>') && !html.includes('<i>') && !html.includes('href'));
  assert.ok(paletteHTML({ ...p, url: 'https://example.org/?a="b' }, new Set(), null).includes('href="https://example.org/?a=&quot;b"'));
});

test('the notes name poor matches and shared pens', () => {
  const c = (number, pen, poor) => ({ number, color: '000000', share: 0.1, pen, pen_color: '000000', difference: 1, poor });
  assert.deepEqual(legendNotes({ colors: [c(1, 'A', false), c(2, 'B', true), c(3, 'A', false)], poor_share: 0.123 }),
    ['3 colours on the page.', 'No good match (12 % of the picture): 2 (B).', 'The same pen for: 1 and 3 (A).']);
  assert.deepEqual(legendNotes({ colors: [c(1, 'A', false), c(2, 'B', true), c(3, 'A', false), c(4, 'B', true)], poor_share: 0.123 }, false),
    ['4 colours on the page.', 'No good match (12 % of the picture): B.']); // no numbers that are not on the page
  assert.deepEqual(legendNotes({ colors: [{ number: 1, color: '000000', share: 1 }], poor_share: 0 }), ['1 colour on the page.']);
});

const PENS = [{ code: 'A1', hex: 'aabbcc', name: 'sky' }, { code: 'B2', hex: '102030' }];
/** Settings that all differ from the defaults. */
const changed = () => {
  /** @type {any} */ const s = { ...DEFAULTS, ...PAGE_DEFAULTS };
  for (const f of FIELDS) s[f.name] = f.last ? f.last.value : f.kind === 'check' ? !defaultOf(f.name) : f.kind === 'select' ? Object.values(f.values || Object.fromEntries((f.options || []).map(([o]) => [o, o]))).find((v) => v !== defaultOf(f.name)) : defaultOf(f.name) === f.max ? f.min : f.max;
  return { ...s, size: 800, window: [0.1, 0.1, 0.9, 0.5], marks: [{ kind: 'remove', x: 0.2, y: 0.3, size: 'small' }], palette: 'test', numbers: true };
};

test('settings in a file: all of them, and they come back as they were', () => {
  const s = changed(), record = JSON.parse(JSON.stringify(toRecord(s, { name: 'Test', colors: PENS })));
  assert.deepEqual([record.pens, record.palette_name, 'mark_poor' in record], [PENS, 'Test', false]);
  const { settings, left } = fromRecord(record, true);
  assert.equal(left, '');
  assert.deepEqual({ ...settings, mark_poor: s.mark_poor }, s);
  assert.equal(toRecord({ ...DEFAULTS, ...PAGE_DEFAULTS }, null).pens, undefined);
});

test('settings in a file: for another picture without marks and frame, and nothing wrong is taken', () => {
  const { settings, left } = fromRecord(toRecord(changed(), null), false);
  assert.deepEqual([settings.marks, settings.window, left], [[], null, 'the marks and the frame']);
  assert.deepEqual([fromRecord({ window: 'art' }, false).settings.window, fromRecord({ window: 'art' }, false).left], ['art', '']);
  const bad = fromRecord({ window: [0.9, 0, 0.1, 1], marks: [{ kind: 'x', x: 0, y: 0 }, { kind: 'remove', x: 2, y: 0 }, null, { kind: 'subject', x: 0, y: 1, size: 'huge' }], numbers: 'yes', size: 1e9 }, true).settings;
  assert.deepEqual([bad.window, bad.marks, bad.numbers, bad.size], [null, [{ kind: 'subject', x: 0, y: 1 }], false, 1024]);
  assert.deepEqual(fromRecord(null, true).settings, { ...DEFAULTS, ...PAGE_DEFAULTS });
});

test('pens of saved settings: the same palette, else one of their own that replaces none', async () => {
  const palettes = createPalettes({ fetch: async () => ({ palettes: [{ id: 'test', name: 'Test', colors: PENS }], errors: [] }), onError: () => {} });
  await palettes.refresh();
  assert.deepEqual(palettes.fitting('test', 'Test', PENS), { id: 'test', added: '' });
  assert.deepEqual(palettes.fitting('elsewhere', 'Test', [PENS[1], PENS[0]]), { id: 'test', added: '' }); // the same pens
  const fewer = palettes.fitting('test', 'Test', [PENS[0]]);
  assert.deepEqual([fewer, palettes.pens(fewer.id), palettes.pens('test')], [{ id: 'file:Test (2)', added: 'Test (2)' }, [PENS[0]], PENS]);
  assert.deepEqual(palettes.fitting('test', 'Test', [PENS[0]]), { id: 'file:Test (2)', added: '' }); // a second time it is there
  assert.throws(() => palettes.fitting('test', 'Test', 'x'));
});

test('the open groups of the last visit, also those stored as numbers', () => {
  assert.deepEqual(storedGroups([2, 7, 'lines', 'nonsense', 0, 99, null]), ['text', 'numbers', 'lines']);
  assert.deepEqual(storedGroups(undefined), []);
});

test('the mode of a saved record: older ones are drawings, wrong values are dropped', () => {
  const image = { name: 'a.png', sha256: 'x', size: /** @type {[number, number]} */ ([1, 1]) }, maker = /** @type {any} */ ({});
  assert.equal('view' in settingsRecord('lineart', image, {}, maker), false);
  assert.deepEqual(readView(settingsRecord('lineart', image, {}, maker, { mode: 'analysis', study: 'card' }).view), { mode: 'analysis', study: 'card' });
  for (const old of [undefined, null, 'x', { mode: 'nope', study: 7 }]) assert.deepEqual(readView(old), { mode: 'lineart', study: 'card' });
});

test('palettes: the same one from the backend and in this browser is listed once, different ones are told apart', async () => {
  const pens = [{ code: 'A', hex: '101010', name: 'ink' }, { code: 'B', hex: 'f0f0f0' }], ids = (/** @type {string} */ chosen) => palettes.all(chosen).map((p) => p.id);
  let answer = /** @type {any[]} */ ([]);
  const palettes = createPalettes({ fetch: async () => ({ palettes: answer, errors: [] }), onError: () => {} });
  assert.equal(palettes.load(JSON.stringify({ name: 'Twin', colors: pens })).id, 'file:Twin'); // before the backend has answered
  palettes.setMissing('file:Twin', ['B']);
  assert.ok(ids('').includes('file:Twin'));

  answer = [{ id: 'twin', name: 'Twin', colors: [{ ...pens[1], hex: 'F0F0F0' }, pens[0]] }]; // another order and case
  await palettes.refresh();
  const twins = (/** @type {string} */ chosen) => ids(chosen).filter((id) => /twin/i.test(id));
  assert.deepEqual([twins(''), twins('twin'), twins('file:Twin')], [['twin'], ['twin'], ['file:Twin']]); // the chosen one stays chosen
  assert.deepEqual(palettes.pens('twin').map((c) => c.code), ['A']); // with the ticks of the copy
  palettes.setMissing('twin', []);
  assert.equal(palettes.pens('file:Twin').length, 2);
  assert.equal(palettes.load(JSON.stringify({ name: 'Twin', colors: pens })).id, 'twin'); // not kept again

  palettes.load(JSON.stringify({ name: 'Twin', colors: [pens[0]] })); // the same name, but other pens
  assert.deepEqual(twins(''), ['twin', 'file:Twin']);
  const html = paletteOptions(palettes.all(''), 'gone');
  assert.match(html, /label="Pens"><option value="twin">Twin<.*label="Pens kept in this browser">.*<option value="file:Twin">Twin \(in this browser\)</);
  assert.match(html, /<option value="gone">gone \(not here\)</);
});

test('the picture after a change in Shading: the shown one if the setting changes it', () => {
  const at = (shown, view = 'result', shade = 'tones') => ({ shown, view, shade });
  const go = (name, now, more = {}) => { const { shown, view, shade } = shadingAfterChange(name, { ...DEFAULTS, ...PAGE_DEFAULTS, ...more }, now); return [shown, shown === 'shading' ? shade : view].join(' '); };
  assert.equal(go('tones', at('result')), 'shading tones');
  assert.equal(go('light', at('shading')), 'shading light');
  const light = at('shading', 'result', 'light');
  assert.equal(go('tones', light, { tones_as_colors: true }), 'shading light'); // they lie below it
  assert.equal(go('tones_as_colors', light, { tones_as_colors: true }), 'shading light');
  assert.equal(go('tones_as_colors', light), 'shading light'); // switched off, that shows there as well
  assert.deepEqual([tonesShow(DEFAULTS, 'tones'), tonesShow(DEFAULTS, 'light'), tonesShow({ ...DEFAULTS, tones_as_colors: true }, 'light'), tonesShow({ ...DEFAULTS, tones_as_colors: true, light_look: 'hints' }, 'light')], [true, false, true, false]);
  assert.equal(go('tones', at('result', 'colors'), { tones_as_colors: true }), 'result colors');
  assert.equal(go('tones', at('result'), { tones_as_colors: true }), 'shading tones'); // the drawing alone has no colours
  assert.equal(go('light_look', at('result', 'colors'), { light_on_colors: true }), 'result colors');
  assert.equal(go('light', at('numbers'), { numbers: true, light_on_numbers: true }), 'numbers result');
  assert.equal(go('light_look', at('numbers'), { numbers: true, light_on_numbers: true }), 'shading light'); // always hints there
  assert.equal(go('light_on_colors', at('card')), 'result colors');
  assert.equal(go('light_on_numbers', at('card'), { numbers: true }), 'numbers result');
  assert.deepEqual([go('tones_as_colors', at('lines')), go('tones_as_colors', at('numbers'), { numbers: true })], ['result colors', 'numbers result']);
});

test('the last position of the slider of the tones is a value of its own', () => {
  const f = /** @type {any} */ (FIELDS.find((x) => x.name === 'tones'));
  assert.deepEqual([toSlider(f, 0), toSlider(f, 5), fromSlider(f, 9), fromSlider(f, 5)], [9, 5, 0, 5]);
  assert.deepEqual([valueText(f, 0), valueText(f, 5)], ['smooth', '5']);
  assert.deepEqual([0, 1, 9, 6].map((tones) => fromStored({ tones }).tones), [0, 4, 4, 6]);
});

test('the tones of the two modes: copied when asked for, and undo goes to the mode of the change', () => {
  const s = { ...DEFAULTS, study_tones: 6, study_tone_from: 'red' };
  assert.deepEqual([otherTones(DEFAULTS), otherTones(s)], [{}, { tones: 6, tone_from: 'red' }]);
  assert.equal(modeOfChange(DEFAULTS, s), 'analysis');
  assert.equal(modeOfChange(DEFAULTS, { ...DEFAULTS, tones: 6 }), 'lineart');
  for (const both of [{}, { window: 'art' }, { text_fill: 0 }, { tones: 6, study_tones: 6 }]) assert.equal(modeOfChange(DEFAULTS, { ...DEFAULTS, ...both }), null);
});

test('versions of a picture: only what it depends on makes another one', () => {
  const o = { colors: 8, tones: 6, tone_from: 'red', study_tones: 3, light: 80, light_look: 'hints' };
  assert.deepEqual(optionsOf('result', o), { colors: 8 }); // as kept before 0.25
  assert.deepEqual(optionsOf('study_tones', o), { colors: 8, study_tones: 3 });
  const composed = { colors: 5, window: 'art', marks: [1], study_tones: 3, study_planes: 5, study_plane_area: 1, study_shape_area: 3, study_lines: 4, study_line_smooth: 10 };
  assert.deepEqual(Object.keys(optionsOf('study_planes', composed)), ['window', 'marks', 'study_planes', 'study_plane_area']);
  assert.deepEqual(Object.keys(optionsOf('study_shapes', composed)), ['window', 'marks', 'study_planes', 'study_plane_area', 'study_shape_area']);
  assert.deepEqual(Object.keys(optionsOf('study_lines', composed)), ['window', 'marks', 'study_planes', 'study_plane_area', 'study_lines', 'study_line_smooth']);
  assert.deepEqual(Object.keys(optionsOf('result', composed)), ['colors', 'window', 'marks']);
  assert.deepEqual(optionsOf('layout', { ...o, window: 'art', study_names: false }), { window: 'art', study_names: false });
  assert.equal(optionsOf('result', { study_names: false, study_hidden: ['art'] }).study_hidden, undefined);
  assert.deepEqual(fromStored({ study_hidden: ['stamp', 'card', 'art', 3] }).study_hidden, ['art', 'stamp']); // known kinds, in their order
  assert.deepEqual(toOptions({ ...DEFAULTS, study_hidden: ['art'] }), { study_hidden: ['art'] });
  assert.deepEqual([studyOfChange(DEFAULTS, { ...DEFAULTS, study_hidden: ['art'] }), modeOfChange(DEFAULTS, { ...DEFAULTS, study_hidden: ['art'] })], ['layout', 'analysis']);
  assert.deepEqual([settingIcon('range', 3), settingIcon('check', true), settingIcon('check', false), settingIcon('select', 'x')], ['setting', 'on', 'off', 'choice']);
  assert.deepEqual(areasOf('<svg viewBox="0 0 100 140"><rect id="card" x="0.0" y="0.0" width="100.0" height="140.0" fill="#e4dfd3"/>\n<rect id="art" x="10.0" y="20.5" width="80.0" height="50.0" fill="#2a8049"/>'),
    { size: [100, 140], rects: [{ x: 0, y: 0, w: 100, h: 140, color: '#e4dfd3' }, { x: 10, y: 20.5, w: 80, h: 50, color: '#2a8049' }] });
  assert.deepEqual([studyOfChange(DEFAULTS, { ...DEFAULTS, study_names: false }), studyOfChange(DEFAULTS, { ...DEFAULTS, study_tones: 3 }), studyOfChange(DEFAULTS, { ...DEFAULTS, tones: 3 })], ['layout', 'tones', '']);
  assert.deepEqual(optionsOf('tones', o), { colors: 8, tones: 6, tone_from: 'red' });
  assert.deepEqual(optionsOf('colors', o), { colors: 8 });
  assert.deepEqual(optionsOf('colors', { ...o, light_on_colors: true, tones_as_colors: true }), { colors: 8, tones: 6, tone_from: 'red', light: 80, light_look: 'hints', light_on_colors: true, tones_as_colors: true });
  assert.deepEqual(optionsOf('numbers', { ...o, light_on_numbers: true }), { colors: 8, light: 80, light_on_numbers: true });
});

test('picked colours: the sampled area, and what a record brings back', () => {
  for (const w of [245, 750, 3000]) {
    assert.equal(areaPx(0, w), 1);
    assert.ok(Math.abs(areaPx(AREAS.max, w) - w / 4) <= 2);
    const all = Array.from({ length: AREAS.max + 1 }, (_, i) => areaPx(i, w));
    assert.ok(all.every((d, i) => d % 2 === 1 && (!i || d >= all[i - 1])));
    assert.equal(areaPx(areaPosition(all[AREAS.start], w), w), all[AREAS.start]);
  }
  const pick = { x: 0.5, y: 0.25, d: 9, of: '', rgb: [200, 30, 30], parts: null };
  assert.deepEqual(readPicks({ picks: viewOfPicks([pick, { ...pick, of: 'tones' }]) }), [pick, { ...pick, of: 'tones' }]);
  const saved = { x: 0.5, y: 0.25, d: 9, hex: '#c81e1e' };
  assert.deepEqual(readPicks({ picks: [null, { ...saved, x: 2 }, { ...saved, d: 0 }, { ...saved, hex: 'red' }, { ...saved, hex: '<b>' }, { ...saved, of: 'nonsense' }] }), [pick]);
  assert.deepEqual([readPicks(null), readPicks({ picks: 'x' }), readPicks({})], [[], [], []]);
  assert.equal(readPicks({ picks: Array(500).fill(saved) }).length, 99);
  assert.equal(speckShare(SPECKS.start), SPECK);
});

test('picked colours: for a file, with the closest pen if one is compared with', () => {
  const pick = { x: 0.5, y: 0.25, d: 9, of: '', rgb: [200, 30, 30], parts: [{ rgb: [255, 0, 0], share: 0.6 }, { rgb: [0, 0, 0], share: 0.4 }] };
  const [plain] = colorsForFile([pick], null, [200, 100]);
  assert.deepEqual([plain.number, plain.hex, plain.name, plain.at, plain.area, plain.closest, plain.mixed?.length], [1, '#c81e1e', 'red', [100, 25], 9, undefined, 2]);
  const [c] = colorsForFile([pick], { name: 'Mine', pens: [{ code: 'B', hex: '0000ff' }, { code: 'R', hex: 'c81e1e', name: 'Scarlet' }] }, [200, 100]);
  assert.deepEqual(c.closest, { from: 'Mine', code: 'R', name: 'Scarlet', hex: '#c81e1e', match: 100 });
  assert.equal(colorsForFile([pick], { name: 'None ticked', pens: [] }, [200, 100])[0].closest, undefined);
});

test('diagrams: one value per bar, the chosen colour is marked, a grey not in the hues', () => {
  const data = new Uint8ClampedArray(400).fill(255), h = histograms(countColors({ data, width: 10, height: 10 }));
  const none = { chosen: null, others: [] }, red = { chosen: [200, 30, 30], others: [[30, 60, 200], [128, 128, 128]] };
  assert.equal(brightnessChart(h, none).match(/data-tip/g)?.length, 50);
  assert.match(brightnessChart(h, none), /light <tspan class="chart__value">100 %/);
  assert.equal(channelsChart(h, none).match(/data-tip/g)?.length, 64);
  assert.equal(hueRing(h, none).match(/data-tip/g)?.length, 24);
  assert.deepEqual([none, red].map((m) => (brightnessChart(h, m) + hueRing(h, m)).match(/class="chart__(mark|dot)/g)?.length || 0), [0, 5]);
  for (const svg of [brightnessChart(h, red), channelsChart(h, red), hueRing(h, red)]) assert.doesNotMatch(svg, /NaN|undefined|Infinity/);
  assert.deepEqual([0, 0.0123, 0.0994, 0.0996, 1].map(percent), ['0.0 %', '1.2 %', '9.9 %', '10 %', '100 %']);
});
