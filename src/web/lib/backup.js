// @ts-check
/* The backup of the library (docs/plans/37-library.md): a ZIP with a folder for each project, in it the pictures and what the
 * apps have saved for them as their normal JSON files, and library.json with everything else. Names from a ZIP are only text.
 */
import { appOf, recordPicks } from './records.js';
import { stem } from './warp.js';
import { createZip, readZip } from './zip.js';

/** @typedef {import('./library.js').Item} Item */
/** @typedef {{app: 'picker' | 'info', id: string, card: number | null, record: any}} Annotation what an app has saved for a picture, as a record; card: see `localKey` */
/** @typedef {{item: Item, read: () => Promise<File>}} Packed */

const FORMAT = 1, LIST = 'library.json';
const APPS = ['picker', 'bleed', 'lineart', 'info'];
const LARGEST_LIST = 200e6; // bytes of JSON that are read at most

// ==========================================================================
// Section: saving
// ==========================================================================

/** A name that every system can store. @param {string} name */
const safe = (name) => name.replace(/[\\/:*?"<>|\p{Cc}]/gu, '_').replace(/^\.+|[. ]+$/g, '').slice(0, 120) || 'picture';

/** Names that are used once, whatever their case: "a.png", "a (2).png". */
function createNames() {
  /** @type {Set<string>} */ const used = new Set();
  return (/** @type {string} */ folder, /** @type {string} */ name) => {
    const clean = safe(name), base = stem(clean), ending = clean.slice(base.length);
    let path = folder + clean;
    for (let n = 2; used.has(path.toLowerCase()); n++) path = `${folder}${base} (${n})${ending}`;
    used.add(path.toLowerCase());
    return path;
  };
}

/**
 * @param {Item[]} items without removed ones
 * @param {{file: (id: string) => Promise<File | null>, annotations: (item: Item) => Annotation[], progress?: (done: number) => void, now?: Date}} deps
 * @returns {Promise<Blob>} rejects with ZipTooLarge
 */
async function makeBackup(items, { file, annotations, progress = () => {}, now = new Date() }) {
  const zip = createZip(now), named = createNames();
  /** @type {Map<string, string>} */ const folders = new Map();
  /** @type {any[]} */ const listed = [], /** @type {any[]} */ saved = [];
  const heads = new Map(items.map((i) => [i.id, i]));
  for (const [i, item] of items.entries()) {
    progress(i);
    const picture = await file(item.id);
    if (!picture) continue; // removed meanwhile
    let folder = folders.get(item.project);
    if (!folder) folders.set(item.project, folder = `${named('', stem((heads.get(item.project) || item).name))}/`);
    const path = named(folder, item.name);
    await zip.add(path, picture);
    listed.push({ ...item, file: path });
    for (const { app, id, card, record } of annotations(item)) {
      const at = named(folder, `${stem(item.name)}${app === 'picker' ? '_corners' : '-info'}.json`);
      await zip.add(at, new Blob([JSON.stringify(record, null, 2)]));
      saved.push({ app, id, card, file: at });
    }
  }
  await zip.add(LIST, new Blob([JSON.stringify({ format: FORMAT, saved: now.toISOString(), items: listed, annotations: saved }, null, 2)]));
  return zip.finish();
}

// ==========================================================================
// Section: loading — nothing in the file is trusted
// ==========================================================================

const isId = (/** @type {any} */ v) => typeof v === 'string' && /^[0-9a-f]{64}$/.test(v);
const text = (/** @type {any} */ v) => (typeof v === 'string' ? v : undefined);
const time = (/** @type {any} */ v) => (typeof v === 'string' && Number.isFinite(Date.parse(v)) ? new Date(v).toISOString() : undefined);
const number = (/** @type {any} */ v) => (Number.isInteger(v) && v > 0 ? v : undefined);
const object = (/** @type {any} */ v) => (v && typeof v === 'object' && !Array.isArray(v) ? v : undefined);

/** Without the fields that are not there. @template {object} T @param {T} o @returns {T} */
const given = (o) => /** @type {T} */ (Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined)));

