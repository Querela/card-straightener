// @ts-check
/* Save and load the backup file: what lib/backup.js packs, against the library and what the apps keep in this browser. */
import { count } from './texts.js';
import { makeBackup, newerPicks, openBackup } from '../lib/backup.js';
import { LibraryFull } from '../lib/library.js';
import { differences, maker } from '../lib/maker.js';
import { recordPicks } from '../lib/records.js';
import { loadInfoAnswer, loadInfoEdits, loadLocal, localKey, removeLocal, saveInfoAnswer, saveInfoEdits, saveLocal } from '../lib/storage.js';
import { downloadBlob, stem } from '../lib/warp.js';
import { ZipTooLarge } from '../lib/zip.js';

/** @typedef {import('../lib/library.js').Item} Item */
/** @typedef {import('../lib/library.js').Undo} Undo */
/** @typedef {import('../lib/backup.js').Annotation} Annotation */

const CARDS = /** @type {const} */ ([1, null]); // the picker's autosaves without a backend: the first card, a new one

/** What the apps have saved in this browser for a picture, as the files that they save. @param {Item} item @returns {Annotation[]} */
function annotationsFor({ id, name, width, height }) {
  /** @type {Annotation[]} */ const out = [], base = { name, sha256: id, size: [width, height] };
  for (const card of CARDS) {
    const saved = loadLocal(localKey(id, card)), picks = saved && recordPicks(saved);
    if (picks) out.push({ app: 'picker', id, card, record: { ...base, .../** @type {any} */ (saved), name, savedAt: undefined, created: saved?.savedAt } });
  }
  const edits = loadInfoEdits(id) || {}, answer = loadInfoAnswer(id);
  if (Object.keys(edits).length || answer) {
    out.push({ app: 'info', id, card: null, record: { ...base, edited: Object.fromEntries(Object.entries(edits).map(([key, to]) => [key, { to }])), ...(answer ? { card: { answer } } : {}) } });
  }
  return out;
}

/**
 * Lay an annotation of the backup into this browser. The newer points stay, the older ones are attached to the picture, so
 * that the picker offers them. Corrections have no date: those of this browser stay.
 * @param {Annotation & {file: string}} annotation
 * @returns {{kept: boolean, attach: import('../lib/library.js').Attachment | null, back: (() => void) | null}} kept: what is here stays, though the backup has something else; back: takes it back
 */
function takeAnnotation({ app, id, card, record, file }) {
  const nothing = { kept: false, attach: null, back: null };
  if (app === 'info') {
    // The boxes and the answer which card it is stand each for itself.
    const mine = loadInfoEdits(id), theirs = Object.fromEntries(Object.entries(record.edited || {}).map(([key, e]) => [key, e?.to]));
    const myAnswer = loadInfoAnswer(id), theirAnswer = record.card?.answer || null, has = !!mine && Object.keys(mine).length > 0;
    const takeBoxes = !has && Object.keys(theirs).length > 0, takeAnswer = !myAnswer && !!theirAnswer;
    if (takeBoxes) saveInfoEdits(id, theirs);
    if (takeAnswer) saveInfoAnswer(id, theirAnswer);
    const kept = (has && Object.keys(theirs).length > 0 && JSON.stringify(mine) !== JSON.stringify(theirs)) || (!!myAnswer && !!theirAnswer && JSON.stringify(myAnswer) !== JSON.stringify(theirAnswer));
    return { ...nothing, kept, back: takeBoxes || takeAnswer ? () => { if (takeBoxes) saveInfoEdits(id, null); if (takeAnswer) saveInfoAnswer(id, null); } : null };
  }
  const key = localKey(id, card), mine = loadLocal(key), picks = recordPicks(record), which = newerPicks(mine, record);
  if (!picks || which === 'same') return nothing;
  if (which === 'mine') return { ...nothing, kept: true, attach: { app, record, match: 'sha256', file, used: true } };
  const { fromQuad: _, ...points } = picks, quad = Array.isArray(record.quad) ? { quad: record.quad } : {};
  saveLocal(key, String(record.name || ''), { ...points, ...quad, card }, record.created);
  return { kept: false, attach: mine ? { app, record: { ...mine, sha256: id }, match: 'sha256', file: 'your earlier points', used: true } : null,
    back: () => { if (mine) saveLocal(key, mine.name, mine, mine.savedAt); else removeLocal(key); } };
}

/**
 * @param {{library: () => NonNullable<any> | null, toasts: ReturnType<typeof import('../ui/components.js').createToasts>, busy: (text: string) => void, version: () => string | null | undefined, refresh: () => Promise<void>, undoMs: number}} deps
 */
