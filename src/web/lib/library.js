// @ts-check
/* The library (docs/library.md): pictures that the user keeps in this browser, what was made from them, and
 * notes. IndexedDB holds the files; the annotations of the apps stay in localStorage by the hash of the picture
 * (storage.js) and are only read here. The apps work without it.
 *
 * First what follows from the items, as pure functions; then the library over a small database interface, so that the
 * tests need no browser; then IndexedDB and the preview pictures.
 */
import { differences } from './maker.js';
import { cardOf, overlappingCard, recordPicks } from './records.js';
import { countPoints, loadInfoAnswer, loadInfoEdits, loadLocal, localKey, sha256 } from './storage.js';
import { allTags, hasAll, parseSearch, plain, renamed, tagKey, withTags } from './tags.js';
import { CARD_RATIO } from './warp.js';

/** @typedef {'new' | 'progress' | 'finished'} Group */
/** @typedef {'picker' | 'bleed' | 'lineart' | 'info'} App */
/**
 * How a picture was made. key: the settings and annotations it came from, as text, to see whether they changed since;
 * kind: if an app makes several things from one picture, as the drawing and its colours; record: of the picker, as in
 * Save: JSON, with the outline and points of this card; card: its number in the photo; version: of this result, counted upwards;
 * label: what it is, below the picture ("3 mm bleed"); about: the settings in words ("302 dpi, rounded corners").
 * @typedef {{app: App, time: string, key: string, kind?: string, label?: string, about?: string, record?: any, card?: number, version?: number}} Made
 */
/**
 * @typedef {object} Item a picture in the library
 * @property {string} id SHA-256 of the file, so the same file is never there twice
 * @property {string} name @property {string} type @property {number} size @property {number} width @property {number} height
 * @property {string} added ISO time
 * @property {string} project the same for an original and everything made from it: the id of the original
 * @property {string | null} parent the picture it was made from; if that was removed, the next one above it that is there
 * @property {string} [origin] the picture it was made from, only while `parent` is another one: it goes back below it when it returns
 * @property {Made} [made] missing: it came from outside
 * @property {string} [opened] time it was last opened in an app
 * @property {string} [note] @property {string} [previousNote]
 * @property {boolean} [star] of the project: the same on all of its items, like `group`
 * @property {Group | null} [group] chosen by hand
 * @property {string[]} [tags] of the project: the same on all of its items, like `star`; the names as they are written (tags.js)
 * @property {string[]} [ownTags] only of this picture
 * @property {Attachment[]} [attached] JSON that came with it; used: an app has taken it over
 * @property {string} [removed] time; deleted for good later, see `purge`
 */
/** @typedef {{item: Item, children: Node[]}} Node */
/** @typedef {{picker?: {points: number, savedAt: string}, info?: {corrections: number, card?: string}}} Annotations card: the answer which card it is, in words */
/** @typedef {import('./records.js').Attached & {used?: boolean}} Attachment */
/** @typedef {{id: string, head: Item, items: Item[], tree: Node[], group: Group, star: boolean, tags: string[], changed: string}} Project */

// ==========================================================================
// Section: projects — what follows from the items
// ==========================================================================

/** @param {Item} a @param {Item} b */
const byAge = (a, b) => (a.added < b.added ? -1 : a.added > b.added ? 1 : 0);

/** What the apps have saved for a picture, by itself. @param {string} id @returns {Annotations} */
function annotationsOf(id) {
  /** @type {Annotations} */ const out = {};
  for (const card of [1, null]) { // the picker's autosaves without a backend: the first card, a new one
    const saved = loadLocal(localKey(id, card));
    const points = saved ? countPoints(saved) + Object.keys(saved.pinned || {}).length : 0;
    if (saved && points && (!out.picker || saved.savedAt > out.picker.savedAt)) out.picker = { points, savedAt: saved.savedAt || '' };
  }
  const corrections = Object.keys(loadInfoEdits(id) || {}).length;
  const answer = loadInfoAnswer(id), card = answer && (answer.card?.name ? `${answer.card.name} (${answer.card.id})` : { custom: 'custom card', artwork: 'artwork' }[/** @type {string} */ (answer.kind)]);
  if (corrections || card) out.info = { corrections, ...(card ? { card } : {}) };
  return out;
}

/** The picture that one was made from, whether it is here or not. @param {Item} item */
const originOf = (item) => item.origin ?? item.parent;

