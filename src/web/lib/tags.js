// @ts-check
/* Tags of the library (plan 55, docs/library.md). The pictures carry only the names (`tags` of the project, `ownTags` of one
 * picture, library.js), so that a backup can be read and a tag survives without its definition. Colour and description are
 * in localStorage, one list for all. Here: what is the same tag, searching, suggesting, and colours. No DOM.
 */
import { difference, hexOf, lab, rgbOf } from './color-stats.js';
import { wordOf, WORDS } from './tag-words.js';

/** @typedef {{name: string, color: string, description: string, created: string}} Tag color: #rrggbb */
/** @typedef {{format: number, tags: Tag[]}} Tags as they are stored and saved in a backup */
/** @typedef {Tag & {key: string, projects: number, pictures: number}} Listed projects: with this tag themselves; pictures: with it as their own */
/** @typedef {{words: string[], include: {key: string, exact: boolean}[], exclude: string[]}} Search */
/** What is needed of a project. @typedef {{tags: string[], items: {ownTags?: string[]}[]}} Tagged */

const KEY = 'cs.tags', FORMAT = 1;
const LONGEST_TAG = 40, LONGEST_TEXT = 300, MOST = 30; // characters, and tags of a project or a picture

/** Chosen to differ on the dark surface; the closest two are blue and violet. @type {Record<string, string>} */
const TAG_COLORS = { red: '#e5484d', orange: '#f0852d', yellow: '#ecc833', lime: '#a5cc3c', green: '#3da35a', teal: '#26b5a5', 'sky blue': '#58bdf0', blue: '#4f76e8', violet: '#9168ee', magenta: '#cf4fc0', pink: '#f7a1bd', brown: '#a87650' };

// ==========================================================================
// Section: names — what is the same tag
// ==========================================================================

/** For searching: "Pokémon" and "pokemon" are the same. @param {string} text */
const plain = (text) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

