// The library (src/web/lib/library.js) over a database in memory. IndexedDB itself: tests/e2e.
import test from 'node:test';
import assert from 'node:assert/strict';

import { createLibrary, isCardShaped, LibraryFull, matches, picturesWith, pointsChanged, projectsOf, resultState, sorted, swappedNote, versionsOf, versionOf, waitingText, withNote } from '../../src/web/lib/library.js';

/** A library with a clock that moves one second per look. @param {{storage?: any}} [options] */
function setup({ storage } = {}) {
  const stores = { items: new Map(), files: new Map(), thumbs: new Map() };
  const state = { full: false, time: Date.parse('2026-12-28T10:00:00Z'), changes: 0 };
  const db = {
    all: async (/** @type {string} */ s) => [...stores[s].values()],
    get: async (/** @type {string} */ s, /** @type {string} */ k) => stores[s].get(k),
    async write(/** @type {any[]} */ writes) {
      if (state.full) throw Object.assign(new Error('full'), { name: 'QuotaExceededError' });
      for (const { store, key, value } of writes) if (value === undefined) stores[store].delete(key); else stores[store].set(key, value);
    },
  };
  const library = createLibrary(db, {
    storage,
    read: async (file) => {
      if ((await file.text()).startsWith('broken')) throw new Error('no picture');
      return { width: 300, height: 400, thumb: new Blob(['thumb']) };
    },
    now: () => new Date(state.time += 1000).toISOString(),
    changed: () => { state.changes++; },
  });
  return { library, stores, state, projects: async (notes = none) => projectsOf(await library.items(), notes) };
}

const none = () => ({});
const file = (/** @type {string} */ text, name = `${text}.png`) => new File([text], name, { type: 'image/png' });
/** @param {number} x where the card is in the photo @param {string} key */
const card = (x, key) => ({ app: /** @type {const} */ ('picker'), key, record: { quad: [[x, 0], [x + 63, 0], [x + 63, 88], [x, 88]] } });
const bleed = (key = 'k') => ({ app: /** @type {const} */ ('bleed'), key });

test('add: the same file once, also under another name; no picture is stored for what is none', async () => {
  const { library, stores, projects } = setup();
  const a = await library.add(file('a'));
  assert.equal(a.known, false);
  assert.deepEqual(await library.add(file('a', 'copy.png')), { id: a.id, known: true, undo: [] });
  await assert.rejects(library.add(file('broken')), /no picture/);
  assert.deepEqual([stores.items.size, stores.files.size, stores.thumbs.size], [1, 1, 1]);
  const kept = await library.file(a.id);
  assert.deepEqual([kept?.name, kept?.type, await kept?.text()], ['a.png', 'image/png', 'a']);
  assert.equal((await projects())[0].head.width, 300);
});

test('add: works without navigator.storage (plain http in the local network)', async () => {
  const { library } = setup({ storage: undefined });
  assert.equal(await library.free(), null);
  assert.equal(await library.persist(), null);
  assert.equal((await library.add(file('a'))).known, false);
});

test('a full storage: known before, or while writing; nothing is left half stored', async () => {
  const small = setup({ storage: { estimate: async () => ({ quota: 10, usage: 9 }) } });
  await assert.rejects(small.library.add(file('too large')), LibraryFull);
  const { library, stores, state } = setup();
  state.full = true;
  await assert.rejects(library.keep({ source: file('a'), file: file('b'), made: bleed() }), LibraryFull);
  assert.deepEqual([stores.items.size, stores.files.size, state.changes], [0, 0, 0]);
});

test('group: new, opened, annotated, with a result, by hand and back', async () => {
  const { library, projects } = setup();
  const { id } = await library.add(file('a'), [{ app: 'picker', record: {}, match: 'name' }]);
  const group = async (notes = none) => (await projects(notes))[0].group;
  assert.equal(await group(), 'new'); // JSON that came along is no work
  assert.equal(await group(() => ({ picker: { points: 8, savedAt: '' } })), 'progress');
  await library.opened(id);
  assert.equal(await group(), 'progress');
  await library.keep({ source: file('a'), file: file('b'), made: bleed() });
  assert.equal(await group(), 'finished');
  await library.project(id, { group: 'new' });
  assert.equal(await group(), 'new');
  await library.project(id, { group: null });
  assert.equal(await group(), 'finished');
});

