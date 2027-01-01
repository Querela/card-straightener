// The model of the card info page and the places of its labels (src/web/info/)
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import '../../src/web/info/icons.js';
import '../../src/web/picker/icons.js';
import {
  applyEdits, dragBox, editedEntries, editedOf, keepEdits, keptEdits, missing, originals, savedEdits, startBox, usableEdits, withEdit, without,
} from '../../src/web/info/edits.js';
import { atBoxes, beside, spread } from '../../src/web/info/labels.js';
import { entries, GROUPS, LABELS, labelText, notFound, shownOf, toggleGroup, toggleOne, withBox } from '../../src/web/info/values.js';
import { menuIcon } from '../../src/web/ui/icons.js';

const NONE = { bar: null, kind: null, type: null, stage: null, rule: null, trainer: null, leader: null, team: null, badge: null, edition: null, delta: null, rarity: null };
const icon = (name, box, similarity = 0.8) => ({ name, similarity, box });
const RECORD = {
  layout: { kind: 'art window', similarity: 0.6, window: [0.1, 0.1, 0.9, 0.5] },
  border: { kind: 'yellow', similarity: 0.95, width: 0.04, closed: true, color: '#ffdd44' },
  icons: { ...NONE, type: icon('Fire', [0.88, 0.04, 0.94, 0.09]), rule: icon('ex', [0.3, 0.9, 0.9, 0.95]) },
  stamps: [icon('Pikachu', [0.6, 0.4, 0.8, 0.5]), icon('Lost Origin', [0.2, 0.4, 0.3, 0.5])],
  warnings: [], era: 'sv', category: 'Pokemon',
  fields: { copyright: [0.1, 0.97, 0.5, 0.99], stage: [0.03, 0.04, 0.17, 0.08], name: [0.2, 0.04, 0.5, 0.09], 'something new': [0, 0, 0.1, 0.1] },
};
const EMPTY = { layout: null, border: null, icons: NONE, stamps: [], warnings: [], era: null, category: null, fields: {} };

test('card info: every part of the record becomes an entry, texts from top to bottom', () => {
  const list = entries(RECORD, 0.72);
  assert.deepEqual(list.map((e) => e.id), ['era', 'category', 'layout', 'border', 'rule', 'type', 'stage', 'stamp', 'stamp', 'text:name', 'text:copyright', 'text:something new']);
  const by = Object.fromEntries(list.map((e) => [e.id, e]));
  assert.equal(by.era.value, 'Scarlet & Violet, Mega Evolution');
  assert.equal(by.category.value, 'Pokémon');
  assert.equal(by.layout.value, '80 × 40 % of the card');
  assert.deepEqual(by.border.box.map((v) => Math.round(v * 1e4) / 1e4), [0.04, 0.0288, 0.96, 0.9712]); // as wide at the top as at the sides
  assert.deepEqual([by.stage.value, by.stage.box], [null, RECORD.fields.stage]); // the place is known, the stage is not
  assert.deepEqual(labelText(by.stage), { name: 'Stage', value: 'unknown' });
  assert.equal(entries({ ...RECORD, fields: { set: [0, 0, 0.1, 0.1], regulation: [0.1, 0, 0.2, 0.1] } }, 0.72).filter((e) => e.group === 'texts').map((e) => e.label).join(), 'Regulation mark,Set');
  assert.deepEqual(notFound(RECORD, 'structure'), []);
  assert.deepEqual(notFound(RECORD, 'texts'), []);
  assert.deepEqual(notFound(RECORD, 'icons'), ['team', 'badge', 'trainer', 'gym leader', 'edition', 'species mark', 'rarity']);
});

test('card info: an unknown card has unknown values and no boxes', () => {
  const list = entries(EMPTY, 0.7);
  assert.deepEqual(list.map((e) => [e.id, e.value, e.box]), ['era', 'category', 'layout', 'border', 'type', 'stage'].map((id) => [id, null, null]));
  assert.ok(notFound(EMPTY, 'icons').includes('stamp'));
  assert.deepEqual(entries({ ...EMPTY, category: 'Trainer' }, 0.7).map((e) => e.id), ['era', 'category', 'layout', 'border']); // no type, no stage
});