/** A name as it is kept, '' if nothing is left of it. @param {any} name */
const cleanName = (name) => (typeof name === 'string' ? name.replace(/[#,\p{Cc}]+/gu, ' ').replace(/\s+/g, ' ').trim().slice(0, LONGEST_TAG).trim() : '');

/** Two names with the same key are the same tag; `#key` is how it is searched. @param {string} name */
const tagKey = (name) => plain(cleanName(name)).replace(/ /g, '-');

const byName = (/** @type {string} */ a, /** @type {string} */ b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });

/** Names of an item or a file, without what is none, each once, A–Z. @param {any} raw @returns {string[]} */
function cleanTags(raw) {
  /** @type {Map<string, string>} */ const all = new Map();
  for (const name of (Array.isArray(raw) ? raw : []).map(cleanName)) if (tagKey(name) && !all.has(tagKey(name))) all.set(tagKey(name), name);
  return [...all.values()].slice(0, MOST).sort(byName);
}

/** @param {string[] | undefined} tags @param {{add?: string[], remove?: string[]}} change @returns {string[] | undefined} undefined: none are left */
function withTags(tags = [], { add = [], remove = [] }) {
  const gone = new Set(remove.map(tagKey)), there = new Set(tags.map(tagKey));
  const out = cleanTags([...tags.filter((t) => !gone.has(tagKey(t))), ...add.filter((t) => !there.has(tagKey(t)) || gone.has(tagKey(t)))]);
  return out.length ? out : undefined;
}

/** Another name for a tag, or null to take it off. If the other one is there too, one is left. @param {string[] | undefined} tags @param {string} from key @param {string | null} to */
const renamed = (tags, from, to) => (tags?.some((t) => tagKey(t) === from) ? withTags(tags, { remove: [from], add: to ? [to] : [] }) : tags);

/** The names of the tags of a project, and of its pictures. @param {Tagged} project */
const allTags = (project) => cleanTags([...project.items.flatMap((i) => i.ownTags || []), ...project.tags]);

// ==========================================================================
// Section: search — "#full-art -#gift holo"
// ==========================================================================

/**
 * What was typed. `#…` is a tag if there is one that begins like that, and the whole name beats a beginning. Otherwise it is
 * text, so that a file "card #5" is still found. `-#…` counts once the name is complete.
 * @param {string} text @param {Set<string>} keys of all tags @returns {Search}
 */
function parseSearch(text, keys) {
  /** @type {Search} */ const out = { words: [], include: [], exclude: [] };
  for (const word of plain(text).split(/\s+/).filter(Boolean)) {
    const [, minus, key] = /^(-?)#(.*)$/.exec(word) || [], begins = key !== undefined && [...keys].some((k) => k.startsWith(key));
    if (!begins) out.words.push(word);
    else if (minus) { if (keys.has(key)) out.exclude.push(key); }
    else if (key) out.include.push({ key, exact: keys.has(key) });
  }
  return out;
}

/** @param {Set<string>} keys of a picture @param {Search['include']} include */
const hasAll = (keys, include) => include.every(({ key, exact }) => (exact ? keys.has(key) : [...keys].some((k) => k.startsWith(key))));

/** The word at the end of the search, if it may become a tag: what stands before it, and what it is so far. @param {string} text @returns {{before: string, minus: string, key: string} | null} */
function openTag(text) {
  const found = /^(.*\s)?(-?)#(\S*)$/s.exec(text);
  return found && { before: found[1] || '', minus: found[2], key: plain(found[3]) };
}

/** Put a tag into the search, or take it out if it is there. @param {string} text @param {string} key */
function toggledSearch(text, key) {
  const words = text.split(/\s+/).filter(Boolean), rest = words.filter((w) => plain(w) !== `#${key}`);
  return (rest.length < words.length ? rest : [...rest, `#${key}`]).join(' ');
}

// ==========================================================================
// Section: suggestions
// ==========================================================================

/** All tags, the defined ones and those that only a project has, the most used first. @param {Tag[]} defined @param {Tagged[]} projects @returns {Listed[]} */
function listTags(defined, projects) {
  /** @type {Map<string, Listed>} */ const all = new Map(defined.map((t) => [tagKey(t.name), { ...t, key: tagKey(t.name), projects: 0, pictures: 0 }]));
  /** @param {string} name @param {'projects' | 'pictures'} where */
  const add = (name, where) => {
    const key = tagKey(name), tag = all.get(key) || { name, color: fallbackColor(name), description: '', created: '', key, projects: 0, pictures: 0 };
    all.set(key, { ...tag, [where]: tag[where] + 1 });
  };
  for (const project of projects) {
    for (const name of project.tags) add(name, 'projects');
    for (const item of project.items) for (const name of item.ownTags || []) add(name, 'pictures');
  }
  return [...all.values()].sort((a, b) => b.projects + b.pictures - a.projects - a.pictures || byName(a.name, b.name));
}

/** Whether two words differ by at most one letter that is missing, added or another one. @param {string} a @param {string} b */
function almost(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  const [x, y] = a.length >= b.length ? [a, b] : [b, a];
  return x.slice(i + 1) === y.slice(x.length > y.length ? i : i + 1);
}

/**
 * The tags that fit what was typed, the best first: the name begins with it, a word in it does, it is somewhere in it, or it
 * is the same but for a letter, a space or a hyphen. @template {{key: string}} T @param {T[]} tags in the order among equals @param {string} text @returns {T[]}
 */
function ranked(tags, text) {
  const typed = tagKey(text), loose = typed.replace(/-/g, '');
  if (!typed) return tags;
  const rank = (/** @type {string} */ key) => (key.startsWith(typed) ? 0 : key.includes(`-${typed}`) ? 1 : key.includes(typed) ? 2
    : loose.length >= 4 && almost(key.replace(/-/g, ''), loose) ? 3 : 4);
  return tags.map((tag) => ({ tag, n: rank(tag.key) })).filter(({ n }) => n < 4).sort((a, b) => a.n - b.n).map(({ tag }) => tag);
}

/** Tags that other projects have together with these, the most frequent first. @param {string[]} keys @param {Tagged[]} projects @returns {string[]} keys */
function together(keys, projects) {
  /** @type {Map<string, number>} */ const counts = new Map(), own = new Set(keys);
  for (const project of projects) {
    const all = allTags(project).map(tagKey), shared = all.filter((k) => own.has(k)).length;
    if (shared) for (const k of all) if (!own.has(k)) counts.set(k, (counts.get(k) || 0) + shared);
  }
  return [...counts].sort((a, b) => b[1] - a[1] || byName(a[0], b[0])).map(([k]) => k);
}

/** Names of the word list that fit what was typed and are no tag yet. @param {string} text @param {Set<string>} keys of all tags @param {number} [most] */
const newWords = (text, keys, most = 3) => (tagKey(text).length < 2 ? [] : ranked(WORDS.map((w) => ({ key: tagKey(w.name), name: w.name })).filter((w) => !keys.has(w.key)), text).slice(0, most).map((w) => w.name));

// ==========================================================================
// Section: colours
// ==========================================================================

const isColor = (/** @type {any} */ v) => typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v);
/** How different two colours look, see `difference`. @param {string} a @param {string} b */
const distance = (a, b) => difference(lab(...rgbOf(a)), lab(...rgbOf(b)));

/** The colour of a tag that has none: always the same for a name. @param {string} name */
function fallbackColor(name) {
  const colors = Object.values(TAG_COLORS), known = wordOf(tagKey(name))?.color;
  return known ? TAG_COLORS[known] : colors[[...tagKey(name)].reduce((n, c) => (n * 31 + (c.codePointAt(0) || 0)) % 9973, 7) % colors.length];
}

/** The colour for a new tag: what the word list says, else one that is used least, and of those the one farthest from all in use. @param {string} name @param {string[]} used */
function suggestedColor(name, used) {
  const known = wordOf(tagKey(name))?.color;
  if (known) return TAG_COLORS[known];
  const count = (/** @type {string} */ c) => used.filter((u) => u === c).length, far = (/** @type {string} */ c) => Math.min(Infinity, ...used.filter((u) => u !== c).map((u) => distance(u, c)));
  return Object.values(TAG_COLORS).map((c) => ({ c, n: count(c), d: far(c) })).sort((a, b) => a.n - b.n || (a.d === b.d ? 0 : b.d - a.d))[0].c;
}

const SURFACE = '#2b2e36', TINT = 0.24, CONTRAST = 4.5; // the lightest surface that a chip stands on, --color-surface-2; TINT as in library.css
/** @param {number[]} rgb */
const luminance = (rgb) => rgb.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
/** As in WCAG, 1 to 21. @param {number[]} a @param {number[]} b */
function contrast(a, b) { const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); }
const mixed = (/** @type {number[]} */ a, /** @type {number[]} */ b, /** @type {number} */ share) => a.map((v, i) => Math.round(v * share + b[i] * (1 - share)));

