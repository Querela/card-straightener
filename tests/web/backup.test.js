// The backup file (src/web/lib/zip.js, backup.js), without a browser. Against Python's zipfile and in the page: tests/e2e/e2e_library.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { deflateRawSync } from 'node:zlib';

import { makeBackup, newerPicks, openBackup } from '../../src/web/lib/backup.js';
import { createZip, readZip } from '../../src/web/lib/zip.js';

const QUAD = [[0, 0], [63, 0], [63, 88], [0, 88]];
const id = (/** @type {string} */ c) => c.repeat(64);
/** @param {string} c @param {any} [more] @returns {any} */
const item = (c, more = {}) => ({ id: id(c), name: `${c}.png`, type: 'image/png', size: 1, width: 3, height: 4, added: '2026-12-28T10:00:00.000Z', project: id(c), parent: null, ...more });
const file = async (/** @type {string} */ i) => new File([`picture ${i[0]}`], 'x.png', { type: 'image/png' });
/** @param {any} list */
async function packed(list, pictures = ['p/a.png']) {
  const zip = createZip();
  for (const p of pictures) await zip.add(p, new Blob(['x']));
  await zip.add('library.json', new Blob([JSON.stringify(list)]));
  return zip.finish();
}

test('zip: written and read again, names in UTF-8, empty files', async () => {
  const zip = createZip();
  await zip.add('Pokémon/ピカ.txt', new Blob(['hello']));
  await zip.add('empty', new Blob([]));
  const files = await readZip(zip.finish());
  assert.deepEqual([...files.keys()], ['Pokémon/ピカ.txt', 'empty']);
  assert.equal(await (await /** @type {any} */ (files.get('Pokémon/ピカ.txt')).read()).text(), 'hello');
  assert.equal((await /** @type {any} */ (files.get('empty')).read()).size, 0);
  await assert.rejects(readZip(new Blob(['no zip at all'])), /not a ZIP/);
  await assert.rejects(readZip(new Blob([])), /not a ZIP/);
});

test('zip: a deflated file must have the size that it claims', async () => {
  const text = 'a'.repeat(1000), data = deflateRawSync(text);
  /** A stored file made a deflated one by hand. @param {number} size */
  async function deflated(size) {
    const zip = createZip();
    await zip.add('t', new Blob([data]));
    const bytes = new Uint8Array(await zip.finish().arrayBuffer()), view = new DataView(bytes.buffer), central = 31 + data.length;
    view.setUint16(central + 10, 8, true);
    view.setUint32(central + 24, size, true);
    return /** @type {any} */ ((await readZip(new Blob([bytes]))).get('t')).read();
  }
  assert.equal(await (await deflated(1000)).text(), text);
  await assert.rejects(deflated(10), /damaged/);
});

test('backup: a folder for each project, the JSON beside its picture, and everything back', async () => {
  const items = [item('a', { note: 'mine', star: true }), item('b', { name: 'a.png', project: id('a'), parent: id('a'), made: { app: 'picker', key: 'k', time: '2026-12-28T11:00:00.000Z', card: 1, version: 2, record: { quad: QUAD } } }), item('c', { name: 'A.PNG' })];
  const record = { sha256: id('a'), quad: QUAD };
  const zip = await makeBackup(items, { file, annotations: (i) => (i.id === id('a') ? [{ app: 'picker', id: i.id, card: null, record }] : []) });
  assert.deepEqual([...(await readZip(zip)).keys()], ['a/a.png', 'a/a_corners.json', 'a/a (2).png', 'A (2)/A.PNG', 'library.json']);
  const { pictures, annotations, missing } = await openBackup(zip);
  assert.equal(missing, 0);
  assert.deepEqual(pictures.map((p) => p.item.id[0]).sort(), ['a', 'b', 'c']);
  const [a, b] = ['a', 'b'].map((c) => /** @type {any} */ (pictures.find((p) => p.item.id === id(c))));
  assert.deepEqual([a.item.note, a.item.star, b.item.parent, b.item.made.version, b.item.made.record], ['mine', true, id('a'), 2, { quad: QUAD }]);
  assert.equal(await (await b.read()).text(), 'picture b');
  assert.deepEqual(annotations, [{ app: 'picker', id: id('a'), card: null, record, file: 'a_corners.json' }]);
});

test('backup: what is loaded is not trusted', async () => {
  const bad = { ...item('a', { file: 'p/a.png', name: 7, note: {}, group: 'x', type: 'text/html', width: '<b>', made: { app: 'picker', version: '<img>', card: -1, record: [] }, attached: [{ app: 'info', record: { quad: QUAD } }] }) };
  const { pictures: [p], missing } = await openBackup(await packed({ format: 1, items: [bad, { id: '../x' }, null, item('b', { file: 'not/there.png' })] }));
  assert.equal(missing, 3);
  assert.deepEqual([p.item.name, p.item.note, p.item.group, p.item.type, p.item.width, p.item.made?.version, p.item.made?.card, p.item.made?.record, p.item.attached], ['picture', undefined, undefined, '', 0, undefined, undefined, undefined, []]);
  await assert.rejects(openBackup(await packed({ format: 2, items: [] })), /newer version/);
  await assert.rejects(openBackup(await packed([])), /no library/);
  const zip = createZip();
  await zip.add('a.txt', new Blob(['x']));
  await assert.rejects(openBackup(zip.finish()), /no library/);
});

test('backup: every picture after its parent, a circle is cut', async () => {
  const list = [item('c', { parent: id('b') }), item('b', { parent: id('a') }), item('a')].map((i) => ({ ...i, file: 'p/a.png' }));
  assert.deepEqual((await openBackup(await packed({ format: 1, items: list }))).pictures.map((p) => p.item.id[0]), ['a', 'b', 'c']);
  list[2].parent = id('c');
  assert.equal((await openBackup(await packed({ format: 1, items: list }))).pictures.length, 3);
});

test('newerPicks: the newer points win, the same ones are no change', () => {
  const mine = { points: { top: [[1, 2]] }, savedAt: '2026-12-28T10:00:00Z' }, theirs = { points: { top: [[3, 4]] } };
  assert.equal(newerPicks(null, theirs), 'theirs');
  assert.equal(newerPicks(mine, { ...theirs, points: mine.points }), 'same');
  assert.equal(newerPicks(mine, { ...theirs, created: '2026-12-28T11:00:00Z' }), 'theirs');
  assert.equal(newerPicks(mine, { ...theirs, created: '2026-12-28T09:00:00Z' }), 'mine');
  assert.equal(newerPicks(mine, theirs), 'mine');
});