/** Whether a picture is another one or stands below it. @param {Item[]} items @param {string | null} id @param {string} top */
function isBelow(items, id, top) {
  const byId = new Map(items.map((i) => [i.id, i])), seen = new Set();
  for (let at = id; at && !seen.has(at); at = byId.get(at)?.parent ?? null) {
    if (at === top) return true;
    seen.add(at);
  }
  return false;
}

/** A picture with all that it was made from and all that was made from it, as ids. @param {Item[]} items @param {string} id */
const lineOf = (items, id) => new Set(items.filter((i) => isBelow(items, id, i.id) || isBelow(items, i.id, id)).map((i) => i.id));

/**
 * What was made from a picture that comes back, and moved up when it was removed: below it again. Only within its project,
 * as a picture that was added on its own is one of its own. @param {Item} item the one that comes back @param {Item[]} all
 */
const reunited = (item, all) => all.filter((i) => i.origin === item.id && i.project === item.project && !isBelow([...all.filter((x) => x.id !== item.id), item], item.id, i.id))
  .map(({ origin: _, ...i }) => ({ ...i, parent: item.id }));

/** The pictures as trees, the oldest first. @param {Item[]} items of one project @returns {Node[]} */
function treeOf(items) {
  /** @type {Map<string, Node>} */ const nodes = new Map([...items].sort(byAge).map((item) => [item.id, { item, children: [] }]));
  /** @type {Node[]} */ const roots = [];
  for (const node of nodes.values()) (nodes.get(node.item.parent || '')?.children || roots).push(node);
  return roots;
}

/**
 * The group follows from the work: a result makes a project finished, opening or annotating a picture puts it in progress.
 * JSON that only came along is no work. @param {Item[]} items @param {(id: string) => Annotations} annotations @returns {Group}
 */
function automaticGroup(items, annotations) {
  if (items.some((i) => i.made)) return 'finished';
  return items.some((i) => i.opened || Object.keys(annotations(i.id)).length) ? 'progress' : 'new';
}

/** @param {Item[]} items @param {(id: string) => Annotations} [annotations] @returns {Project[]} without what is removed */
function projectsOf(items, annotations = annotationsOf) {
  /** @type {Map<string, Item[]>} */ const all = new Map();
  for (const item of items) if (!item.removed) all.set(item.project, [...(all.get(item.project) || []), item]);
  return [...all].map(([id, own]) => {
    const tree = treeOf(own), head = tree[0].item;
    const times = own.flatMap((i) => [i.added, i.opened || '', annotations(i.id).picker?.savedAt || '']);
    return { id, head, items: own, tree, group: head.group || automaticGroup(own, annotations), star: !!head.star, tags: head.tags || [], changed: times.sort()[times.length - 1] };
  });
}

/** What still has to be done: "2 new, 1 in progress", '' if nothing. @param {Project[]} projects */
const waitingText = (projects) => /** @type {[Group, string][]} */ ([['new', 'new'], ['progress', 'in progress']])
  .map(([group, name]) => ({ n: projects.filter((p) => p.group === group).length, name })).filter(({ n }) => n).map(({ n, name }) => `${n} ${name}`).join(', ');

/**
 * The pictures that have all tags of a search. A picture has its own tags, those of the pictures that it was made from, and
 * those of the project, so the bleed of a card counts as that card. @param {Project} project @param {import('./tags.js').Search['include']} include @returns {Set<string>} ids
 */
function picturesWith({ items, tags }, include) {
  return new Set(items.filter((i) => hasAll(new Set([...tags, ...items.filter((x) => x.ownTags && isBelow(items, i.id, x.id)).flatMap((x) => x.ownTags || [])].map(tagKey)), include)).map((i) => i.id));
}

/**
 * A filter, no ranking: every word occurs somewhere in the names, notes and tags of the project, one picture has all the `#tags`,
 * and no `-#tag` is there, neither on the project nor on a picture.
 * @param {Project} project @param {string} text what was typed @param {Set<string>} [keys] of all tags of the library
 */
function matches(project, text, keys = new Set()) {
  const { words, include, exclude } = parseSearch(text, keys), tags = allTags(project), own = new Set(tags.map(tagKey));
  const all = plain([...project.items.map((i) => `${i.name}\n${i.note || ''}`), ...tags].join('\n'));
  return words.every((word) => all.includes(word)) && !exclude.some((key) => own.has(key)) && (!include.length || picturesWith(project, include).size > 0);
}

