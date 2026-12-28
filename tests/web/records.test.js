// Which app and which picture saved records belong to (src/web/lib/records.js). Reading them: picker.test.js.
import test from 'node:test';
import assert from 'node:assert/strict';

import { appOf, attachRecords, attachToLibrary, doubts, parseCornerFile, readRecords } from '../../src/web/lib/records.js';

const QUAD = [[0, 0], [63, 0], [63, 88], [0, 88]];
const A = { name: 'a.jpg', sha256: 'aa' }, B = { name: 'b.jpg', sha256: 'bb' };

test('appOf: boxes of a card for card info, points or a quad for the picker, else nothing', () => {
  assert.equal(appOf({ quad: QUAD }), 'picker');
  assert.equal(appOf({ points: { top: [[1, 2]] } }), 'picker');
  assert.equal(appOf({ layout: {} }), 'info');
  assert.equal(appOf({ quad: [[0, 0]] }), null);
  assert.equal(appOf({ anything: 1 }), null);
  assert.equal(appOf(null), null);
  assert.deepEqual([appOf({ app: 'bleed', settings: {} }), appOf({ app: 'lineart', settings: {} }), appOf({ app: 'other', settings: {} }), appOf({ app: 'bleed' })], ['bleed', 'lineart', null, null]);
});

test('attachRecords: by hash, also under another name, else by file name', () => {
  const lines = parseCornerFile([{ sha256: 'bb', name: 'a.jpg', quad: QUAD }, { path: 'examples/a.jpg', quad: QUAD }].map((r) => JSON.stringify(r)).join('\n'));
  const { attached, left } = attachRecords(lines, [A, B]);
  assert.equal(left.length, 0);
  assert.deepEqual(attached.get('bb')?.map((a) => a.match), ['sha256']);
  assert.deepEqual(attached.get('aa')?.map((a) => a.match), ['name']);
});

test('attachRecords: a record that fits nothing only with one picture and one record', () => {
  const lost = { name: 'other.jpg', quad: QUAD };
  assert.equal(attachRecords([lost], [A]).attached.get('aa')?.[0].match, 'none');
  assert.deepEqual(attachRecords([lost], [A, B]), { attached: new Map(), left: [lost] });
  assert.equal(attachRecords([lost, lost], [A]).left.length, 2);
  assert.equal(attachRecords([{ note: 'no annotation' }], [A]).left.length, 0);
});

test('attachRecords: two pictures of the same name are not guessed, several cards of a photo stay together', () => {
  assert.equal(attachRecords([{ name: 'a.jpg', quad: QUAD }], [A, { name: 'a.jpg', sha256: 'cc' }]).left.length, 1);
  const cards = [1, 2].map((card) => ({ sha256: 'aa', card, quad: QUAD }));
  assert.deepEqual(attachRecords(cards, [A]).attached.get('aa')?.map((a) => a.record.card), [1, 2]);
});

test('attachToLibrary: a hash decides over new and old pictures, JSON alone is never guessed', () => {
  const old = { quad: QUAD, sha256: 'bb' }, lost = { quad: QUAD, name: 'other.jpg' }, named = { quad: QUAD, name: 'a.jpg' };
  assert.deepEqual([...attachToLibrary([old], [A], [B]).attached.keys()], ['bb']);
  assert.deepEqual(attachToLibrary([lost], [], [A]), { attached: new Map(), left: [lost] });
  assert.deepEqual([...attachToLibrary([lost], [B], [A]).attached].map(([id, [a]]) => [id, a.match]), [['bb', 'none']]);
  assert.deepEqual([...attachToLibrary([named], [{ ...A, sha256: 'new' }], [A]).attached.keys()], ['new']); // the same name twice: the one that came with it
});

test('readRecords: the file of each record, and files without any', async () => {
  const f = (/** @type {string} */ name, /** @type {any} */ data) => new File([typeof data === 'string' ? data : JSON.stringify(data)], name);
  const { records, names, unusable } = await readRecords([f('a.json', { quad: QUAD }), f('b.txt', 'hello'), f('c.json', { x: 1 })]);
  assert.deepEqual([records.length, names.get(records[0]), unusable], [1, 'a.json', ['b.txt', 'c.json']]);
});

test('doubts: none with the same content, else why', () => {
  const image = { name: 'a.jpg', width: 100, height: 200 };
  assert.deepEqual(doubts({ sha256: 'aa', size: [100, 200] }, 'sha256', image), []);
  assert.match(doubts({ sha256: 'zz', name: 'b.jpg' }, 'name', image)[0], /different picture \(b\.jpg\)/);
  assert.match(doubts({}, 'name', image)[0], /file name only/);
  assert.match(doubts({ size: [1, 2] }, 'none', image)[1], /1 × 2 px/);
});
