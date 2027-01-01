// The backup file (src/web/lib/zip.js, backup.js), without a browser. Against Python's zipfile and in the page: tests/e2e/e2e_library.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { deflateRawSync } from 'node:zlib';

import { makeBackup, newerPicks, openBackup } from '../../src/web/lib/backup.js';
import { mergedPalettes } from '../../src/web/lib/palettes.js';
import { cleanPresets } from '../../src/web/lib/presets.js';
import { createZip, readZip } from '../../src/web/lib/zip.js';
import { describeModels } from '../../src/web/detect/setup.js';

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
  assert.deepEqual([...(await readZip(zip)).keys()], ['a/a.png', 'a/a_corners.json', 'a/a (2).png', 'A (2)/A.PNG', 'a/project.json', 'A (2)/project.json', 'library.json']);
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
  await assert.rejects(openBackup(await packed({ format: 3, items: [] })), /newer version/);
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

/** The files of a backup, changed by hand, packed again. @param {Blob} zip @param {(files: Map<string, string>) => void} change */
async function byHand(zip, change) {
  /** @type {Map<string, string>} */ const files = new Map(), again = createZip();
  for (const [name, entry] of await readZip(zip)) files.set(name, await (await entry.read()).text());
  change(files);
  for (const [name, content] of files) await again.add(name, new Blob([content]));
  return again.finish();
}
const ids = (/** @type {any} */ { pictures }) => pictures.map((/** @type {any} */ p) => p.item.id[0]).sort().join('');
const none = { file, annotations: () => [] };

test('backup: what the project says is said once, the list is a table of contents', async () => {
  const items = [item('a', { star: true, group: 'new' }), item('b', { project: id('a'), parent: id('a'), star: true, group: 'new' }), item('c', { name: 'library.json.png' })];
  const zip = await makeBackup(items, { ...none, version: '1.2.3', now: new Date('2026-12-28T10:00:00Z') }), head = { format: 2, version: '1.2.3', saved: '2026-12-28T10:00:00.000Z' };
  const files = await readZip(zip), json = async (/** @type {string} */ n) => JSON.parse(await (await /** @type {any} */ (files.get(n)).read()).text());
  assert.deepEqual(await json('library.json'), { ...head, projects: [{ folder: 'a', name: 'a.png', pictures: 2, id: id('a') }, { folder: 'library (2).json', name: 'library.json.png', pictures: 1, id: id('c') }] });
  const { pictures, ...project } = await json('a/project.json');
  assert.deepEqual(project, { ...head, id: id('a'), name: 'a.png', star: true, group: 'new' });
  assert.deepEqual(pictures.map((/** @type {any} */ p) => [p.file, p.parent, p.star, p.project]), [['a.png', null, undefined, undefined], ['b.png', id('a'), undefined, undefined]]);
  assert.deepEqual((await openBackup(zip)).pictures.map(({ item: i }) => [i.id[0], i.project[0], i.star, i.group]), [['a', 'a', true, 'new'], ['c', 'c', undefined, undefined], ['b', 'a', true, 'new']]);
});

test('backup: the true origin of a picture is kept', async () => {
  const zip = await makeBackup([item('a'), item('c', { project: id('a'), parent: id('a'), origin: id('b') })], none);
  assert.equal((await openBackup(zip)).pictures[1].item.origin, id('b'));
});

test('backup by hand: a folder deleted, renamed, alone, or without the list', async () => {
  const zip = await makeBackup([item('a'), item('b')], none);
  const deleted = await openBackup(await byHand(zip, (f) => { for (const n of [...f.keys()]) if (n.startsWith('a/')) f.delete(n); }));
  assert.deepEqual([ids(deleted), deleted.missing, deleted.gone], ['b', 0, ['a.png']]);
  const renamed = await openBackup(await byHand(zip, (f) => { for (const [n, c] of [...f]) if (n.startsWith('a/')) { f.delete(n); f.set(`x/other ${n}`, c); } }));
  assert.deepEqual([ids(renamed), renamed.missing, renamed.gone], ['ab', 0, []]);
  const alone = await openBackup(await byHand(zip, (f) => { for (const [n, c] of [...f]) { f.delete(n); if (n.startsWith('a/')) f.set(n.slice(2), c); } }));
  assert.deepEqual([ids(alone), alone.gone], ['a', []]);
  assert.equal(ids(await openBackup(await byHand(zip, (f) => f.delete('library.json')))), 'ab');
});