/** The colour of the text on a chip: that of the tag, lightened until it can be read. @param {string} color @returns {{text: string, contrast: number}} */
function readable(color) {
  const own = rgbOf(color), ground = mixed(own, rgbOf(SURFACE), TINT);
  let text = /** @type {number[]} */ (own);
  for (let white = 0; white <= 1 && contrast(text, ground) < CONTRAST; white += 0.05) text = mixed([255, 255, 255], own, white);
  return { text: hexOf(/** @type {[number, number, number]} */ (text)), contrast: contrast(text, ground) };
}

// ==========================================================================
// Section: store — localStorage, shared with the other tabs
// ==========================================================================

/** @param {any} raw from the storage or a backup @returns {Tags} rejects a newer format */
function cleanDefinitions(raw) {
  if (!raw || !Array.isArray(raw.tags)) return { format: FORMAT, tags: [] };
  if (raw.format > FORMAT) throw new Error('the tags were saved by a newer version of the app');
  /** @type {Map<string, Tag>} */ const tags = new Map();
  for (const t of raw.tags) {
    const name = cleanName(t?.name), key = tagKey(name);
    if (!key || tags.has(key)) continue;
    const created = typeof t.created === 'string' && Number.isFinite(Date.parse(t.created)) ? new Date(t.created).toISOString() : '';
    tags.set(key, { name, color: isColor(t.color) ? t.color.toLowerCase() : fallbackColor(name), description: typeof t.description === 'string' ? t.description.trim().slice(0, LONGEST_TEXT) : '', created });
  }
  return { format: FORMAT, tags: [...tags.values()] };
}

/** Those of a backup on top of those that are here: nothing is replaced, only a missing description is filled in. @param {Tag[]} here @param {Tag[]} more @returns {{tags: Tag[], added: number, filled: number, known: number}} */
function mergedTags(here, more) {
  const tags = new Map(here.map((t) => [tagKey(t.name), t])), out = { added: 0, filled: 0, known: 0 };
  for (const t of more) {
    const key = tagKey(t.name), own = tags.get(key), fill = !!own && !own.description && !!t.description;
    if (!own) tags.set(key, t); else if (fill) tags.set(key, { ...own, description: t.description });
    out[!own ? 'added' : fill ? 'filled' : 'known']++;
  }
  return { tags: [...tags.values()], ...out };
}

/** @param {Pick<Storage, 'getItem' | 'setItem'>} [storage] of the tests */
function createTagStore(storage) {
  const place = () => storage || localStorage;
  const store = {
    /** Read each time, so that nothing of another tab is overwritten. @returns {Tag[]} */
    get tags() { try { return cleanDefinitions(JSON.parse(place().getItem(KEY) || 'null')).tags; } catch { return []; } },
    /** Throws if the browser cannot keep it. @param {Tag[]} tags */
    set(tags) {
      let raw = null;
      try { raw = JSON.parse(place().getItem(KEY) || 'null'); } catch { /* damaged or no storage: the next line tells */ }
      if (raw?.format > FORMAT) throw new Error('the tags here are from a newer version of the app; reload the page');
      try { place().setItem(KEY, JSON.stringify({ format: FORMAT, tags })); } catch { throw new Error('this browser has no room for it, or allows no storage'); }
    },
    /** Put these definitions in the place of those with these keys: also how a change is taken back. @param {string[]} keys @param {Tag[]} tags */
    replace(keys, tags) {
      const gone = new Set([...keys, ...tags.map((t) => tagKey(t.name))]);
      store.set([...store.tags.filter((t) => !gone.has(tagKey(t.name))), ...tags]);
    },
  };
  return store;
}

export {
  allTags, cleanDefinitions, cleanName, cleanTags, contrast, createTagStore, distance, fallbackColor, hasAll, isColor, listTags, LONGEST_TAG, LONGEST_TEXT, mergedTags, MOST, newWords, openTag, parseSearch, plain,
  ranked, readable, renamed, suggestedColor, TAG_COLORS, tagKey, toggledSearch, together, withTags,
};
