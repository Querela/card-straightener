// Tags (src/web/lib/tags.js, tag-words.js), without a browser. On the pictures: library.test.js.
import test from 'node:test';
import assert from 'node:assert/strict';

import {
  cleanDefinitions, cleanName, cleanTags, createTagStore, distance, fallbackColor, listTags, mergedTags, newWords, openTag, parseSearch, ranked, readable, renamed, suggestedColor, TAG_COLORS, tagKey, toggledSearch, together, withTags,
} from '../../src/web/lib/tags.js';
import { WORDS } from '../../src/web/lib/tag-words.js';

/** @param {string} name @param {any} [more] @returns {any} */
const tag = (name, more = {}) => ({ name, color: '#e5484d', description: '', created: '', ...more });
/** @param {string[]} tags @param {string[]} [own] of its picture */
const project = (tags, own) => ({ tags, items: [own ? { ownTags: own } : {}] });

test('names: what is the same tag, and what a name may hold', () => {
  assert.deepEqual(['Full Art', ' full  art ', '#full art', 'Pokémon'].map(tagKey), ['full-art', 'full-art', 'full-art', 'pokemon']);
  assert.equal(cleanName('a,b#c\n'), 'a b c');
  assert.equal(cleanName('x'.repeat(99)).length, 40);
  assert.deepEqual(cleanTags(['b', 'A', 'a', '', '#', null, 3, 'Gift 10', 'gift 9']), ['A', 'b', 'gift 9', 'Gift 10']);
  assert.deepEqual(cleanTags('gift'), []);
});

test('changing: add, remove, rename; a second tag of the same name is merged', () => {
  assert.deepEqual(withTags(['gift'], { add: ['Gift', 'holo'] }), ['gift', 'holo']);
  assert.equal(withTags(['gift'], { remove: ['GIFT'] }), undefined);
  assert.deepEqual(renamed(['gift', 'holo'], 'gift', 'Gift'), ['Gift', 'holo']);
  assert.deepEqual(renamed(['gift', 'holo'], 'gift', 'holo'), ['holo']);
  assert.equal(renamed(['gift'], 'gift', null), undefined);
  const same = ['holo'];
  assert.equal(renamed(same, 'gift', 'x'), same);
});

test('search: whole names, beginnings, what to leave out, and text that only looks like a tag', () => {
  const keys = new Set(['full-art', 'full-art-trainer', 'gift']), of = (/** @type {string} */ text) => parseSearch(text, keys);
  assert.deepEqual(of('#Full-Art  Foto -#gift'), { words: ['foto'], include: [{ key: 'full-art', exact: true }], exclude: ['gift'] });
  assert.deepEqual(of('#fu'), { words: [], include: [{ key: 'fu', exact: false }], exclude: [] });
  for (const typing of ['#', '-#', '-#gi', '']) assert.deepEqual(of(typing), { words: [], include: [], exclude: [] }, typing);
  assert.deepEqual(of('card #5').words, ['card', '#5']);
  assert.deepEqual(parseSearch('#', new Set()).words, ['#']);
});

test('search field: the tag that is being typed, and switching one on and off', () => {
  assert.deepEqual(openTag('foto -#Fu'), { before: 'foto ', minus: '-', key: 'fu' });
  assert.equal(openTag('#gift foto'), null);
  assert.equal(openTag('a#b'), null);
  assert.equal(toggledSearch('foto', 'gift'), 'foto #gift');
  assert.equal(toggledSearch('#Gift  foto', 'gift'), 'foto');
});

test('list: projects and pictures with the tag are counted each for itself; also tags without a definition, and unused ones', () => {
  const all = listTags([tag('Gift', { color: '#123456' }), tag('unused')], [project(['gift'], ['gift']), project([], ['holo', 'gift'])]);
  assert.deepEqual(all.map((t) => [t.name, t.key, t.projects, t.pictures]), [['Gift', 'gift', 1, 2], ['holo', 'holo', 0, 1], ['unused', 'unused', 0, 0]]);
  assert.deepEqual(all.map((t) => t.color), ['#123456', TAG_COLORS['sky blue'], '#e5484d']);
});