test('card info: the bar and the rule box are the structure', () => {
  const trainer = { ...EMPTY, category: 'Trainer', icons: { ...NONE, bar: icon('Trainer', [0.03, 0.02, 0.97, 0.07]), kind: icon('Item', [0.8, 0.17, 0.92, 0.2]) }, fields: { rule: [0.3, 0.86, 0.95, 0.96], name: [0.1, 0.08, 0.5, 0.12] } };
  const list = entries(trainer, 0.72);
  assert.deepEqual(list.filter((e) => e.group === 'structure').map((e) => [e.id, e.label, e.value]), [['bar', 'Title bar', 'Trainer'], ['kind', 'Kind', 'Item'], ['text:rule', 'Rule', '']]);
  assert.deepEqual(notFound(trainer, 'structure'), []);
  assert.deepEqual(notFound({ ...EMPTY, category: 'Energy' }, 'structure'), ['title bar', 'rule mark']);
  assert.deepEqual(notFound({ ...EMPTY, category: 'Pokemon' }, 'structure'), ['rule mark']); // Pokémon have no bar
  assert.deepEqual(missing(entries(EMPTY, 0.72)).filter((m) => m.group === 'structure').map((m) => m.key), ['bar', 'kind', 'rule', 'text:rule']);
});

test('card info: full art has a layout but no window', () => {
  const [, , layout] = entries({ ...RECORD, layout: { kind: 'full art', similarity: 0.7, window: null } }, 0.7);
  assert.deepEqual([layout.label, layout.value, layout.box], ['Layout', 'Full art', null]);
});

test('card info: eyes of single entries and of groups', () => {
  const list = entries(RECORD, 0.7);
  assert.deepEqual(withBox(list, 'icons'), ['type', 'stage', 'stamp']); // both stamps share an eye
  let hidden = toggleOne(new Set(), 'type');
  assert.equal(shownOf(list, 'icons', hidden), 'some');
  hidden = toggleGroup(list, 'icons', hidden); // some are hidden: show all
  assert.equal(shownOf(list, 'icons', hidden), 'all');
  hidden = toggleGroup(list, 'icons', new Set(['text:name', 'badge']));
  assert.equal(shownOf(list, 'icons', hidden), 'none');
  assert.ok(hidden.has('text:name') && hidden.has('badge')); // of other groups and cards: as before
  assert.equal(toggleOne(hidden, 'type').has('type'), false);
  assert.ok(hidden.has('type'), 'a new set each time');
});

test('labels: spread keeps the order and the distance, stays inside and near', () => {
  assert.deepEqual(spread([50, 200], 20, 10, 300), [50, 200]); // room enough: untouched
  assert.deepEqual(spread([100, 100], 20, 10, 300), [90, 110]); // moved apart alike
  for (const wanted of [[0, 1, 2, 3], [290, 295, 300], [10, 100, 101, 102, 103, 299], []]) {
    const got = spread(wanted, 20, 10, 300);
    assert.equal(got.length, wanted.length);
    got.forEach((y, i) => { assert.ok(y >= 10 - 1e-9 && y <= 300 + 1e-9, `${wanted}: ${got}`); if (i) assert.ok(y - got[i - 1] >= 20 - 1e-9, `${wanted}: ${got}`); });
  }
});

test('labels: beside the card on the side of the box, on the stage when zoomed in', () => {
  const card = { x: 300, y: 50, w: 400, h: 560 }, stage = { w: 1000, h: 660 };
  const items = [{ box: { x: 310, y: 60, w: 40, h: 20 }, w: 80 }, { box: { x: 640, y: 60, w: 40, h: 20 }, w: 80 }, { box: { x: 320, y: 300, w: 360, h: 100 }, w: 80 }];
  const [a, b, c] = beside(items, card, stage, 24);
  assert.ok(a.x + a.w < card.x && b.x > card.x + card.w && c.x + c.w < card.x);
  assert.deepEqual(a.line, [a.x + a.w, a.y + 12, 310, 70]);
  const zoomed = beside(items, { x: -500, y: -400, w: 2000, h: 2800 }, stage, 24);
  for (const l of zoomed) assert.ok(l.x >= 0 && l.x + l.w <= stage.w && l.y >= 0 && l.y + l.h <= stage.h);
});