test('keep: brings its source along, a chain is one project, the same again changes nothing', async () => {
  const { library, projects } = setup();
  const straight = await library.keep({ source: file('photo'), file: file('card'), made: card(0, '1') });
  assert.equal(straight.state, 'added');
  await library.keep({ source: file('card'), file: file('wide'), made: bleed() });
  const [p, ...rest] = await projects();
  assert.equal(rest.length, 0);
  assert.equal(p.tree[0].item.name, 'photo.png');
  assert.equal(p.tree[0].children[0].children[0].item.name, 'wide.png');
  assert.equal((await library.keep({ source: file('photo'), file: file('card'), made: card(0, '1') })).state, 'same');
  assert.equal((await library.items()).length, 3);
  // other settings, the same picture: they count as kept from now on
  await library.keep({ source: file('photo'), file: file('card'), made: card(0, '2') });
  assert.equal(resultState(await library.items(), p.id, card(0, '2')).state, 'same');
});

test('keep: a changed result takes the place of the earlier one, with its note; undo; or a second version', async () => {
  const { library, projects } = setup();
  const first = await library.keep({ source: file('photo'), file: file('card'), made: card(0, '1') });
  await library.note(first.id, 'nice', {});
  assert.equal(resultState(await library.items(), (await projects())[0].id, card(1, '2')).state, 'changed');

  const update = await library.keep({ source: file('photo'), file: file('card2'), made: card(1, '2') });
  assert.deepEqual([update.state, update.number], ['updated', 1]);
  const children = async () => (await projects())[0].tree[0].children.map((n) => [n.item.name, n.item.note, n.item.made?.card, n.item.made?.version]);
  assert.deepEqual(await children(), [['card2.png', 'nice', 1, 1]]);

  await library.undo(JSON.parse(JSON.stringify(update.undo))); // it can be passed on to another page
  assert.deepEqual(await children(), [['card.png', 'nice', 1, 1]]);

  const second = await library.keep({ source: file('photo'), file: file('card2'), made: card(1, '2'), version: true });
  assert.deepEqual([second.state, second.number], ['added', 2]);
  assert.deepEqual(await children(), [['card.png', 'nice', 1, 1], ['card2.png', undefined, 1, 2]]);
});

test('keep: a version that something was made from, or an earlier one, is never replaced', async () => {
  const { library, projects } = setup();
  const keep = (/** @type {string} */ key, /** @type {any} */ more = {}) => library.keep({ source: file('photo'), file: file(`v${key}`), made: card(0, key), ...more });
  const one = await keep('1');
  await library.keep({ source: file('v1'), file: file('wide'), made: bleed() });
  assert.equal((await keep('2')).number, 2); // 1 has a result
  assert.deepEqual((await projects())[0].tree[0].children.map((n) => [n.item.name, n.children.length]), [['v1.png', 1], ['v2.png', 0]]);
  const three = await keep('3', { from: one.id }); // started from 1: 2 is not its predecessor
  assert.deepEqual([three.state, three.number], ['added', 3]);
  const four = await keep('4', { from: three.id });
  assert.deepEqual([four.state, four.number], ['updated', 3]);

  // the numbers stay when one is removed
  await library.remove([one.id]);
  const [p] = await projects(), all = p.items.filter((i) => i.made?.app === 'picker');
  assert.deepEqual(versionsOf(p.items, all[0]).map((i, _, v) => [i.name, versionOf(v, i)]), [['v4.png', 3], ['v2.png', 2]]);
});

test('keep: another card of the photo is a branch of its own', async () => {
  const { library, projects } = setup();
  await library.keep({ source: file('photo'), file: file('one'), made: card(0, '1') });
  assert.equal((await library.keep({ source: file('photo'), file: file('two'), made: card(100, '1') })).state, 'added');
  assert.equal((await library.keep({ source: file('photo'), file: file('one again'), made: card(5, '2') })).state, 'updated');
  assert.deepEqual((await projects())[0].tree[0].children.map((n) => [n.item.name, n.item.made?.card]), [['two.png', 2], ['one again.png', 1]]);
});

