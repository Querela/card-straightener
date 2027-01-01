// What the library page says and draws (src/web/library/texts.js, rows.js), without a browser.
import test from 'node:test';
import assert from 'node:assert/strict';

import { lineOf, projectsOf } from '../../src/web/lib/library.js';
import { rowsHTML } from '../../src/web/library/rows.js';
import { when } from '../../src/web/lib/library.js';
import { facts, label, madeOf, size } from '../../src/web/library/texts.js';

const NOW = new Date(2026, 11, 28, 15, 0);
const at = (/** @type {number} */ day, /** @type {number} */ h) => new Date(2026, 11, day, h, 5).toISOString();
/** @param {string} id @param {any} [more] */
const item = (id, more = {}) => ({ id, name: `${id}.png`, type: 'image/png', size: 1e6, width: 630, height: 880, added: at(28, 9), project: id, parent: null, ...more });
/** @param {any[]} items @param {any} [notes] */
const html = (items, notes = {}) => rowsHTML(projectsOf(items, (id) => notes[id] || {}), { thumb: (id) => `blob:${id}`, annotations: (id) => notes[id] || {}, now: NOW });

test('when: today and yesterday by the calendar, else the date', () => {
  assert.equal(when(at(28, 9), NOW), 'today 9:05');
  assert.equal(when(at(27, 23), NOW), 'yesterday 23:05');
  assert.equal(when(at(26, 16), NOW), '26 Dec 2026');
});

test('size: kB, MB, GB', () => {
  assert.deepEqual([4200, 1.4e6, 31.2e6, 1.24e9, 12e9].map(size), ['4 kB', '1.4 MB', '31 MB', '1.2 GB', '12 GB']);
});

test('label and facts: a card gets its number only if the photo has several', () => {
  const card = (/** @type {string} */ id, /** @type {number} */ n) => item(id, { project: 'photo', parent: 'photo', made: { app: 'picker', time: '', key: '', card: n } });
  const [one] = projectsOf([item('photo', { note: 'mine\nmore' }), card('a', 1)], () => ({}));
  assert.deepEqual(one.items.map((i) => label(i, one)), ['original', 'straight']);
  assert.equal(facts(one, NOW), '630 × 880 px · changed today 9:05 · mine');
  const [two] = projectsOf([item('photo'), card('a', 1), card('b', 2)], () => ({}));
  assert.deepEqual(two.items.map((i) => label(i, two)), ['original', 'card 1', 'card 2']);
  assert.match(facts(two, NOW), /^2 cards · /);
  assert.equal(label(item('x', { made: { app: 'bleed', label: '3 mm bleed' } }), one), '3 mm bleed');
});

test('rows: groups in order, empty ones left out, names escaped, the apps on an annotated picture', () => {
  const out = html([item('a', { name: '<b>.png' }), item('b')], { b: { picker: { points: 8, savedAt: '' } } });
  assert.ok(out.indexOf('New · 1') >= 0 && out.indexOf('New · 1') < out.indexOf('In progress · 1'));
  assert.ok(!out.includes('Finished'));
  assert.ok(out.includes('&lt;b&gt;.png') && !out.includes('<b>.png'));
  assert.match(out, /title="Corner picker: 8 points"/);
});