/** @typedef {'newest' | 'oldest' | 'name' | 'name-reversed' | 'tags'} Order */
/** By the last change, by the name of the original (numbers as numbers), or by the tags A–Z, without tags last and the newest first among equals. @param {Project[]} projects @param {Order} order */
function sorted(projects, order) {
  const name = (/** @type {Project} */ a, /** @type {Project} */ b) => a.head.name.localeCompare(b.head.name, undefined, { numeric: true, sensitivity: 'base' });
  const time = (/** @type {Project} */ a, /** @type {Project} */ b) => (a.changed < b.changed ? -1 : a.changed > b.changed ? 1 : 0);
  if (order === 'tags') {
    const key = new Map(projects.map((p) => [p.id, allTags(p).join('\n')])), of = (/** @type {Project} */ p) => key.get(p.id) || '';
    return [...projects].sort((a, b) => Number(!of(a)) - Number(!of(b)) || of(a).localeCompare(of(b), undefined, { numeric: true, sensitivity: 'base' }) || -time(a, b));
  }
  const by = order.startsWith('name') ? name : time, sign = order === 'newest' || order === 'name-reversed' ? -1 : 1;
  return [...projects].sort((a, b) => sign * by(a, b));
}

/** "today 14:20", "yesterday 9:05", "3 Dec 2026" in the time zone of the user. @param {string} iso @param {Date} [now] */
function when(iso, now = new Date()) {
  const at = new Date(iso);
  const day = (/** @type {Date} */ d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((day(now) - day(at)) / 864e5); // rounded: a day can have 23 or 25 hours
  const time = `${at.getHours()}:${String(at.getMinutes()).padStart(2, '0')}`;
  return days === 0 ? `today ${time}` : days === 1 ? `yesterday ${time}` : at.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

/** Upright and within 2 % of 63 : 88: probably a scan or a straightened card. @param {number} width @param {number} height */
const isCardShaped = (width, height) => Math.abs(width / height / CARD_RATIO - 1) <= 0.02;

// ==========================================================================
// Section: results and notes — what a change does to the items
// ==========================================================================

/** The outline of a picker record as points. @param {any} record @returns {{x: number, y: number}[] | null} */
const outline = (record) => (Array.isArray(record?.quad) && record.quad.length === 4 ? record.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] })) : null);

/**
 * The versions of a result, the newest first: of the same app and kind from the same picture; in a photo with several cards that of the same card,
 * which is the one whose outline overlaps by more than half. @param {Item[]} items @param {string | null} parent @param {Pick<Made, 'app' | 'kind' | 'record'>} made
 * @returns {Item[]}
 */
function earlierResults(items, parent, made) {
  let found = items.filter((i) => !i.removed && originOf(i) === parent && i.made?.app === made.app && i.made.kind === made.kind).sort(byAge).reverse();
  const quad = outline(made.record);
  if (quad) {
    const same = overlappingCard(quad, found.map((i) => i.made?.record));
    const card = same && found.find((i) => i.made?.record === same)?.made?.card;
    found = same ? found.filter((i) => i.made?.card === card) : [];
  }
  return found;
}

/** An item and the other versions of it, the newest first. @param {Item[]} items @param {Item} item */
const versionsOf = (items, item) => (!item.made || !originOf(item) ? [item] : items.filter((i) => !i.removed && originOf(i) === originOf(item)
  && i.made?.app === item.made?.app && i.made?.kind === item.made?.kind && cardOf(i.made) === cardOf(item.made)).sort(byAge).reverse());

/** The number of a version; it stays when an earlier one is removed. @param {Item[]} versions the newest first @param {Item} item */
const versionOf = (versions, item) => item.made?.version ?? versions.length - versions.findIndex((v) => v.id === item.id);

/** The same settings give the same picture: neither the output of the app nor its models have changed. Unknown counts as the same. @param {Pick<Made, 'app' | 'record'>} now @param {Made} then */
const sameMaker = (now, then) => !now.record?.maker || !differences(now.app, then.record?.maker, now.record.maker).length;

/**
 * Whether the result that an app shows now is in the library: as one of its versions, else changed since the newest. @param {Item[]} items @param {string | null} parent @param {Pick<Made, 'app' | 'kind' | 'record' | 'key'>} made
 * @param {string} [from] the version that the work started from, if the app knows it
 * @returns {{state: 'none' | 'same' | 'changed', item: Item | null, number: number, next: number, replace: boolean, used: boolean}}
 *   item: the same one or the newest, with its number; next: the number that a new version gets;
 *   replace: an update may take the place of the item. Only the newest one is replaced, and only if the work did not start
 *   from an earlier one and nothing was made from it (used): else both would no longer fit to what the user sees there
 */