test('keep: the same settings are not unchanged if the app draws differently now', async () => {
  const { library } = setup(), made = (/** @type {number} */ output) => ({ ...card(0, '1'), record: { ...card(0, '1').record, maker: { version: `0.${output}`, output } } });
  const { id: photo } = await library.add(file('photo'));
  await library.keep({ source: file('photo'), file: file('one'), made: made(1) });
  const state = async (/** @type {any} */ m) => resultState(await library.items(), photo, m).state;
  assert.deepEqual([await state(made(1)), await state(made(2)), await state(card(0, '1'))], ['same', 'changed', 'same']); // the last: not known
  assert.equal((await library.keep({ source: file('photo'), file: file('one'), made: made(2) })).state, 'same'); // the picture is the same after all
  assert.equal(await state(made(2)), 'same');
});

test('remove: what was made from a picture stays with star and group; undo, add again, purge', async () => {
  const { library, stores, state, projects } = setup();
  const { id } = await library.add(file('photo'));
  await library.keep({ source: file('photo'), file: file('card'), made: card(0, '1') });
  await library.project(id, { star: true, group: 'progress' });
  const undo = await library.remove([id]);
  let [p] = await projects();
  assert.deepEqual([p.id, p.head.name, p.star, p.group, p.items.length], [id, 'card.png', true, 'progress', 1]);
  assert.equal(await library.file(id), null);
  await library.undo(undo);
  assert.equal((await projects())[0].tree[0].children.length, 1);

  await library.note(id, 'mine', {});
  await library.remove([id]);
  const again = await library.add(file('photo'));
  assert.deepEqual([again.id, again.known], [id, false]);
  assert.equal((await library.items()).find((i) => i.id === id)?.note, 'mine');

  await library.remove([id]);
  assert.equal(await library.purge(), 0); // still to be brought back
  state.time += 2 * 3600e3;
  assert.equal(await library.purge(), 1);
  assert.deepEqual([stores.items.size, stores.files.size, stores.thumbs.size], [1, 1, 1]);
  [p] = await projects();
  assert.equal(p.head.name, 'card.png');
});

test('attached JSON: also for a known picture, and marked when an app has taken it over', async () => {
  const { library } = setup();
  const { id } = await library.add(file('a'));
  await library.add(file('a'), [{ app: 'picker', record: { n: 1 }, match: 'sha256' }, { app: 'info', record: {}, match: 'sha256' }]);
  await library.used(id, 'picker');
  assert.deepEqual((await library.items())[0].attached?.map((a) => !!a.used), [true, false]);
  const more = /** @type {const} */ ({ app: 'picker', match: 'sha256' });
  const undo = await library.attach(new Map([[id, [{ ...more, record: { n: 1 } }, { ...more, record: { n: 2 } }]]]));
  assert.deepEqual((await library.items())[0].attached?.map((a) => a.record), [{ n: 1 }, {}, { n: 2 }]); // the same record only once
  await library.undo(undo);
  assert.equal((await library.items())[0].attached?.length, 2);
});

test('note: a visit is one change however often it is saved, one without a change keeps the previous note', () => {
  let item = withNote('first', {});
  assert.deepEqual(item, { note: 'first', previousNote: '' });
  const start = item;
  item = withNote('sec', start); // saved while typing
  item = withNote('second', start);
  assert.deepEqual(item, { note: 'second', previousNote: 'first' });
  assert.deepEqual(withNote('second', item), item);
  assert.deepEqual(withNote('second', { ...item }), item); // typed and taken back
  assert.deepEqual(swappedNote(item), { note: 'first', previousNote: 'second' });
  assert.deepEqual(swappedNote(swappedNote(item)), item);
});

test('search and order: every word anywhere in names and notes, without case and accents', async () => {
  const { library, projects } = setup();
  const { id } = await library.add(file('x', 'IMG_10.jpg'));
  await library.add(file('y', 'IMG_9.jpg'));
  await library.note(id, 'Pokémon Glurak', {});
  const all = await projects();
  const found = (/** @type {string} */ text) => all.filter((p) => matches(p, text)).map((p) => p.head.name);
  assert.deepEqual(found('glurak POKEMON img'), ['IMG_10.jpg']);
  assert.deepEqual(found('glurak 9'), []);
  assert.equal(found('  ').length, 2);
  assert.deepEqual(sorted(all, 'name').map((p) => p.head.name), ['IMG_9.jpg', 'IMG_10.jpg']);
  assert.deepEqual(sorted(all, 'newest').map((p) => p.head.name), ['IMG_9.jpg', 'IMG_10.jpg']);
  for (const [order, back] of /** @type {const} */ ([['newest', 'oldest'], ['name', 'name-reversed']])) assert.deepEqual(sorted(all, back), sorted(all, order).reverse());
  await library.opened(id);
  assert.equal(sorted(await projects(), 'newest')[0].id, id);
});