test('rows: versions of a card are a stack with the newest in front; one that something was made from stays', () => {
  const made = (/** @type {string} */ id, /** @type {number} */ at) => item(id, { added: `2026-12-28T0${at}:00:00Z`, project: 'photo', parent: 'photo', made: { app: 'picker', time: '', key: id, card: 1 } });
  const items = [item('photo', { added: '2026-12-28T00:00:00Z' }), made('v1', 1), made('v2', 2), made('v3', 3)];
  const shown = (/** @type {any[]} */ all, open = new Set()) => [...rowsHTML(projectsOf(all, () => ({})), { thumb: (id) => id, annotations: () => ({}), open }).matchAll(/data-action="choose" data-value="(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual(shown(items), ['photo', 'v3']);
  assert.deepEqual(shown(items, new Set(['v1'])), ['photo', 'v3', 'v2', 'v1']);
  const lines = item('lines', { added: '2026-12-28T04:00:00Z', project: 'photo', parent: 'v1', made: { app: 'lineart', time: '', key: '' } });
  assert.deepEqual(shown([...items, lines]), ['photo', 'v3', 'v1', 'lines']);
  assert.match(html(items), /version 3 · newest[^]*\+ 2 earlier versions/);
});

test('rows: a folded project shows only its original, with what was made from it in words', () => {
  const made = (/** @type {string} */ id, /** @type {string} */ app, /** @type {any} */ more = {}) => item(id, { project: 'photo', parent: 'photo', made: { app, time: '', key: id, ...more } });
  const items = [item('photo'), made('a', 'picker', { card: 1 }), made('b', 'picker', { card: 1 }), made('c', 'picker', { card: 2 }), made('l1', 'lineart'), made('l2', 'lineart'), made('w', 'bleed'), item('alone')];
  const all = projectsOf(items, () => ({})), photo = all.find((p) => p.id === 'photo');
  assert.deepEqual(photo && madeOf(photo).map((m) => m.text), ['2 cards, 3 versions', 'bleed', '2 × line art']);
  const out = rowsHTML(all, { thumb: (id) => id, annotations: () => ({}), folded: () => true, now: NOW });
  assert.deepEqual([...out.matchAll(/data-action="choose" data-value="(\w+)"/g)].map((m) => m[1]).sort(), ['alone', 'photo']);
  assert.equal(out.match(/data-action="fold"/g)?.length, 1); // nothing to unfold where nothing was made
  assert.match(out, /picture__frame--stack-4/);
});

test('rows: without their original, each workflow is one of its own, and versions stay a stack', () => {
  const made = (/** @type {string} */ id, /** @type {number} */ card, /** @type {string} */ time) => item(id, { added: `2026-12-28T0${time}:00:00Z`, project: 'gone', origin: 'gone', made: { app: 'picker', time: '', key: id, card } });
  const out = html([made('a1', 1, '1'), made('a2', 1, '2'), made('b', 2, '3')]);
  assert.deepEqual([...out.matchAll(/data-action="choose" data-value="(\w+)"/g)].map((m) => m[1]), ['a2', 'b']);
  assert.equal(out.match(/project__divider/g)?.length, 1);
});

test('lineOf: the way from the original, and what was made from the picture', () => {
  const items = [item('photo'), item('a', { parent: 'photo' }), item('b', { parent: 'photo' }), item('a1', { parent: 'a' }), item('a2', { parent: 'a' }), item('a11', { parent: 'a1' })];
  const line = (/** @type {string} */ id) => [...lineOf(items, id)].sort().join(' ');
  assert.deepEqual(['photo', 'a', 'a1', 'a2', 'b'].map(line), ['a a1 a11 a2 b photo', 'a a1 a11 a2 photo', 'a a1 a11 photo', 'a a2 photo', 'b photo']);
});

test('rows: tags of the project, those of a picture below it, both on a folded project, and names are only text', () => {
  const all = projectsOf([item('a', { tags: ['<i>'] }), item('b', { project: 'a', parent: 'a', tags: ['<i>'], ownTags: ['fire'], made: { app: 'picker', time: '', key: '' } })], () => ({}));
  const from = { thumb: (/** @type {string} */ id) => id, annotations: () => ({}), now: NOW }, out = rowsHTML(all, from);
  assert.ok(out.includes('&lt;i&gt;') && !out.includes('<i>'));
  assert.match(out, /<span class="tags tags--picture"><span class="tag"[^>]*>fire<\/span><\/span><\/button>/);
  assert.equal([...out.matchAll(/data-action="tag-filter"/g)].length, 1);
  const folded = rowsHTML(all, { ...from, folded: () => true, filtered: new Set(['fire']) });
  assert.equal([...folded.matchAll(/data-action="tag-filter"/g)].length, 2);
  assert.match(folded, /class="tag tag--on"[^>]*data-value="fire" aria-pressed="true"/);
  assert.ok(!folded.includes('tags--picture'));
});

test('rows: a small project has at most six tags and the number of the others', () => {
  const out = html([item('a', { tags: [...'abcdefgh'] })]);
  assert.equal([...out.matchAll(/data-action="tag-filter"/g)].length, 6);
  assert.match(out, /data-action="details" data-value="a"[^>]*>\+2</);
});