function resultState(items, parent, made, from) {
  const found = earlierResults(items, parent, made), same = found.find((i) => i.made?.key === made.key && sameMaker(made, i.made)), item = same || found[0] || null;
  const used = !!item && items.some((i) => !i.removed && i.parent === item.id), earlier = found.slice(1).some((i) => i.id === from);
  return { state: same ? 'same' : item ? 'changed' : 'none', item, number: item ? versionOf(found, item) : 0,
    next: Math.max(0, ...found.map((i) => versionOf(found, i))) + 1, replace: !!item && !same && !used && !earlier, used };
}

/**
 * The points of a photo were changed after a card was made from it: the last ones that the picker saved have the outline
 * of the same card, and differ from every version of it. It is said of the newest only.
 * @param {Item} item @param {Item[]} [versions] the newest first
 */
function pointsChanged(item, versions = [item]) {
  const { made, parent } = item;
  if (item.id !== versions[0].id) return false;
  const quad = made?.app === 'picker' && outline(made.record);
  if (!made || !quad || !parent) return false;
  const picks = (/** @type {any} */ x) => JSON.stringify(recordPicks(x));
  return [1, null].some((card) => {
    const saved = loadLocal(localKey(parent, card));
    return !!saved && saved.savedAt > made.time && !!overlappingCard(quad, [saved]) && versions.every((v) => picks(saved) !== picks(v.made?.record));
  });
}

/**
 * A note as it is after a change. One visit to the field is one change, so the text that was there at its start is the
 * previous one, however often it was saved in between; a visit that changes nothing leaves the previous note.
 * @param {string} text @param {{note?: string, previousNote?: string}} start of the visit
 */
const withNote = (text, start) => (text === (start.note || '') ? { note: start.note, previousNote: start.previousNote } : { note: text, previousNote: start.note || '' });

/** Previous note: a second time swaps back. @param {{note?: string, previousNote?: string}} item */
const swappedNote = (item) => ({ note: item.previousNote || '', previousNote: item.note || '' });

// ==========================================================================
// Section: library — the pictures over a database
// ==========================================================================

/** @typedef {'items' | 'files' | 'thumbs'} Store */
/** @typedef {{store: Store, key: string, value?: any}} Write no value: delete */
/** @typedef {Write[]} Undo what `undo` writes to take a change back; it survives JSON, so another page can do it */
/**
 * What the library needs of a database. write: all or nothing
 * @typedef {{all: (store: Store) => Promise<any[]>, get: (store: Store, key: string) => Promise<any>, write: (writes: Write[]) => Promise<void>}} Database
 */
/** @typedef {{width: number, height: number, thumb: Blob}} Read */

/** The browser has no room for a picture. */
class LibraryFull extends Error {
  constructor() { super('the storage of the browser is full'); this.name = 'LibraryFull'; }
}

const KEEP_REMOVED = 3600e3; // ms that removed pictures can still be brought back, also from another tab

/**
 * @param {Database} db
 * @param {{read: (file: Blob) => Promise<Read>, storage?: StorageManager, now?: () => string, changed?: () => void}} deps
 *   read: size and preview of a picture, rejects what is none; storage: `navigator.storage`, which is missing on plain http;
 *   changed: after every change
 */