test('changes at the same moment do not undo each other', async () => {
  const { library, projects } = setup();
  const { id } = await library.add(file('a'));
  await Promise.all([library.note(id, 'text', {}), library.project(id, { star: true }), library.opened(id), library.add(file('b'))]);
  const p = (await projects()).find((x) => x.id === id);
  assert.deepEqual([p?.head.note, p?.star, p?.group], ['text', true, 'progress']);
  assert.equal(waitingText(await projects()), '1 new, 1 in progress');
  assert.equal(waitingText([]), '');
});

test('isCardShaped: 63 : 88 within 2 %, upright', () => {
  assert.ok(isCardShaped(630, 880) && isCardShaped(630, 895) && isCardShaped(642, 880));
  assert.ok(!isCardShaped(630, 900) && !isCardShaped(645, 880) && !isCardShaped(880, 630) && !isCardShaped(3024, 4032));
});

test('keep: the drawing and its colours are two results of the line art', async () => {
  const { library, projects } = setup();
  const drawing = (/** @type {string} */ kind, key = '1') => ({ app: /** @type {const} */ ('lineart'), kind, key });
  await library.keep({ source: file('card'), file: file('lines'), made: drawing('result') });
  assert.equal((await library.keep({ source: file('card'), file: file('colours'), made: drawing('colors') })).state, 'added');
  const [p] = await projects();
  assert.equal(resultState(await library.items(), p.id, drawing('result')).state, 'same');
  assert.equal(resultState(await library.items(), p.id, drawing('colors', '2')).item?.name, 'colours.png');
});

test('versions: numbered by age; an older one that is shown again counts as kept', async () => {
  const { library, projects } = setup();
  for (const n of ['1', '2', '3']) await library.keep({ source: file('photo'), file: file(`v${n}`), made: card(0, n), version: true });
  await library.keep({ source: file('photo'), file: file('other'), made: card(100, '1') });
  const [p] = await projects(), items = await library.items();
  const first = items.find((i) => i.name === 'v1.png');
  assert.deepEqual(versionsOf(items, first).map((i) => i.name), ['v3.png', 'v2.png', 'v1.png']);
  assert.deepEqual([resultState(items, p.id, card(0, '1'))].map((r) => [r.state, r.item?.name, r.number, r.next]), [['same', 'v1.png', 1, 4]]);
  assert.deepEqual([resultState(items, p.id, card(0, '4'))].map((r) => [r.state, r.item?.name, r.number, r.next]), [['changed', 'v3.png', 3, 4]]);
});

test('undo of an added picture leaves nothing; of a second look at a known one, neither', async () => {
  const { library, stores } = setup();
  const { undo } = await library.add(file('a'));
  assert.deepEqual((await library.add(file('a'))).undo, []);
  await library.undo(JSON.parse(JSON.stringify(undo)));
  assert.deepEqual(Object.values(stores).map((s) => s.size), [0, 0, 0]);
});

test('points changed: only later ones, of the same card, that differ', () => {
  const x = card(0, '1'), points = { top: [[0, 0], [63, 0]] }, moved = { top: [[0, 1], [63, 1]] };
  /** @type {any} */ const item = { parent: 'photo', made: { ...x, time: '2026-12-28T10:00:00Z', record: { ...x.record, points } } };
  /** @type {Record<string, string>} */ const store = {};
  /** @type {any} */ (globalThis).localStorage = { getItem: (/** @type {string} */ k) => store[k] ?? null };
  const save = (/** @type {any} */ picks, quad = x.record.quad, savedAt = '2026-12-28T11:00:00Z') => { store['cs-picker:photo'] = JSON.stringify({ points: picks, pinned: {}, quad, savedAt }); };
  try {
    assert.equal(pointsChanged(item), false);
    save(moved);
    assert.equal(pointsChanged(item), true);
    // of several versions only the newest says it, and only if none has these points
    const newer = { ...item, id: 'new' }, had = { ...item, id: 'old', made: { ...item.made, record: { ...x.record, points: moved } } };
    assert.deepEqual([pointsChanged(newer, [newer, item]), pointsChanged(item, [newer, item]), pointsChanged(newer, [newer, had])], [true, false, false]);
    save(points);
    assert.equal(pointsChanged(item), false);
    save(moved, card(100, '1').record.quad); // another card of the photo
    assert.equal(pointsChanged(item), false);
    save(moved, x.record.quad, '2026-12-28T09:00:00Z');
    assert.equal(pointsChanged(item), false);
    save(moved, null); // not all corners yet
    assert.equal(pointsChanged(item), false);
  } finally { delete /** @type {any} */ (globalThis).localStorage; }
});