test('backup by hand: two put together, also one of format 1 and the same project twice', async () => {
  const one = await makeBackup([item('a'), item('b')], none), more = await makeBackup([item('a', { note: 'later' }), item('c', { project: id('a'), parent: id('a') })], none);
  const both = await openBackup(await byHand(one, (f) => { f.set('old/library.json', JSON.stringify({ format: 1, items: [item('d', { file: 'p/d.png' })] })); f.set('old/p/d.png', 'x'); }));
  assert.equal(ids(both), 'abd');
  const second = new Map();
  await byHand(more, (f) => { for (const [n, c] of f) if (n.startsWith('a/')) second.set(`copy of ${n}`, c); });
  const twice = await openBackup(await byHand(one, (f) => { for (const [n, c] of second) f.set(n, c); }));
  assert.deepEqual(twice.pictures.map((p) => p.item.id[0]), ['a', 'b', 'c', 'a']); // the second one brings its note
  assert.equal(twice.pictures[3].item.note, 'later');
});

test('backup by hand: a damaged project.json does not stop the others', async () => {
  const zip = await makeBackup([item('a'), item('b')], none), damage = (/** @type {string[]} */ ...names) => byHand(zip, (f) => { for (const n of names) f.set(`${n}/project.json`, '{ "format": 2,'); });
  const found = await openBackup(await damage('a'));
  assert.deepEqual([ids(found), found.unread, found.gone], ['b', ['a/project.json'], []]);
  await assert.rejects(openBackup(await damage('a', 'b')), /project.json is damaged/);
  await assert.rejects(openBackup(await byHand(zip, (f) => { f.set('b/project.json', '{ "format": 3 }'); })), /newer version/);
});

test('newerPicks: the newer points win, the same ones are no change', () => {
  const mine = { points: { top: [[1, 2]] }, savedAt: '2026-12-28T10:00:00Z' }, theirs = { points: { top: [[3, 4]] } };
  assert.equal(newerPicks(null, theirs), 'theirs');
  assert.equal(newerPicks(mine, { ...theirs, points: mine.points }), 'same');
  assert.equal(newerPicks(mine, { ...theirs, created: '2026-12-28T11:00:00Z' }), 'theirs');
  assert.equal(newerPicks(mine, { ...theirs, created: '2026-12-28T09:00:00Z' }), 'mine');
  assert.equal(newerPicks(mine, theirs), 'mine');
});

const PRESETS = { format: 1, defaults: [], presets: [{ id: 'preset01', app: 'bleed', name: 'Mine', settings: { all: 3 } }] };
const PENS = { name: 'My/pens', colors: [{ code: 'A', hex: '112233' }, { code: 'B', hex: '445566' }] };
const bare = { file, annotations: () => [] };

test('backup: presets, palettes and how the models are set up, with pictures and alone', async () => {
  const extras = { presets: PRESETS, palettes: [PENS], missing: { 'file:My/pens': ['A'], built: ['X'] }, models: { format: 1 } };
  const all = await makeBackup([item('a', { name: 'palettes.png' })], { ...bare, extras }), alone = await makeBackup([], { ...bare, extras });
  assert.deepEqual([...(await readZip(all)).keys()], ['palettes (2)/palettes.png', 'palettes (2)/project.json', 'library.json', 'presets.json', 'palettes/My_pens.json', 'palettes/ticks.json', 'models.json']);
  assert.deepEqual([...(await readZip(alone)).keys()], ['presets.json', 'palettes/My_pens.json', 'palettes/ticks.json', 'models.json']);
  for (const [zip, pictures] of /** @type {[Blob, number][]} */ ([[all, 1], [alone, 0]])) {
    const opened = await openBackup(zip);
    assert.deepEqual([opened.pictures.length, opened.unread.length], [pictures, 0]);
    assert.equal(cleanPresets(opened.extras.presets).presets[0].name, 'Mine');
    assert.deepEqual([opened.extras.palettes, opened.extras.missing], [[PENS], extras.missing]);
  }
  const plain = await openBackup(await makeBackup([item('a')], bare));
  assert.deepEqual(plain.extras, { presets: null, palettes: [], missing: {} });
  await assert.rejects(openBackup(await makeBackup([], bare)), /holds no library/);
});

test('backup: damaged presets and palettes do not stop the rest', async () => {
  const zip = createZip();
  await zip.add('presets.json', new Blob(['{']));
  await zip.add('palettes/bad.json', new Blob(['{}']));
  await zip.add('palettes/good.json', new Blob([JSON.stringify(PENS)]));
  await zip.add('palettes/ticks.json', new Blob([JSON.stringify({ missing: { x: ['A', 4], y: 'B' } })]));
  const opened = await openBackup(zip.finish());
  assert.deepEqual(opened.unread, ['presets.json', 'palettes/bad.json']);
  assert.deepEqual([opened.extras.palettes.length, opened.extras.missing], [1, { x: ['A'] }]);
});