function createLibrary(db, { read, storage, now = () => new Date().toISOString(), changed = () => {} }) {
  /** @returns {Promise<Item[]>} also the removed ones */
  const items = () => db.all('items');

  /** Free bytes, null: unknown. @returns {Promise<number | null>} */
  async function free() {
    try {
      const { quota, usage } = (await storage?.estimate?.()) || {};
      return quota === undefined ? null : Math.max(0, quota - (usage || 0));
    } catch { return null; }
  }

  /** @param {Write[]} writes @returns {Promise<Undo>} */
  async function write(writes) {
    const before = await Promise.all(writes.map(async ({ store, key }) => ({ store, key, value: await db.get(store, key) })));
    try {
      await db.write(writes);
    } catch (err) {
      throw /** @type {any} */ (err)?.name === 'QuotaExceededError' ? new LibraryFull() : err;
    }
    changed();
    return before.filter((b) => b.store === 'items' || b.value === undefined); // a file that was there has the same content under its hash
  }

  /** @param {Item[]} list */
  const puts = (list) => list.map((item) => /** @type {Write} */ ({ store: 'items', key: item.id, value: item }));

  /**
   * The writes that bring a file in, or null if it is there already. A removed one comes back as it was, and what was made
   * from it goes below it again. @param {File} file @param {string} id @param {Partial<Item>} more @param {Item[]} all
   * @returns {Promise<{item: Item, moved: Item[], writes: Write[]} | null>}
   */
  async function incoming(file, id, more, all) {
    const old = all.find((i) => i.id === id);
    if (old && !old.removed) return null;
    const room = await free();
    if (room !== null && file.size > room) throw new LibraryFull();
    const { width, height, thumb } = await read(file);
    const { removed: _, ...back } = old || {};
    /** @type {Item} */ const item = { name: file.name || 'picture', added: now(), project: id, parent: null, ...back, ...more, id, type: file.type, size: file.size, width, height };
    const moved = reunited(item, all);
    return { item, moved, writes: [...puts([item, ...moved]), { store: 'files', key: id, value: new Blob([file], { type: file.type }) }, { store: 'thumbs', key: id, value: thumb }] };
  }

  /** @param {File} file */
  const hash = async (file) => sha256(await file.arrayBuffer());

  /** @type {Promise<any>} */ let last = Promise.resolve();
  /**
   * Changes run one after the other: each reads the items, then writes them, and one in between would be lost.
   * @template {any[]} A @template R @param {(...args: A) => Promise<R>} change @returns {(...args: A) => Promise<R>}
   */
  const inTurn = (change) => (...args) => {
    const run = last.then(() => change(...args));
    last = run.catch(() => {}); // its caller gets the error
    return run;
  };

  /** Change items as they are now. @param {string[]} ids @param {(item: Item) => Partial<Item>} change */
  async function patch(ids, change) {
    const found = (await items()).filter((i) => ids.includes(i.id));
    return write(puts(found.map((i) => ({ ...i, ...change(i) }))));
  }

  /** More JSON for a picture; the same record is not attached twice. @param {Item} item @param {Attachment[]} more */
  function joined({ attached = [] }, more) {
    const there = new Set(attached.map((a) => JSON.stringify(a.record)));
    return { attached: [...attached, ...more.filter((a) => !there.has(JSON.stringify(a.record)))] };
  }

  return {
    items,
    free,
    /** Ask the browser not to clear the storage by itself. @returns {Promise<boolean | null>} null: it cannot be asked */
    async persist() { try { return (await storage?.persist?.()) ?? null; } catch { return null; } },
    /** The file of a picture. @param {string} id @returns {Promise<File | null>} */
    async file(id) {
      const [item, blob] = await Promise.all([db.get('items', id), db.get('files', id)]);
      return item && !item.removed && blob ? new File([blob], item.name, { type: item.type }) : null;
    },
    /** @param {string} id @returns {Promise<Blob | null>} */
    thumb: async (id) => (await db.get('thumbs', id)) || null,

    /**
     * Add a picture from outside. JSON that belongs to it is attached, also if the picture was there before.
     * @returns {Promise<{id: string, known: boolean, undo: Undo}>}
     */
    add: inTurn(async (/** @type {File} */ file, /** @type {Attachment[]} */ attached = []) => {
      const id = await hash(file), all = await items();
      const fresh = await incoming(file, id, attached.length ? { attached } : {}, all);
      const undo = fresh ? await write(fresh.writes)
        : attached.length ? await patch([id], (i) => joined(i, attached)) : [];
      return { id, known: !fresh, undo };
    }),
    /** Attach JSON to pictures that are there. @returns {Promise<Undo>} */
    attach: inTurn((/** @type {Map<string, Attachment[]>} */ attached) => patch([...attached.keys()], (i) => joined(i, attached.get(i.id) || []))),

    /**
     * Keep what an app made.
     * Flow:
     * 1. The picture that it was made from is there too, else the project would have no beginning.
     * 2. The same file is there already: at most other settings gave the same picture, which are noted.
     * 3. A new result, with the number of its card if it is one of several, and the tags of the version before it.
     * 4. As an update it takes the place of the newest version, with its note and number, if that may be (`resultState`).
     * All of it is one write, so a full storage leaves nothing half done.
     * `version`: a new version in any case; `from`: the version that the work started from.
     * @returns {Promise<{id: string, state: 'same' | 'added' | 'updated', number: number, undo: Undo}>}
     */
    keep: inTurn(async (/** @type {{source: File, file: File, made: Omit<Made, 'time' | 'card' | 'version'>, version?: boolean, from?: string}} */ { source, file, made, version = false, from: started }) => {
      let all = await items();

      // 1. the source
      const parent = await hash(source), origin = await incoming(source, parent, {}, all);
      if (origin) all = all.map((i) => origin.moved.find((m) => m.id === i.id) || i);
      const from = origin?.item || /** @type {Item} */ (all.find((i) => i.id === parent));
      const writes = origin?.writes || [];

      // 2. already there
      const id = await hash(file), state = resultState(all, parent, made, started);
      const there = all.find((i) => i.id === id && !i.removed);
      if (there || id === parent) {
        if (there?.made && there.parent === parent && there.made.app === made.app && (there.made.key !== made.key || !sameMaker(made, there.made))) {
          writes.push(...puts([{ ...there, made: { ...there.made, ...made } }]));
        }
        return { id, state: 'same', number: state.number, undo: await write(writes) };
      }

      // 3. the new result
      const siblings = all.filter((i) => !i.removed && originOf(i) === parent && i.made?.app === made.app);
      const card = made.app === 'picker' && made.record ? state.item?.made?.card || Math.max(0, ...siblings.map((i) => cardOf(i.made))) + 1 : undefined;
      const earlier = version || !state.replace ? null : state.item, number = earlier ? state.number : state.next;
      const { star, group, project, tags } = from, ownTags = state.item?.ownTags;
      const result = await incoming(file, id, {
        name: file.name, added: now(), project, parent, star, group, tags, ...(ownTags ? { ownTags } : {}), made: { ...made, time: now(), version: number, ...(card ? { card } : {}) },
        ...(earlier ? { note: earlier.note, previousNote: earlier.previousNote } : {}),
      }, all);
      if (result) writes.push(...result.writes);

      // 4. in the place of the earlier one
      if (earlier) writes.push(...puts([{ ...earlier, removed: now() }]));
      return { id, state: earlier ? 'updated' : 'added', number, undo: await write(writes) };
    }),

    /**
     * Bring a picture of a backup in, after the one that it was made from.
     * Flow:
     * 1. It is here already: only a note and tags that are missing here and attached JSON are added. If it lost its place because the
     *    picture that it was made from was removed, the backup knows where it belongs: the same hash is the same file.
     * 2. Its place: below its parent, in the project that this one has here, with the star, group and tags of that project.
     * 3. The number of its card: the same outline is the same card, another one gets a number that is free here.
     * 4. The versions of a result are counted again if two have the same number now.
     * @returns {Promise<{state: 'same' | 'added', moved: number, undo: Undo}>} moved: pictures that were here and are back in
     *   their place; rejects if the picture is not the one that the item names
     */
    restore: inTurn(async (/** @type {Item} */ item, /** @type {File} */ file) => {
      const all = await items(), here = all.filter((i) => !i.removed), there = here.find((i) => i.id === item.id);
      const from = originOf(item), origin = here.find((i) => i.id === from);

      // 1. here already
      if (there) {
        const note = there.note || !item.note ? {} : { note: item.note, previousNote: there.previousNote };
        const more = joined(there, item.attached || []), ownTags = !there.ownTags && item.ownTags ? { ownTags: item.ownTags } : {};
        const news = 'note' in note || 'ownTags' in ownTags || more.attached.length > (there.attached || []).length;
        const tags = !there.tags && item.tags ? { tags: item.tags } : null; // of the project, so for all of its pictures
        const lost = !here.some((i) => i.id === there.parent);
        const back = !!there.made && !!origin && origin.project === there.project && there.parent !== origin.id
          && (lost || isBelow(here, origin.id, /** @type {string} */ (there.parent))) && !isBelow(here, origin.id, there.id);
        const place = back ? { parent: origin.id, origin: undefined } : there.made && lost && !there.origin && from && !origin ? { origin: from } : {};
        return { state: 'same', moved: back ? 1 : 0, undo: news || tags || 'origin' in place
          ? await patch([item.id, ...(tags ? all.filter((i) => i.project === there.project).map((i) => i.id) : [])], (i) => ({ ...tags, ...(i.id !== item.id ? {} : { ...(news ? { ...note, ...ownTags, ...more } : {}), ...place }) })) : [] };
      }
      if (await hash(file) !== item.id) throw new Error('damaged');

      // 2. its place
      const parent = origin || here.find((i) => i.id === item.parent), project = parent?.project || item.project;
      const { star, group, tags } = here.find((i) => i.project === project) || item;

      // 3. its card
      let { made } = item;
      if (made?.app === 'picker' && made.record && from) {
        const same = earlierResults(here, from, made)[0], taken = here.filter((i) => originOf(i) === from && i.made?.app === made?.app).map((i) => cardOf(i.made));
        made = { ...made, card: same ? same.made?.card : taken.includes(cardOf(made)) ? Math.max(...taken) + 1 : made.card };
      }
      const fresh = await incoming(file, item.id, { ...item, parent: parent?.id || null, origin: from && parent?.id !== from ? from : undefined, project, ...(star === undefined ? {} : { star }), ...(group === undefined ? {} : { group }), tags, ...(made ? { made } : {}) }, all);
      if (!fresh) return { state: 'same', moved: 0, undo: [] }; // not to be reached: it is not here

      // 4. its version
      const versions = versionsOf([...here, fresh.item], fresh.item), numbers = versions.map((v) => versionOf(versions, v));
      const again = new Set(numbers).size < numbers.length ? versions.map((v, i) => ({ ...v, made: { .../** @type {Made} */ (v.made), version: versions.length - i } })) : [];
      return { state: 'added', moved: fresh.moved.filter((i) => !i.removed).length, undo: await write([...fresh.writes, ...puts(again)]) };
    }),
    /** Take a change back. @param {Undo} writes */
    undo: inTurn(async (/** @type {Undo} */ writes) => { await db.write(writes); changed(); }),
    /** An app has opened it. */
    opened: inTurn((/** @type {string} */ id) => patch([id], () => ({ opened: now() }))),
    /** An app has taken over the attached JSON. */
    used: inTurn((/** @type {string} */ id, /** @type {App} */ app) => patch([id], (i) => ({ attached: (i.attached || []).map((a) => (a.app === app ? { ...a, used: true } : a)) }))),
    /** start: what was there when the field was entered */
    note: inTurn((/** @type {string} */ id, /** @type {string} */ text, /** @type {{note?: string, previousNote?: string}} */ start) => patch([id], () => withNote(text, start))),
    previousNote: inTurn((/** @type {string} */ id) => patch([id], swappedNote)),
    /** group null: automatic */
    project: inTurn(async (/** @type {string} */ project, /** @type {{star?: boolean, group?: Group | null}} */ change) =>
      patch((await items()).filter((i) => i.project === project).map((i) => i.id), () => change)),

    /** Tags of a project, or of one picture. Those that are there stay. @param {{project?: string, picture?: string}} of @param {{add?: string[], remove?: string[]}} change @returns {Promise<Undo>} */
    tag: inTurn(async (/** @type {{project?: string, picture?: string}} */ { project, picture }, /** @type {{add?: string[], remove?: string[]}} */ change) => (picture
      ? patch([picture], (i) => ({ ownTags: withTags(i.ownTags, change) }))
      : patch((await items()).filter((i) => i.project === project).map((i) => i.id), (i) => ({ tags: withTags(i.tags, change) })))),
    /** Another name for a tag everywhere, which also merges two, or null to remove it. Removed pictures too: they may come back. @param {string} from key @param {string | null} to @returns {Promise<Undo>} */
    retag: inTurn(async (/** @type {string} */ from, /** @type {string | null} */ to) => {
      const has = (/** @type {string[] | undefined} */ tags) => !!tags?.some((t) => tagKey(t) === from);
      return patch((await items()).filter((i) => has(i.tags) || has(i.ownTags)).map((i) => i.id), (i) => ({ tags: renamed(i.tags, from, to), ownTags: renamed(i.ownTags, from, to) }));
    }),

    /**
     * Remove pictures; what was made from them stays and moves up to the next one that is still there, but keeps its `origin`.
     * @returns {Promise<Undo>}
     */
    remove: inTurn(async (/** @type {string[]} */ ids) => {
      const all = await items(), byId = new Map(all.map((i) => [i.id, i]));
      /** @param {string | null} id @returns {string | null} */
      const standing = (id) => (id && ids.includes(id) ? standing(byId.get(id)?.parent ?? null) : id);
      return write(puts(all.flatMap((i) => /** @type {Item[]} */ (ids.includes(i.id) ? [{ ...i, removed: now() }]
        : i.parent && ids.includes(i.parent) ? [{ ...i, parent: standing(i.parent), origin: originOf(i) ?? undefined }] : []))));
    }),
    /** Delete for good what was removed some time ago. */
    purge: inTurn(async () => {
      const old = (await items()).filter((i) => i.removed && Date.parse(now()) - Date.parse(i.removed) > KEEP_REMOVED);
      if (old.length) await db.write(old.flatMap((i) => /** @type {Store[]} */ (['items', 'files', 'thumbs']).map((store) => ({ store, key: i.id }))));
      return old.length;
    }),
  };
}