test('restore: a project moves to another library; twice changes nothing; a damaged picture is refused', async () => {
  const from = setup(), to = setup();
  const photo = file('photo');
  await from.library.keep({ source: photo, file: file('card'), made: card(0, 'a') });
  const items = await from.library.items(), read = async (/** @type {any} */ i) => /** @type {File} */ (await from.library.file(i.id));
  const [p, c] = [items.find((i) => !i.made), items.find((i) => i.made)].map((i) => /** @type {any} */ (i));
  await from.library.note(p.id, 'a note', {});
  const noted = /** @type {any} */ ((await from.library.items()).find((i) => i.id === p.id));
  await assert.rejects(to.library.restore(c, file('something else')), /damaged/);
  for (const i of [noted, c]) assert.equal((await to.library.restore(i, await read(i))).state, 'added');
  const [project] = await to.projects();
  assert.deepEqual([project.head.note, project.tree[0].children.length, project.head.added], ['a note', 1, p.added]);
  assert.deepEqual(await to.library.restore(noted, await read(noted)), { state: 'same', moved: 0, undo: [] });
});

test('restore: other cards get a free number, two versions of a card are counted again, undo takes it back', async () => {
  const from = setup(), to = setup(), photo = file('photo');
  to.state.time += 3600e3; // here it was made later
  await from.library.keep({ source: photo, file: file('same card'), made: card(0, 'a') });
  await from.library.keep({ source: photo, file: file('second card'), made: card(200, 'b') });
  await to.library.keep({ source: photo, file: file('mine'), made: card(5, 'c') });
  await to.library.keep({ source: photo, file: file('other place'), made: card(400, 'd') });
  const before = await to.library.items();
  /** @type {any[]} */ let undo = [];
  for (const i of await from.library.items()) undo = [...(await to.library.restore(i, /** @type {File} */ (await from.library.file(i.id)))).undo, ...undo];
  const made = (await to.library.items()).filter((i) => i.made).map((i) => `${i.name} ${i.made?.card}.${i.made?.version}`).sort();
  assert.deepEqual(made, ['mine.png 1.2', 'other place.png 2.1', 'same card.png 1.1', 'second card.png 3.1']);
  await to.library.undo(undo);
  assert.deepEqual(await to.library.items(), before);
});

/** Names as a tree: "photo(card(lines))" @param {any[]} nodes @returns {string} */
const drawn = (nodes) => nodes.map((n) => n.item.name.replace('.png', '') + (n.children.length ? `(${drawn(n.children)})` : '')).join(' ');
/** A photo with two cards, a line art from each. @param {any} library */
async function workflow(library) {
  const id = async (/** @type {string} */ name) => (await library.items()).find((/** @type {any} */ i) => i.name === `${name}.png`)?.id;
  await library.keep({ source: file('photo'), file: file('one'), made: card(0, '1') });
  await library.keep({ source: file('photo'), file: file('two'), made: card(200, '2') });
  await library.keep({ source: file('one'), file: file('lines1'), made: { app: 'lineart', key: 'l' } });
  await library.keep({ source: file('two'), file: file('lines2'), made: { app: 'lineart', key: 'l' } });
  return id;
}

test('structure: a removed picture that is added again gets back what was made from it, also after it was deleted for good', async () => {
  const { library, state, projects } = setup(), id = await workflow(library), tree = async () => (await projects()).map((p) => drawn(p.tree)).join(' | ');
  const before = await tree();
  assert.equal(before, 'photo(one(lines1) two(lines2))');
  const photo = await id('photo');
  await library.remove([photo]);
  assert.equal(await tree(), 'one(lines1) two(lines2)');
  state.time += 2 * 3600e3;
  await library.purge();
  const { undo } = await library.add(file('photo'));
  assert.equal(await tree(), before);
  await library.undo(undo);
  assert.equal(await tree(), 'one(lines1) two(lines2)');
  await library.keep({ source: file('photo'), file: file('three'), made: card(400, '3') }); // the app brings the photo along
  assert.equal(await tree(), 'photo(one(lines1) two(lines2) three)');
  assert.equal((await library.items()).find((i) => i.name === 'three.png')?.made?.card, 3);
});