test('suggestions: beginning, word, inside, one letter off; tags that are used together; words that are no tag yet', () => {
  const tags = ['reverse holo', 'my full art', 'full art', 'artful', 'gift'].map((name) => ({ key: tagKey(name) }));
  const found = (/** @type {string} */ text) => ranked(tags, text).map((t) => t.key);
  assert.deepEqual(found('full'), ['full-art', 'my-full-art']);
  assert.deepEqual(found('art'), ['artful', 'my-full-art', 'full-art']);
  for (const typo of ['fullart', 'full arts', 'ful art']) assert.ok(found(typo).includes('full-art'), typo);
  assert.deepEqual(found('zzz'), []);
  assert.equal(found('').length, tags.length);
  assert.deepEqual(together(['gift'], [project(['gift', 'holo']), project(['gift'], ['holo', 'Fire']), project(['binder'])]), ['holo', 'fire']);
  assert.ok(newWords('full', new Set(['full-art'])).includes('full art trainer') && !newWords('full', new Set(['full-art'])).includes('full art'));
  assert.deepEqual(newWords('f', new Set()), []);
});

test('colours: differ from each other, readable on every chip, suggested by the word or the one farthest from those in use', () => {
  const all = Object.entries(TAG_COLORS);
  for (const [i, [a, x]] of all.entries()) for (const [b, y] of all.slice(i + 1)) assert.ok(distance(x, y) > 9, `${a}, ${b}: ${distance(x, y)}`);
  for (let n = 0; n < 4096; n += 7) { // also of an own colour
    const color = `#${[n >> 8, (n >> 4) & 15, n & 15].map((v) => v.toString(16).repeat(2)).join('')}`;
    assert.ok(readable(color).contrast >= 4.5, `${color}: ${readable(color).contrast}`);
  }
  assert.equal(suggestedColor('Fire', Object.values(TAG_COLORS)), TAG_COLORS.red);
  /** @type {string[]} */ const used = [];
  for (let i = 0; i < 12; i++) used.push(suggestedColor(`mine ${i}`, used));
  assert.equal(new Set(used).size, 12);
  assert.equal(fallbackColor('Mia'), fallbackColor('mia'));
});

test('word list: complete, each name once', () => {
  const keys = WORDS.flatMap((w) => w.keys);
  assert.deepEqual(keys.filter((k, i) => keys.indexOf(k) !== i), []);
  for (const w of WORDS) {
    assert.ok(TAG_COLORS[w.color] && w.text.endsWith('.') && w.text.length < 110, w.name);
    assert.deepEqual(w.keys.map(tagKey), w.keys, w.name);
    assert.equal(cleanName(w.name), w.name);
  }
});

test('definitions: what is damaged is left out, a newer list is not written over, a backup replaces nothing', () => {
  const raw = { format: 1, tags: [tag('Gift', { color: 'url(x)' }), tag('gift'), tag('#'), null, tag('holo', { color: '#ABCDEF', description: 5, created: 'never' })] };
  assert.deepEqual(cleanDefinitions(raw).tags, [tag('Gift', { color: TAG_COLORS.pink }), tag('holo', { color: '#abcdef' })]);
  assert.deepEqual(cleanDefinitions({ tags: 'x' }).tags, []);

  let text = '{broken';
  const store = createTagStore({ getItem: () => text, setItem: (_, v) => { text = v; } });
  assert.deepEqual(store.tags, []);
  store.set([tag('a'), tag('b')]);
  store.replace(['a'], [tag('c')]);
  assert.deepEqual(store.tags.map((t) => t.name), ['b', 'c']);
  text = '{"format":2,"tags":[]}';
  assert.throws(() => store.set([]), /newer version/);

  const here = [tag('gift', { color: '#111111' }), tag('holo', { description: 'mine' })];
  const merged = mergedTags(here, [tag('Gift', { description: 'theirs' }), tag('holo', { description: 'theirs' }), tag('new')]);
  assert.deepEqual([merged.added, merged.filled, merged.known], [1, 1, 1]);
  assert.deepEqual(merged.tags, [tag('gift', { color: '#111111', description: 'theirs' }), tag('holo', { description: 'mine' }), tag('new')]);
});