// ==========================================================================
// Section: browser — IndexedDB and the preview pictures
// ==========================================================================

const NAME = 'cs-library';
const THUMB = 420; // px, the longer side: sharp in the details of the page too

/** @template T @param {IDBRequest<T>} request @returns {Promise<T>} */
const done = (request) => new Promise((resolve, reject) => { request.onsuccess = () => resolve(request.result); request.onerror = () => reject(request.error); });

/**
 * @param {boolean} [create] false: only if there is one already @returns {Promise<Database & {close: () => void}>} rejects if there is
 *   none, e.g. in some private windows
 */
async function openDatabase(create = true) {
  const request = indexedDB.open(NAME, 1);
  request.onupgradeneeded = () => {
    if (!create) { request.transaction?.abort(); return; } // nothing stays behind, and the request fails
    for (const store of ['items', 'files', 'thumbs']) request.result.createObjectStore(store);
  };
  const idb = await done(request);
  idb.onversionchange = () => idb.close(); // a newer version of the page in another tab
  return {
    close: () => idb.close(),
    all: (store) => done(idb.transaction(store).objectStore(store).getAll()),
    get: (store, key) => done(idb.transaction(store).objectStore(store).get(key)),
    write: (writes) => new Promise((resolve, reject) => {
      if (!writes.length) { resolve(); return; }
      const t = idb.transaction([...new Set(writes.map((w) => w.store))], 'readwrite');
      t.oncomplete = () => resolve();
      t.onabort = () => reject(t.error);
      for (const { store, key, value } of writes) if (value === undefined) t.objectStore(store).delete(key); else t.objectStore(store).put(value, key);
    }),
  };
}