test('structure: results of two removed cards are not versions of each other, and cards without their photo stay versions', async () => {
  const { library, projects } = setup(), id = await workflow(library);
  await library.remove([await id('one'), await id('two')]);
  const [p] = await projects();
  assert.equal(drawn(p.tree), 'photo(lines1 lines2)');
  for (const i of p.items) assert.equal(versionsOf(p.items, i).length, 1);

  const other = setup();
  await other.library.keep({ source: file('photo'), file: file('v1'), made: card(0, '1') });
  await other.library.keep({ source: file('photo'), file: file('v2'), made: card(0, '2'), version: true });
  await other.library.remove([(await other.projects())[0].id]);
  const [q] = await other.projects();
  assert.deepEqual(versionsOf(q.items, q.items[0]).map((i) => i.name), ['v2.png', 'v1.png']);
});

test('structure: a backup brings back the branches, also in a library that has forgotten them', async () => {
  const saved = setup();
  await workflow(saved.library);
  const items = await saved.library.items(), names = (/** @type {string[]} */ list) => items.filter((i) => list.includes(i.name.replace('.png', ''))).map((i) => i.id);
  const load = async (/** @type {any} */ library) => {
    let moved = 0;
    /** @type {any[]} */ let undo = [];
    for (const i of items) { const r = await library.restore(i, await saved.library.file(i.id)); moved += r.moved; undo = [...r.undo, ...undo]; }
    return { moved, undo };
  };
  for (const [gone, left, moved] of /** @type {[string[], string, number][]} */ ([[['photo'], 'one(lines1) two(lines2)', 2], [['one'], 'photo(two(lines2) lines1)', 1], [['photo', 'one'], 'two(lines2) lines1', 2]])) {
    for (const forgotten of [false, true]) {
      const { library, stores, state, projects } = setup();
      await workflow(library);
      await library.remove(names(gone));
      state.time += 2 * 3600e3;
      await library.purge();
      if (forgotten) for (const [k, { origin: _, ...i }] of stores.items) stores.items.set(k, i); // as before 0.15.0
      assert.equal(drawn((await projects())[0].tree), left);
      const before = await library.items(), done = await load(library);
      assert.equal(done.moved, moved, `${gone} ${forgotten}`);
      const [p] = await projects(), under = (/** @type {string} */ name) => p.items.find((i) => i.id === p.items.find((x) => x.name === name)?.parent)?.name;
      assert.deepEqual(['one.png', 'two.png', 'lines1.png', 'lines2.png'].map(under), ['photo.png', 'photo.png', 'one.png', 'two.png']);
      assert.ok(p.items.every((i) => !i.origin));
      assert.equal((await load(library)).moved, 0);
      await library.undo(done.undo);
      assert.deepEqual(await library.items(), before);
    }
  }
});

test('structure: a backup never makes a circle', async () => {
  const { library, projects } = setup();
  await library.keep({ source: file('photo'), file: file('one'), made: card(0, '1') });
  await library.keep({ source: file('one'), file: file('lines'), made: { app: 'lineart', key: 'l' } });
  const [photo, one, lines] = ['photo', 'one', 'lines'].map((n) => n);
  const items = await library.items(), by = (/** @type {string} */ n) => /** @type {any} */ (items.find((i) => i.name === `${n}.png`));
  assert.equal((await library.restore({ ...by(one), parent: by(lines).id }, file(one))).moved, 0);
  assert.equal(drawn((await projects())[0].tree), `${photo}(${one}(${lines}))`);
});

test('tags: of the project on all its pictures, also later ones; of one picture only there, but on its next version', async () => {
  const { library, projects } = setup();
  const source = file('photo'), { id } = await library.keep({ source, file: file('one'), made: card(0, 'a') });
  const photo = (await projects())[0].id;
  await library.tag({ project: photo }, { add: ['gift', 'Gift'] });
  await library.tag({ picture: id }, { add: ['Fire'] });
  await library.keep({ source, file: file('one b'), made: card(0, 'b') }); // in the place of the first
  await library.keep({ source, file: file('one c'), made: card(0, 'c'), version: true });
  await library.keep({ source, file: file('two'), made: card(200, 'a') });
  const [p] = await projects();
  assert.deepEqual([p.tags, p.items.map((i) => i.tags)], [['gift'], p.items.map(() => ['gift'])]);
  assert.deepEqual(p.items.map((i) => [i.name, i.ownTags]), [['photo.png', undefined], ['one b.png', ['Fire']], ['one c.png', ['Fire']], ['two.png', undefined]]);
  await library.tag({ project: photo }, { remove: ['GIFT'] });
  assert.deepEqual((await projects())[0].tags, []);
});

