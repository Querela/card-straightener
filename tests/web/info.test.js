// The model of the card info page and the places of its labels (src/web/info/)
import test from 'node:test';
import assert from 'node:assert/strict';
import '../../src/web/info/icons.js';
import '../../src/web/picker/icons.js';
import { atBoxes, beside, spread } from '../../src/web/info/labels.js';
import { entries, GROUPS, LABELS, labelText, notFound, shownOf, toggleGroup, toggleOne, withBox } from '../../src/web/info/values.js';
import { menuIcon } from '../../src/web/ui/icons.js';

const NONE = { type: null, stage: null, rule: null, trainer: null, leader: null, team: null, badge: null, edition: null, delta: null };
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
  assert.deepEqual(list.map((e) => e.id), ['era', 'category', 'layout', 'border', 'type', 'stage', 'rule', 'stamp', 'stamp', 'text:name', 'text:copyright', 'text:something new']);
  const by = Object.fromEntries(list.map((e) => [e.id, e]));
  assert.equal(by.era.value, 'Scarlet & Violet, Mega Evolution');
  assert.equal(by.category.value, 'Pokémon');
  assert.equal(by.layout.value, '80 × 40 % of the card');
  assert.deepEqual(by.border.box.map((v) => Math.round(v * 1e4) / 1e4), [0.04, 0.0288, 0.96, 0.9712]); // as wide at the top as at the sides
  assert.deepEqual([by.stage.value, by.stage.box], [null, RECORD.fields.stage]); // the place is known, the stage is not
  assert.deepEqual(labelText(by.stage), { name: 'Stage', value: 'unknown' });
  assert.equal(entries({ ...RECORD, fields: { set: [0, 0, 0.1, 0.1], regulation: [0.1, 0, 0.2, 0.1] } }, 0.72).filter((e) => e.group === 'texts').map((e) => e.label).join(), 'Regulation mark,Set');
  assert.deepEqual(notFound(RECORD), ['team', 'badge', 'trainer', 'gym leader', 'edition', 'species mark']);
});

test('card info: an unknown card has unknown values and no boxes', () => {
  const list = entries(EMPTY, 0.7);
  assert.deepEqual(list.map((e) => [e.id, e.value, e.box]), ['era', 'category', 'layout', 'border', 'type', 'stage'].map((id) => [id, null, null]));
  assert.ok(notFound(EMPTY).includes('stamp'));
  assert.deepEqual(entries({ ...EMPTY, category: 'Trainer' }, 0.7).map((e) => e.id), ['era', 'category', 'layout', 'border']); // no type, no stage
});

test('card info: full art has a layout but no window', () => {
  const [, , layout] = entries({ ...RECORD, layout: { kind: 'full art', similarity: 0.7, window: null } }, 0.7);
  assert.deepEqual([layout.label, layout.value, layout.box], ['Layout', 'Full art', null]);
});

test('card info: eyes of single entries and of groups', () => {
  const list = entries(RECORD, 0.7);
  assert.deepEqual(withBox(list, 'icons'), ['type', 'stage', 'rule', 'stamp']); // both stamps share an eye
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
