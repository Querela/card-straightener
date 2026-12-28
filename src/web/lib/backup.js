// @ts-check
/* The backup of the library (docs/library.md): a ZIP with a folder for each project, in it the pictures, what the apps have
 * saved for them as their normal JSON files, and project.json with everything else. A folder is complete by itself, so folders
 * can be deleted, renamed and put together by hand; library.json is only a table of contents. Names from a ZIP are only text.
 */
import { appOf, recordPicks } from './records.js';
import { stem } from './warp.js';
import { createZip, readZip } from './zip.js';

/** @typedef {import('./library.js').Item} Item */
/** @typedef {{app: 'picker' | 'info', id: string, card: number | null, record: any}} Annotation what an app has saved for a picture, as a record; card: see `localKey` */
/** @typedef {{item: Item, read: () => Promise<File>}} Packed */
/**
 * What is in a backup. missing: pictures that are listed but not there; gone: names of projects that library.json lists
 * but that are not there; unread: the project.json files that are damaged
 * @typedef {{pictures: Packed[], annotations: (Annotation & {file: string})[], missing: number, gone: string[], unread: string[]}} Opened
 */

const FORMAT = 2, LIST = 'library.json', PROJECT = 'project.json'; // format 1 (until 0.14): all projects in library.json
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
 * Flow:
 * 1. Every picture into the folder of its project, and the JSON of the apps beside it.
 * 2. project.json of each folder: what is said once for the project, then its pictures.
 * 3. library.json: which projects there are.
 * @param {Item[]} items without removed ones
 * @param {{file: (id: string) => Promise<File | null>, annotations: (item: Item) => Annotation[], progress?: (done: number) => void, now?: Date, version?: string | null}} deps
 *   version: of the app
 * @returns {Promise<Blob>} rejects with ZipTooLarge
 */
async function makeBackup(items, { file, annotations, progress = () => {}, now = new Date(), version }) {
  const zip = createZip(now), named = createNames(), head = given({ format: FORMAT, version: version || undefined, saved: now.toISOString() });
  /** @type {Map<string, {folder: string, name: string, star?: boolean, group?: Item['group'], pictures: any[]}>} */ const projects = new Map();
  const heads = new Map(items.map((i) => [i.id, i]));
  const json = (/** @type {any} */ value) => new Blob([JSON.stringify(value, null, 2)]);
  named('', LIST); // no folder gets this name

  // 1. the pictures
  for (const [i, item] of items.entries()) {
    progress(i);
    const picture = await file(item.id);
    if (!picture) continue; // removed meanwhile
    const { project: id, star, group, ...own } = item;
    let project = projects.get(id);
    if (!project) {
      const name = (heads.get(id) || item).name;
      projects.set(id, project = { folder: `${named('', stem(name))}/`, name, star, group, pictures: [] });
      named(project.folder, PROJECT);
    }
    const { folder } = project, path = named(folder, item.name), /** @type {any[]} */ saved = [];
    await zip.add(path, picture);
    for (const { app, card, record } of annotations(item)) {
      const at = named(folder, `${stem(item.name)}${app === 'picker' ? '_corners' : '-info'}.json`);
      await zip.add(at, json(record));
      saved.push({ app, card, file: at.slice(folder.length) });
    }
    project.pictures.push({ file: path.slice(folder.length), ...own, ...(saved.length ? { annotations: saved } : {}) });
  }

  // 2. the projects
  for (const [id, { folder, name, star, group, pictures }] of projects) await zip.add(folder + PROJECT, json(given({ ...head, id, name, star, group, pictures })));

  // 3. the table of contents
  await zip.add(LIST, json({ ...head, projects: [...projects].map(([id, { folder, name, pictures }]) => ({ folder: folder.slice(0, -1), name, pictures: pictures.length, id })) }));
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
    project: isId(raw.project) ? raw.project : raw.id, parent: isId(raw.parent) ? raw.parent : null, origin: isId(raw.origin) ? raw.origin : undefined,
    ...(object(made) && APPS.includes(made.app) ? { made: given({ app: made.app, key: text(made.key) || '', time: time(made.time) || added, label: text(made.label), about: text(made.about), kind: text(made.kind),
      card: number(made.card), version: number(made.version), ...(object(made.record) ? { record: made.record } : {}) }) } : {}),
    ...(Array.isArray(raw.attached) ? { attached: raw.attached.filter((/** @type {any} */ a) => object(a) && appOf(a.record) === a.app).map((/** @type {any} */ a) => (
      { app: a.app, record: a.record, match: ['sha256', 'name'].includes(a.match) ? a.match : 'none', file: text(a.file), used: a.used === true || undefined })).map(given) } : {}),
  });
}

