// Tests for src/web/lineart/settings.js: node --test tests/web/ (or npm test)
import test from 'node:test';
import assert from 'node:assert/strict';

import { createWheelReader } from '../../src/web/lib/wheel.js';
import { createPalettes, legendNotes, paletteHTML, parsePalette } from '../../src/web/lineart/palettes.js';
import { createHistory } from '../../src/web/lib/history.js';
import { DEFAULTS, defaultOf, FIELDS, fromRecord, fromStored, keptWindow, presetOf, PAGE_DEFAULTS, PRESETS, stepAfterChange, STEPS, toOptions, toRecord, toStored, valueText, withPreset } from '../../src/web/lineart/settings.js';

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
    assert.ok(defaultOf(f.name) !== undefined && (f.step === 0 || STEPS.some((s) => s.n === f.step)), f.name);
    if (f.kind !== 'range') continue;
    for (const v of [defaultOf(f.name), ...Object.values(PRESETS).map((p) => p[f.name])]) {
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
  assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7].map((s) => stepAfterChange(s, 7, false)), [6, 7, 7, 3, 7, 5, 6, 7]); // colour by numbers: from the flat colours only
  assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7].map((s) => stepAfterChange(s, 7, false, true)), [7, 7, 7, 7, 7, 7, 6, 7]); // unless colours join within the lines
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
  for (const f of FIELDS) s[f.name] = f.kind === 'check' ? !defaultOf(f.name) : f.kind === 'select' ? Object.values(f.values || {}).find((v) => v !== defaultOf(f.name)) : defaultOf(f.name) === f.max ? f.min : f.max;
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