test('labels: at the boxes they do not cover each other while there is room', () => {
  const items = [0, 1, 2].map((i) => ({ box: { x: 20, y: 100 + 20 * i, w: 60, h: 18 }, w: 50 }));
  const got = atBoxes(items, { w: 390, h: 600 }, 17);
  for (const [i, a] of got.entries()) for (const b of got.slice(i + 1)) assert.ok(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
});

test('card info: every menu entry has its own icon', () => {
  for (const [menu, options] of [['places', GROUPS], ['labels', LABELS], ['save', [{ value: 'art' }, { value: 'values' }]]]) {
    const icons = options.map((o) => menuIcon(menu, o.value));
    for (const i of icons) assert.match(i, /^<svg/);
    assert.equal(new Set(icons).size, icons.length, menu);
  }
  assert.equal(menuIcon('save', 'values'), menuIcon('export', 'json'), 'JSON looks the same in all apps');
});

const near = (got, want) => got.forEach((v, i) => assert.ok(Math.abs(v - want[i]) < 1e-4, `${got} instead of ${want}`));
const RATIO = 0.72, FROM = originals(RECORD, RATIO);
const by = (edits, record = RECORD) => Object.fromEntries(editedEntries(record, edits, RATIO).map((e) => [e.key, e]));

test('edits: a corrected box is in the entries and in the record, the recognised one stays known', () => {
  const box = [0.12, 0.1, 0.9, 0.5], edits = withEdit({}, FROM, 'layout', box), before = JSON.stringify(RECORD);
  const { layout, border } = by(edits);
  assert.deepEqual([layout.box, layout.edited, layout.original, layout.value], [box, true, RECORD.layout.window, '78 × 40 % of the card']);
  assert.equal(border.edited, undefined);
  assert.deepEqual(applyEdits(RECORD, edits).layout, { ...RECORD.layout, window: box });
  assert.equal(JSON.stringify(RECORD), before);
  assert.deepEqual(editedOf(edits, FROM), { layout: { from: RECORD.layout.window, to: box } });
  assert.deepEqual(applyEdits(RECORD, {}), RECORD);
  assert.deepEqual(withEdit(edits, FROM, 'layout', RECORD.layout.window), {}); // put back by hand
  assert.deepEqual(without({ ...edits, border: null }, 'layout'), { border: null });
});

test('edits: every kind of entry goes to its place in the record', () => {
  const box = [0.2, 0.2, 0.4, 0.3];
  const out = applyEdits(RECORD, { type: box, stage: box, 'text:name': box, 'stamp:2': box, border: [0.05, 0.036, 0.95, 0.964], badge: box, 'text:lore': box });
  assert.deepEqual([out.icons.type.name, out.icons.type.box, out.icons.stage, out.fields.stage, out.fields.name, out.fields.lore], ['Fire', box, null, box, box, box]);
  assert.deepEqual(out.stamps.map((s) => s.box), [RECORD.stamps[0].box, box]);
  assert.deepEqual([out.border.kind, out.border.width], ['yellow', 0.05]);
  assert.deepEqual(out.icons.badge, { name: null, similarity: null, box });
});

test('edits: a removed box stays in the list and leaves the record; the other stamp keeps its key', () => {
  const edits = { stamp: null, layout: null, stage: null }, list = by(edits), out = applyEdits(RECORD, edits);
  assert.deepEqual([list.stamp.box, list.stamp.removed, list.stamp.original, list.stamp.value], [null, true, RECORD.stamps[0].box, 'Pikachu']);
  assert.equal(list['stamp:2'].value, 'Lost Origin');
  assert.deepEqual(out.stamps, [RECORD.stamps[1]]);
  assert.deepEqual([out.layout.window, 'stage' in out.fields], [null, false]);
  assert.deepEqual(editedOf(edits, FROM).stamp, { from: RECORD.stamps[0].box, to: null });
  assert.deepEqual(withEdit({ badge: [0, 0, 1, 1] }, FROM, 'badge', null), {}); // was added by hand: just gone
});

test('edits: what is missing can be added, also on an unknown card and on full art', () => {
  const keys = missing(editedEntries(RECORD, {}, RATIO)).map((m) => m.key);
  assert.ok(['badge', 'stamp:3', 'text:hp'].every((k) => keys.includes(k)) && !['layout', 'type', 'stage', 'text:name', 'stamp'].some((k) => keys.includes(k)), String(keys));
  const none = originals(EMPTY, RATIO), all = missing(editedEntries(EMPTY, {}, RATIO));
  /** @type {any} */ let edits = {};
  for (const { key } of all) edits = withEdit(edits, none, key, startBox(key, [0, 0, 1, 1], RATIO));
  assert.equal(Object.keys(edits).length, all.length);
  const list = editedEntries(EMPTY, edits, RATIO);
  assert.ok(all.every(({ key }) => list.some((e) => e.key === key && e.box && e.edited && e.original === null)));
  assert.deepEqual(missing(list).map((m) => m.key), ['stamp:2']);
  assert.equal(by(edits, EMPTY).border.value, null);
  const kept = by({ 'stamp:4': [0, 0, 0.1, 0.1] }); // the one added before it is gone again
  assert.ok(kept['stamp:4'] && !kept['stamp:3']);
  const full = { ...RECORD, layout: { kind: 'full art', similarity: 0.7, window: null } };
  assert.deepEqual(applyEdits(full, { layout: [0, 0, 1, 0.5] }).layout, { kind: 'full art', similarity: 0.7, window: [0, 0, 1, 0.5] });
});

test('edits: a new box is in the middle of what is seen, inside the card', () => {
  near(startBox('badge', [0.4, 0.4, 0.6, 0.6], RATIO), [0.44, 0.475, 0.56, 0.525]);
  for (const key of ['layout', 'text:name', 'stamp']) for (const seen of [[-3, -3, -2, -2], [0.9, 0.9, 1.4, 1.4]]) assert.ok(startBox(key, seen, RATIO).every((v) => v >= 0 && v <= 1), key);
});

test('edits: dragging, with Shift and Ctrl', () => {
  const box = [0.2, 0.2, 0.6, 0.4], all = { x: 0, y: 0 }, left = { x: -1, y: 0 }, corner = { x: 1, y: 1 };
  const drag = (part, dx, dy, how) => dragBox(box, part, dx, dy, RATIO, how);
  near(drag(all, 0.1, 0.05), [0.3, 0.25, 0.7, 0.45]);
  near(drag(all, 0.1, 0.05, { lock: true }), [0.3, 0.2, 0.7, 0.4]);
  near(drag(all, 0.1, 0.08, { lock: true }), [0.2, 0.28, 0.6, 0.48]); // further in px, as a card is higher than wide
  near(drag(all, 0.9, -0.9), [0.6, 0, 1, 0.2]); // keeps its size at the edge
  near(drag(left, 0.1, 0.3), [0.3, 0.2, 0.6, 0.4]);
  near(drag(left, 0.1, 0.3, { lock: true }), [0.3, 0.2, 0.6, 0.4]); // Shift changes nothing at a side
  near(drag(left, 0.1, 0, { mirror: true }), [0.3, 0.2, 0.5, 0.4]);
  near(drag(left, -0.5, 0, { mirror: true }), [0, 0.2, 0.8, 0.4]); // both stop at the first edge
  near(drag(corner, 0.1, 0.05), [0.2, 0.2, 0.7, 0.45]);
  near(drag(corner, 0.1, 0.05, { lock: true }), [0.2, 0.2, 0.7, 0.4]);
  near(drag(corner, 0.1, 0.05, { mirror: true }), [0.1, 0.15, 0.7, 0.45]);
  near(drag(corner, 0.1, 0.05, { mirror: true, lock: true }), [0.1, 0.2, 0.7, 0.4]);
  near(drag(corner, -0.9, -0.9), [0.2, 0.2, 0.205, 0.205]); // does not turn over
  near(drag(corner, -0.9, -0.9, { mirror: true }), [0.3975, 0.2975, 0.4025, 0.3025]);
  const odd = [-0.01, 0.2, 0.001, 0.202];
  near(dragBox(odd, corner, 0, 0, RATIO), odd); // a strange box does not jump
});

test('edits: the border has one width, whatever is dragged', () => {
  const box = FROM.border, drag = (x, y, dx, dy, how) => dragBox(box, { x, y }, dx, dy, RATIO, { border: true, ...how });
  for (const got of [drag(-1, 0, 0.01, 0.3), drag(1, 0, -0.01, 0), drag(0, -1, 0, 0.0072), drag(1, 1, -0.01, -0.001), drag(-1, 0, 0.01, 0, { mirror: true, lock: true })]) near(got, [0.05, 0.036, 0.95, 0.964]);
  assert.ok(drag(-1, 0, 5, 0)[0] === 0.2 && drag(-1, 0, -5, 0)[0] > 0);
});

test('edits: kept for the next visit, the newest pictures only', () => {
  let store = keepEdits(null, 'a', { type: null });
  assert.deepEqual(keepEdits(store, 'a', {}), {});
  for (let i = 0; i < 510; i++) store = keepEdits(store, `p${i}`, { type: null });
  assert.ok(Object.keys(store).length === 500 && !('a' in store) && 'p509' in store);
  const box = [0.1, 0.1, 0.2, 0.2];
  assert.deepEqual(usableEdits({ type: box, layout: RECORD.layout.window, nonsense: box, rule: [1, 2], badge: null, 'text:hp': [0.2, 0, 0.1, 1], 'text:lore': box }, FROM), { type: box, 'text:lore': box });
  assert.deepEqual(usableEdits('x', FROM), {});
});

test('edits: kept test data becomes corrections again', () => {
  const box = [0.1, 0.1, 0.2, 0.2], all = Object.fromEntries(Object.entries(FROM).filter(([, b]) => b));
  assert.deepEqual(keptEdits(null, FROM), {});
  assert.deepEqual(keptEdits({ boxes: all, recognised: all }, FROM), {});
  const { type: _, stage: __, ...others } = all;
  // The type was recognised then and removed by hand; the stage is only recognised since.
  assert.deepEqual(keptEdits({ boxes: { ...others, 'text:name': box, 'text:hp': box }, recognised: { ...others, type: all.type } }, FROM), { type: null, 'text:name': box, 'text:hp': box });
});

test('edits: the boxes have the same names as in Python (boxes.py)', () => {
  for (const c of JSON.parse(readFileSync(new URL('../fixtures/info-boxes.json', import.meta.url), 'utf8'))) {
    const got = Object.fromEntries(Object.entries(originals(c.record, c.ratio)).filter(([, box]) => box));
    assert.deepEqual(Object.keys(got).sort(), Object.keys(c.boxes).sort(), c.name);
    for (const [key, box] of Object.entries(got)) near(box, c.boxes[key]);
  }
});

test('savedEdits: a saved JSON gives the corrections back, one of the test data as well', () => {
  const box = /** @type {[number, number, number, number]} */ ([0.1, 0.1, 0.2, 0.2]), edits = { type: box, layout: null };
  assert.deepEqual(savedEdits({ edited: editedOf(edits, FROM) }, FROM), edits);
  assert.deepEqual(savedEdits({ boxes: { type: box }, recognised: {} }, FROM), { type: box });
  assert.deepEqual(savedEdits({ layout: {} }, FROM), {});
});