/** Every picture after the one that it was made from; a picture that is in two folders comes a second time at the end. @param {Packed[]} all */
function parentsFirst(all) {
  /** @type {Map<string, Packed>} */ const left = new Map(), /** @type {Packed[]} */ again = [];
  for (const p of all) if (left.has(p.item.id)) again.push(p); else left.set(p.item.id, p);
  /** @type {Packed[]} */ const out = [];
  while (left.size) {
    const ready = [...left.values()].filter((p) => !left.has(p.item.parent || ''));
    if (!ready.length) { for (const p of left.values()) p.item.parent = null; continue; } // a circle
    for (const p of ready) { out.push(p); left.delete(p.item.id); }
  }
  return [...out, ...again];
}

/**
 * Look into a backup, wherever its folders are. The pictures are read one by one later.
 * Flow:
 * 1. Every library.json and project.json. One damaged project.json does not stop the others.
 * 2. Which pictures they list: a project.json its own, a library.json of format 1 all of them.
 * 3. The pictures that are there, with the JSON of the apps.
 * 4. Which projects library.json lists that are not there. Their number counts, as a folder may have another name now.
 * @param {Blob} file @returns {Promise<Opened>} rejects what is none
 */
async function openBackup(file) {
  const files = await readZip(file), none = 'it holds no library';
  /** @param {string} p */
  const json = async (p) => { const f = files.get(p); return f && f.size <= LARGEST_LIST ? JSON.parse(await (await f.read()).text()) : null; };

  // 1. the lists
  /** @type {{folder: string, list: any}[]} */ const contents = [], /** @type {{folder: string, list: any}[]} */ projects = [];
  /** @type {string[]} */ const unread = [];
  for (const path of files.keys()) {
    const name = path.slice(path.lastIndexOf('/') + 1);
    if (name !== LIST && name !== PROJECT) continue;
    const list = object(await json(path).catch(() => null));
    if (list?.format > FORMAT) throw new Error('it was saved by a newer version of the app');
    if (name === PROJECT && !Array.isArray(list?.pictures)) unread.push(path);
    else if (list) (name === LIST ? contents : projects).push({ folder: path.slice(0, -name.length), list });
  }

  // 2. what they list
  /** @type {{folder: string, raw: any, annotations: any[]}[]} */ const listed = [];
  const array = (/** @type {any} */ v) => (Array.isArray(v) ? v : []);
  for (const { folder, list } of projects) {
    const { id: project, star, group } = list;
    for (const raw of list.pictures) listed.push({ folder, raw: object(raw) && { ...raw, project, star, group }, annotations: array(raw?.annotations) });
  }
  const first = contents.filter(({ list }) => Array.isArray(list.items)); // format 1
  for (const { folder, list } of first) {
    for (const raw of list.items) listed.push({ folder, raw, annotations: array(list.annotations).filter((/** @type {any} */ a) => object(a) && a.id === raw?.id) });
  }
  if (!projects.length && !first.length) throw new Error(unread.length ? `${unread[0]} is damaged` : none);

  // 3. the pictures
  /** @type {Packed[]} */ const pictures = [], /** @type {Opened['annotations']} */ annotations = [];
  let missing = 0;
  for (const { folder, raw, annotations: saved } of listed) {
    const item = cleanItem(raw), picture = item && files.get(folder + raw.file);
    if (!item || !picture) { missing++; continue; }
    pictures.push({ item, read: async () => new File([await picture.read()], item.name, { type: item.type }) });
    for (const a of saved) {
      if (!object(a)) continue;
      try {
        const record = await json(folder + a.file), app = appOf(record);
        if ((app === 'picker' || app === 'info') && app === a.app) annotations.push({ app, id: item.id, card: number(a.card) ?? null, record, file: String(a.file).split('/').pop() || '' });
      } catch { /* one damaged file does not stop the others */ }
    }
  }

  // 4. the projects that are not there
  const there = new Set(projects.map(({ list }) => list.id)), broken = new Set(unread.map((p) => p.slice(0, -PROJECT.length)));
  const gone = contents.flatMap(({ folder, list }) => array(list.projects).filter((/** @type {any} */ p) => object(p) && !there.has(p.id) && !broken.has(`${folder}${p.folder}/`))
    .map((/** @type {any} */ p) => text(p.name) || text(p.folder) || 'a project'));
  return { pictures: parentsFirst(pictures), annotations, missing, gone, unread };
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