function createBackup({ library, toasts, busy, version, refresh, undoMs }) {
  /** @param {Item[]} items @param {string} [name] of the project, if it is only one */
  async function save(items, name) {
    if (!items.length) { toasts.show('There are no pictures to save yet', 'info'); return; }
    try {
      const file = await makeBackup(items, { file: library().file, annotations: annotationsFor, version: version(), progress: (i) => busy(`Saving ${i + 1} of ${items.length}`) });
      const day = new Date().toLocaleDateString('sv-SE'); // 2026-12-28
      const to = `${name ? `${stem(name)}-library` : 'card-library'}-${day}.zip`;
      downloadBlob(file, to);
      toasts.show(`Saved ${count(items.length, 'picture')} as ${to}`, 'ok');
    } catch (err) {
      toasts.show(err instanceof ZipTooLarge ? 'More than 4 GB do not fit into one backup. Save the projects one by one, with their ⋮.' : `No backup saved: ${/** @type {Error} */ (err)?.message || err}`, 'error', 12000);
    } finally { busy(''); }
  }

  /**
   * Flow:
   * 1. The pictures, one after the other, so that one that is damaged does not stop the others; a full storage does.
   * 2. What the apps had saved for the pictures that are here now.
   * 3. Say what happened. Undo takes all of it back.
   * @param {File} file
   */
  async function load(file) {
    busy(`Reading ${file.name}`);
    /** @type {Undo} */ let undo = [];
    /** @type {(() => void)[]} */ const back = [];
    const then = (/** @type {Undo} */ u) => { undo = [...u, ...undo]; }; // backwards: the first state of an item is written last
    /** @type {Item[]} */ const arrived = [];
    /** @type {string[]} */ let gone = [], /** @type {string[]} */ unread = [];
    let added = 0, known = 0, moved = 0, full = 0, damaged = 0, kept = 0;
    try {
      const opened = await openBackup(file), { pictures, annotations } = opened;
      ({ missing: damaged, gone, unread } = opened);

      // 1. the pictures
      for (const [i, { item, read }] of pictures.entries()) {
        busy(`Loading ${i + 1} of ${pictures.length}: ${item.name}`);
        try {
          const done = await library().restore(item, await read());
          if (done.state === 'added') { added++; arrived.push(item); } else known++;
          moved += done.moved;
          then(done.undo);
        } catch (err) {
          if (err instanceof LibraryFull) { full = pictures.length - i; break; }
          damaged++;
        }
      }

      // 2. the annotations
      const here = new Set((await library().items()).filter((/** @type {Item} */ i) => !i.removed).map((/** @type {Item} */ i) => i.id));
      for (const a of annotations) {
        if (!here.has(a.id)) continue;
        const { kept: stays, attach, back: undone } = takeAnnotation(a);
        if (undone) back.push(undone);
        if (stays) kept++;
        if (attach) then(await library().attach(new Map([[a.id, [attach]]])));
      }
    } catch (err) {
      toasts.show(`${file.name} cannot be loaded: ${/** @type {Error} */ (err)?.message || err}`, 'error', 9000);
      if (!undo.length) return;
    } finally { busy(''); }
    await refresh();

    // 3. the messages
    const text = [added ? `Loaded ${count(added, 'picture')}` : 'Nothing new', known ? `${known} ${known === 1 ? 'was' : 'were'} here already` : '',
      moved ? `${moved} of them ${moved === 1 ? 'is' : 'are'} back in ${moved === 1 ? 'its' : 'their'} place` : ''].filter(Boolean).join(', ');
    toasts.show(text, added || moved ? 'ok' : 'info', undoMs, undo.length || back.length ? { label: 'Undo', run: () => {
      for (const f of back.reverse()) f();
      library()?.undo(undo).then(refresh).catch((/** @type {Error} */ err) => toasts.show(`Not undone: ${err.message}`, 'error', 9000));
    } } : undefined);
    if (kept) toasts.show(`For ${count(kept, 'picture')} the points or corrections of this browser stay. The points of the backup are a choice when you open the photo in the corner picker.`, 'info', 9000);
    if (gone.length) toasts.show(`Not in this file, though its list names ${gone.length === 1 ? 'it' : 'them'}: ${gone.length > 3 ? count(gone.length, 'project') : gone.join(', ')}.`, 'info', 9000);
    if (unread.length) toasts.show(`Left out, as ${unread.length === 1 ? 'the file is' : 'the files are'} damaged: ${unread.length > 3 ? `project.json of ${unread.length} projects` : unread.join(', ')}.`, 'error', 12000);
    if (damaged) toasts.show(`${count(damaged, 'picture')} of the backup ${damaged === 1 ? 'is' : 'are'} damaged or missing and ${damaged === 1 ? 'was' : 'were'} left out.`, 'error', 12000);
    const changed = arrived.filter(({ made }) => made && differences(made.app, made.record?.maker, maker(made.app)).length).length;
    if (changed) toasts.show(`${count(changed, 'picture')} ${changed === 1 ? 'was' : 'were'} made by a version of the app that works differently. ${changed === 1 ? 'It is' : 'They are'} unchanged, but would look different if made again.`, 'info', 12000);
    if (full) toasts.show(`The storage of the browser is full: ${count(full, 'picture')} not loaded.`, 'error', 12000);
  }
  return { save, load };
}

export { createBackup };