test('palettes of a backup: nothing here is replaced, twice is once', () => {
  const other = { ...PENS, colors: [{ code: 'Z', hex: '000000' }] }, here = { loaded: [{ ...other, id: 'file:My/pens' }], missing: { built: ['Y'] } };
  const once = mergedPalettes(here, { palettes: [PENS], missing: { 'file:My/pens': ['A'], built: ['X'] } });
  assert.deepEqual([once.added, once.known, once.ticks], [['My/pens (2)'], 0, 1]);
  assert.deepEqual(once.kept.missing, { built: ['Y'], 'file:My/pens (2)': ['A'] }); // own ticks stay, those of the renamed one go along
  const twice = mergedPalettes(once.kept, { palettes: [PENS], missing: { 'file:My/pens': ['A'] } });
  assert.deepEqual([twice.added, twice.known, twice.ticks, twice.kept], [[], 1, 0, once.kept]);
  assert.equal(here.loaded.length, 1);
});

test('models of a backup: what is downloaded and switched on, by app; without a manifest only the switches', () => {
  const model = (/** @type {string} */ name, /** @type {string[]} */ uses) => ({ name, uses, files: [{ path: name, sha256: `${name}-hash` }] });
  const manifest = /** @type {any} */ ({ models: [model('edges', ['detection', 'lineart']), model('ocr', ['lineart'])] }), now = new Date(0);
  const setup = describeModels(manifest, { edges: 'complete' }, { picker: { edges: false }, lineart: { ocr: 'x' } }, { version: '1.0', now });
  assert.deepEqual(setup, { format: 1, version: '1.0', saved: now.toISOString(),
    downloaded: { edges: { state: 'complete', sha256: ['edges-hash'] }, ocr: { state: 'missing', sha256: ['ocr-hash'] } }, enabled: { picker: { edges: false }, lineart: { edges: true, ocr: true }, info: {} } });
  assert.deepEqual(describeModels(null, {}, { info: { print: false } }, { now }), { format: 1, saved: now.toISOString(), enabled: { picker: {}, lineart: {}, info: { print: false } } });
});

test('backup: tags of the project and of a picture at their level, and the definitions', async () => {
  const gift = { name: 'gift', color: '#e5484d', description: 'To give away', created: '2027-01-01T10:00:00.000Z' };
  const items = [item('a', { tags: ['gift', 'Full Art'] }), item('b', { project: id('a'), parent: id('a'), tags: ['gift', 'Full Art'], ownTags: ['fire'] }), item('c')];
  const zip = await makeBackup(items, { file, annotations: () => [], extras: { presets: null, palettes: [], missing: {}, tags: [gift] } }), files = await readZip(zip);
  const project = JSON.parse(await (await /** @type {any} */ (files.get('a/project.json')).read()).text());
  assert.deepEqual([project.tags, project.pictures.map((/** @type {any} */ p) => p.tags)], [['gift', 'Full Art'], [undefined, ['fire']]]);
  assert.ok(!('ownTags' in project.pictures[1]));
  const { pictures, extras } = await openBackup(zip);
  assert.deepEqual(Object.fromEntries(pictures.map(({ item: i }) => [i.id[0], [i.tags, i.ownTags]])), { a: [['Full Art', 'gift'], undefined], b: [['Full Art', 'gift'], ['fire']], c: [undefined, undefined] });
  assert.deepEqual(extras.tags, [gift]);
  assert.deepEqual((await openBackup(await makeBackup([], { file, annotations: () => [], extras: { presets: null, palettes: [], missing: {}, tags: [gift] } }))).extras.tags, [gift], 'also alone');
});

test('backup: bad tags in a file are cleaned, a damaged list is left out', async () => {
  const zip = createZip(), json = (/** @type {any} */ v) => new Blob([typeof v === 'string' ? v : JSON.stringify(v)]);
  await zip.add('p/a.png', new Blob(['x']));
  await zip.add('p/project.json', json({ format: 2, id: id('a'), tags: ['#gift', 7, 'GIFT', '', { a: 1 }, 'x'.repeat(90)], pictures: [{ ...item('a'), file: 'a.png', tags: 'fire' }] }));
  await zip.add('tags.json', json({ format: 1, tags: [{ name: 'gift', color: 'red"><img>', description: 3 }, null, { name: '##' }] }));
  const { pictures: [{ item: a }], extras } = await openBackup(zip.finish());
  assert.deepEqual([a.tags, a.ownTags], [['gift', 'x'.repeat(40)], undefined]);
  assert.equal(extras.tags?.length, 1);
  assert.match(extras.tags?.[0].color || '', /^#[0-9a-f]{6}$/);
  const broken = createZip();
  await broken.add('p/a.png', new Blob(['x']));
  await broken.add('p/project.json', json({ format: 2, id: id('a'), pictures: [{ ...item('a'), file: 'a.png' }] }));
  await broken.add('tags.json', json('{'));
  const opened = await openBackup(broken.finish());
  assert.deepEqual([opened.pictures.length, opened.unread], [1, ['tags.json']]);
});