/** An item with the fields that it may have, or null. @param {any} raw @returns {Item | null} */
function cleanItem(raw) {
  if (!object(raw) || !isId(raw.id)) return null;
  const { made } = raw, added = time(raw.added) || new Date(0).toISOString();
  return given({
    id: raw.id, name: text(raw.name) || 'picture', type: /^image\/[\w.+-]+$/.test(raw.type) ? raw.type : '', size: 0, width: 0, height: 0, // from the picture itself
    added, opened: time(raw.opened), note: text(raw.note), previousNote: text(raw.previousNote), star: typeof raw.star === 'boolean' ? raw.star : undefined,
    group: ['new', 'progress', 'finished'].includes(raw.group) ? raw.group : undefined,
    project: isId(raw.project) ? raw.project : raw.id, parent: isId(raw.parent) ? raw.parent : null,
    ...(object(made) && APPS.includes(made.app) ? { made: given({ app: made.app, key: text(made.key) || '', time: time(made.time) || added, label: text(made.label), about: text(made.about), kind: text(made.kind),
      card: number(made.card), version: number(made.version), ...(object(made.record) ? { record: made.record } : {}) }) } : {}),
    ...(Array.isArray(raw.attached) ? { attached: raw.attached.filter((/** @type {any} */ a) => object(a) && appOf(a.record) === a.app).map((/** @type {any} */ a) => (
      { app: a.app, record: a.record, match: ['sha256', 'name'].includes(a.match) ? a.match : 'none', file: text(a.file), used: a.used === true || undefined })).map(given) } : {}),
  });
}

/** Every picture after the one that it was made from. @param {Packed[]} all */
function parentsFirst(all) {
  const left = new Map(all.map((p) => [p.item.id, p]));
  /** @type {Packed[]} */ const out = [];
  while (left.size) {
    const ready = [...left.values()].filter((p) => !left.has(p.item.parent || ''));
    if (!ready.length) { for (const p of left.values()) p.item.parent = null; continue; } // a circle
    for (const p of ready) { out.push(p); left.delete(p.item.id); }
  }
  return out;
}

/**
 * Look into a backup. The pictures are read one by one later.
 * @param {Blob} file @returns {Promise<{pictures: Packed[], annotations: (Annotation & {file: string})[], missing: number}>} rejects what is none;
 *   missing: pictures that are listed but not there
 */
async function openBackup(file) {
  const files = await readZip(file);
  const path = [...files.keys()].filter((p) => p === LIST || p.endsWith(`/${LIST}`)).sort((a, b) => a.length - b.length)[0]; // packed again it may be in a folder
  const entry = path === undefined ? null : files.get(path);
  if (!entry || entry.size > LARGEST_LIST) throw new Error('it holds no library');
  /** @param {string} p */
  const json = async (p) => { const f = files.get(p); return f && f.size <= LARGEST_LIST ? JSON.parse(await (await f.read()).text()) : null; };
  const list = await json(path), folder = path.slice(0, -LIST.length);
  if (!object(list) || !Array.isArray(list.items)) throw new Error('it holds no library');
  if (list.format > FORMAT) throw new Error('it was saved by a newer version of the app');

  /** @type {Packed[]} */ const pictures = [];
  let missing = 0;
  for (const raw of list.items) {
    const item = cleanItem(raw), picture = item && files.get(folder + raw.file);
    if (!item || !picture) { missing++; continue; }
    pictures.push({ item, read: async () => new File([await picture.read()], item.name, { type: item.type }) });
  }
  /** @type {(Annotation & {file: string})[]} */ const annotations = [];
  for (const raw of Array.isArray(list.annotations) ? list.annotations : []) {
    if (!object(raw) || !isId(raw.id)) continue;
    try {
      const record = await json(folder + raw.file), app = appOf(record);
      if (app && app === raw.app) annotations.push({ app, id: raw.id, card: number(raw.card) ?? null, record, file: String(raw.file).split('/').pop() || '' });
    } catch { /* one damaged file does not stop the others */ }
  }
  return { pictures: parentsFirst(pictures), annotations, missing };
}

// ==========================================================================
// Section: annotations — what the browser has against what the backup has
// ==========================================================================

/** @param {any} a @param {any} b records of the picker */
const samePicks = (a, b) => JSON.stringify(recordPicks(a)) === JSON.stringify(recordPicks(b));

/**
 * The newer points stay in the picker, the others become a choice there. mine: as `loadLocal` gives them
 * @param {any} mine @param {any} theirs a record of the backup @returns {'same' | 'theirs' | 'mine'}
 */
function newerPicks(mine, theirs) {
  if (!mine) return 'theirs';
  if (samePicks(mine, theirs)) return 'same';
  return (time(theirs.created) || '') > (time(mine.savedAt) || '') ? 'theirs' : 'mine';
}

export { makeBackup, newerPicks, openBackup };