/** Size and preview of a picture. @param {Blob} file @returns {Promise<Read>} */
async function readPicture(file) {
  const bitmap = await createImageBitmap(file);
  try {
    const { width, height } = bitmap, k = Math.min(1, THUMB / Math.max(width, height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * k));
    canvas.height = Math.max(1, Math.round(height * k));
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    // WebP keeps transparent corners; a browser that cannot write it gives a PNG
    const thumb = await /** @type {Promise<Blob | null>} */ (new Promise((resolve) => canvas.toBlob(resolve, 'image/webp', 0.85)));
    if (!thumb) throw new Error('the preview could not be made');
    return { width, height, thumb };
  } finally {
    bitmap.close();
  }
}

/**
 * The library of this address. @param {() => void} [onChange] something changed, here or in another tab
 * @param {boolean} [create] false: only if there is one already, else it rejects
 * @returns {Promise<ReturnType<typeof createLibrary>>}
 */
async function openLibrary(onChange = () => {}, create = true) {
  const db = await openDatabase(create);
  const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel(NAME);
  if (channel) channel.onmessage = onChange;
  return createLibrary(db, { read: readPicture, storage: navigator.storage, changed: () => { channel?.postMessage('changed'); onChange(); } });
}

/** @type {ReturnType<typeof createLibrary> | null} */ let own = null;
/**
 * The library for an app. Looking for a picture makes none: null if there is none, or if this browser allows none.
 * @param {true} [create] to keep something: rejects if that is not possible
 */
async function appLibrary(create) {
  try { own ||= await openLibrary(undefined, !!create); } catch (err) { if (create) throw err; }
  return own;
}

/** What is waiting in the library, for the other pages: '' also if there is none, which is not made by this. */
async function libraryWaiting() {
  try {
    const db = await openDatabase(false);
    try { return waitingText(projectsOf(await db.all('items'))); } finally { db.close(); }
  } catch {
    return '';
  }
}

export {
  waitingText, libraryWaiting, annotationsOf, projectsOf, lineOf, matches, picturesWith, sorted, isCardShaped, resultState, versionsOf, versionOf, pointsChanged, withNote, swappedNote, createLibrary, LibraryFull, openLibrary, appLibrary, readPicture, when,
};