test('tags: rename, merge and remove, also on removed pictures; undo', async () => {
  const { library, projects } = setup();
  const a = await library.add(file('a')), b = await library.add(file('b'));
  await library.tag({ project: a.id }, { add: ['gift', 'holo'] });
  await library.tag({ project: b.id }, { add: ['gift'] });
  const removed = await library.remove([b.id]);
  const back = await library.retag('gift', 'present');
  assert.deepEqual((await library.items()).map((i) => i.tags), [['holo', 'present'], ['present']]);
  await library.retag('present', 'holo');
  assert.deepEqual((await library.items()).map((i) => i.tags), [['holo'], ['holo']]);
  await library.undo(back);
  assert.deepEqual((await library.items()).map((i) => i.tags), [['gift', 'holo'], ['gift']]);
  await library.retag('gift', null);
  await library.undo(removed.map((w) => ({ ...w, value: { ...w.value, tags: ['x'] } })));
  assert.equal((await projects()).length, 2);
});

test('tags: the search needs all on one picture, which also has those of what it was made from; order by tags', async () => {
  const { library, projects } = setup();
  const source = file('photo'), one = file('one');
  const { id } = await library.keep({ source, file: one, made: card(0, 'a') }), two = await library.keep({ source, file: file('two'), made: card(200, 'a') });
  const printed = await library.keep({ source: one, file: file('bleed'), made: bleed() });
  await library.add(file('card #5'));
  let [p, other] = await projects();
  await library.tag({ project: p.id }, { add: ['gift'] });
  await library.tag({ picture: id }, { add: ['Fire'] });
  await library.tag({ picture: two.id }, { add: ['Full Art'] });
  [p, other] = await projects();
  const keys = new Set(['gift', 'fire', 'full-art']), found = (/** @type {string} */ t) => [p, other].filter((x) => matches(x, t, keys)).map((x) => x.head.name);
  for (const text of ['#fire', '#fu', '#fire #gift', 'full art', '#full-art photo']) assert.deepEqual(found(text), ['photo.png'], text);
  assert.deepEqual(found('#fire #full-art'), []);
  for (const text of ['-#fire', '-#gift', '#5']) assert.deepEqual(found(text), ['card #5.png'], text);
  assert.equal(found('#').length, 2);
  assert.deepEqual([...picturesWith(p, [{ key: 'fire', exact: true }])], [id, printed.id]);
  assert.deepEqual(sorted([other, p], 'tags').map((x) => x.head.name), ['photo.png', 'card #5.png']);
});

test('tags: a backup fills in what is missing, for the whole project, and replaces nothing', async () => {
  const from = setup(), to = setup(), source = file('photo');
  const { id } = await from.library.keep({ source, file: file('one'), made: card(0, 'a') });
  const photo = (await from.projects())[0].id;
  await from.library.tag({ project: photo }, { add: ['gift'] });
  await from.library.tag({ picture: id }, { add: ['Fire'] });
  await to.library.keep({ source, file: file('one'), made: card(0, 'a') });
  await to.library.keep({ source, file: file('two'), made: card(200, 'a') });
  const load = async () => { let undo = /** @type {any[]} */ ([]); for (const i of await from.library.items()) undo = [...(await to.library.restore(i, /** @type {File} */ (await from.library.file(i.id)))).undo, ...undo]; return undo; };
  const undo = await load(), now = async () => (await to.projects())[0].items.map((i) => [i.tags, i.ownTags]);
  assert.deepEqual(await now(), [[['gift'], undefined], [['gift'], ['Fire']], [['gift'], undefined]]);
  await to.library.undo(undo);
  assert.deepEqual((await to.projects())[0].tags, []);
  await to.library.tag({ project: photo }, { add: ['mine'] });
  await load();
  assert.deepEqual((await to.projects())[0].tags, ['mine']);
});
