// @ts-check
/* Handing pictures between the apps through the library (docs/plans/37-library.md): the menu Continue in ▾, which keeps what
 * an app shows and opens it in another one, and opening a picture that the address names (?item=<id>) or that was shared
 * (?share-target), with the JSON that came with it.
 * Opening a file in an app stores nothing; only a choice in this menu does.
 */
import { APPS, createPopupMenu, LIBRARY } from './components.js';
import { appLibrary, LibraryFull, resultState, when } from '../lib/library.js';
import { appOf, attachRecords, readRecords } from '../lib/records.js';
import { forgetShare, isImageFile, sharedFiles, sharedHere } from '../lib/share.js';
import { sha256 } from '../lib/storage.js';

/** @typedef {import('../lib/library.js').App} App */
/** @typedef {import('../lib/library.js').Item} Item */
/** @typedef {ReturnType<typeof import('./components.js').createToasts>} Toasts */
/**
 * What an app shows and can hand on. It is asked for when the menu opens, so it costs nothing until then.
 * @typedef {object} Shown
 * @property {string} what as the menu names it: "The straightened card"
 * @property {string} noun the same in one word: "card"
 * @property {File} source the opened picture; the same object as long as it is open
 * @property {Omit<import('../lib/library.js').Made, 'app' | 'time' | 'card' | 'version'> | null} made null: it is the opened picture itself
 * @property {string} [from] the kept version that the work started from, if the app has loaded one
 * @property {() => Promise<File | null>} file makes the picture, as Save does; null: not possible, and the app has said why
 */

const PARAM = 'item';
const MESSAGE = 'cs-handover'; // sessionStorage: what the next page says
const UNDO_MS = 10000; // how long a message offers Undo

/** @type {WeakMap<File, Promise<string>>} */ const hashes = new WeakMap();
/** The id of a file in the library. @param {File} file */
function idOf(file) {
  let id = hashes.get(file);
  if (!id) hashes.set(file, id = file.arrayBuffer().then(sha256));
  return id;
}

/** @param {unknown} err */
const reason = (err) => (err instanceof LibraryFull ? err.message : /** @type {Error} */ (err)?.message || String(err));

/** @typedef {{text: string, undo: import('../lib/library.js').Undo}} Message */
/** @param {Toasts} toasts @param {Message} message */
function tell(toasts, { text, undo }) {
  toasts.show(text, 'ok', UNDO_MS, { label: 'Undo', run: () => {
    appLibrary(true).then((library) => library?.undo(undo)).catch((err) => toasts.show(`Not undone: ${reason(err)}`, 'error', 9000));
  } });
}

/** Say what the page before this one has kept. @param {Toasts} toasts */
function showKept(toasts) {
  try {
    const message = JSON.parse(sessionStorage.getItem(MESSAGE) || 'null');
    sessionStorage.removeItem(MESSAGE);
    if (message) tell(toasts, message);
  } catch { /* only a message */ }
}

// ==========================================================================
// Section: continue-in — keep what is shown, and go on with it elsewhere
// ==========================================================================

/** @typedef {ReturnType<typeof resultState>} There whether a result is in the library */
/** @type {There} */ const NOT_THERE = { state: 'none', item: null, number: 0, next: 1, replace: false, used: false };

/** The entries of the menu. @param {App} current @param {Shown} shown @param {There} there */
function entries(current, { what, noun }, { state, item, number, next, replace, used }) {
  const icon = (/** @type {typeof APPS[number]} */ a) => `<img class="app-switcher__icon" src="${a.icon}" alt="" width="30" height="30">`;
  const at = item ? when(item.made?.time || item.added) : '', library = { icon: icon(LIBRARY) };
  const version = { value: 'version', label: `Only keep as version ${next}`, ...library,
    text: used ? `Version ${number} stays, as something was made from it` : replace ? `Version ${number} of ${at} stays too` : 'You started from an earlier one; all of them stay' };
  const toLibrary = state === 'none' ? 'Keep it there and choose' : state === 'same' ? 'Choose' : replace ? `Update ${next > 2 ? `version ${number}` : `the ${noun}`} there and choose` : `Keep it there as version ${next} and choose`;
  return [
    { value: '', label: what, mod: 'note' },
    ...APPS.filter((a) => a.id !== current).map((a) => ({ value: a.id, label: a.name, text: a.text, icon: icon(a) })),
    { value: LIBRARY.id, label: LIBRARY.name, text: `${toLibrary} the next picture`, ...library },
    ...(state === 'none' ? [{ value: 'keep', label: 'Only keep in library', text: 'And stay here', ...library }]
      : state === 'same' ? [{ value: 'keep', label: 'Only keep in library', text: 'Already there, unchanged', mod: 'disabled', ...library }]
        : replace ? [{ value: 'keep', label: next > 2 ? `Only update version ${number}` : 'Only update in library', text: `Kept ${at}, changed since`, ...library }, version]
          : [version]),
  ];
}

/**
 * Continue in ▾, before Save.
 * @param {HTMLElement} root an empty .combo-button element with data-combo="continue" @param {App} app this one
 * @param {{shown: () => Shown | null, toasts: Toasts, mayLeave?: () => Promise<boolean>, onKept?: (id: string) => void}} opts
 *   shown: null while there is nothing to hand on; mayLeave: asked before this page is left, for what would be lost;
 *   onKept: the work goes on from this version now
 */
function createContinueIn(root, app, { shown, toasts, mayLeave, onKept = () => {} }) {
  root.innerHTML = `<button type="button" class="combo-button__main" data-role="main" aria-haspopup="menu" aria-expanded="false"
    title="Open the result in another app, or keep it in the library (I)">Continue in <span class="combo-button__label combo-button__label--keep" aria-hidden="true">▾</span></button>`;
  const button = /** @type {HTMLButtonElement} */ (root.firstElementChild);
  /** @type {ReturnType<typeof entries>} */ let items = [];
  let ready = false, looking = false, busy = false;
  /** @type {Promise<void>} */ let idle = Promise.resolve(); // when nothing is being kept

  /** Whether it is in the library, by its settings: the picture is not made for this. @param {Shown} now @returns {Promise<There>} */
  async function look({ source, made, from }) {
    const library = await appLibrary(), all = library ? await library.items() : [], id = await idOf(source);
    if (made) return resultState(all, id, { ...made, app }, from);
    const item = all.find((i) => i.id === id && !i.removed) || null;
    return item ? { ...NOT_THERE, state: /** @type {const} */ ('same'), item } : NOT_THERE;
  }

  // The library is looked up before the menu opens, so that no entry changes under the pointer. A click while something is
  // still being kept waits for that.
  button.addEventListener('click', async (e) => {
    if (ready || button.getAttribute('aria-expanded') === 'true') return;
    e.stopImmediatePropagation();
    if (looking) return;
    looking = true;
    await idle;
    const now = shown();
    if (!now) { looking = false; return; }
    /** @type {Awaited<ReturnType<typeof look>>} */ let there = NOT_THERE;
    try { there = await look(now); } catch { /* what does not work is said when it is chosen */ }
    looking = false;
    items = entries(app, now, there);
    ready = true;
    button.click();
    ready = false;
  });
  createPopupMenu(root, button, 'Continue in', (value) => { void go(value); }, () => items);

  /**
   * Keep it if it is new or changed. @param {Shown} now @param {boolean} version beside the earlier one
   * @returns {Promise<{id: string, message: Message | null} | null>} null: there is no picture
   */
  async function keep(now, version) {
    const there = await look(now);
    if (there.state === 'same' && there.item) {
      onKept(there.item.id);
      return { id: there.item.id, message: null };
    }
    const file = await now.file();
    if (!file) return null;
    const library = /** @type {NonNullable<Awaited<ReturnType<typeof appLibrary>>>} */ (await appLibrary(true));
    if (!(await library.items()).length) void library.persist();
    const { id, state, number, undo } = now.made ? await library.keep({ source: now.source, file, made: { ...now.made, app }, version, from: now.from })
      : { ...await library.add(file), state: 'added', number: 1 };
    onKept(id);
    return { id, message: state === 'same' ? null : { text: `${state === 'updated' ? 'Updated' : 'Kept'} ${file.name} in the library${number > 1 ? ` as version ${number}` : ''}`, undo } };
  }

  /**
   * Flow:
   * 1. Ask, if something would be lost.
   * 2. Keep the picture.
   * 3. Stay here and say so, or
   * 4. go on: the next page says it, and Back leads to the picture that was open here.
   * @param {string} value of an entry
   */
  async function go(value) {
    const now = shown(), stay = value === 'keep' || value === 'version';
    if (!now || busy) return;

    // 1. to be asked
    if (!stay && mayLeave && !(await mayLeave())) return;

    busy = true;
    let free = () => {};
    idle = new Promise((resolve) => { free = resolve; });
    try {
      // 2. the picture
      const kept = await keep(now, value === 'version');
      if (!kept) return;

      // 3. here
      if (stay) {
        if (kept.message) tell(toasts, kept.message); else toasts.show('Already in the library, unchanged', 'info');
        return;
      }

      // 4. there
      try { if (kept.message) sessionStorage.setItem(MESSAGE, JSON.stringify(kept.message)); } catch { /* only a message */ }
      const params = new URLSearchParams(location.search);
      if (!params.has('image')) history.replaceState(null, '', `${location.pathname}?${PARAM}=${await idOf(now.source)}`); // image: the picker opens it from the backend
      location.href = value === LIBRARY.id ? LIBRARY.page : `${APPS.find((a) => a.id === value)?.page}?${PARAM}=${kept.id}`;
    } catch (err) {
      toasts.show(`Not kept in the library: ${reason(err)}`, 'error', 9000);
    } finally {
      busy = false;
      free();
    }
  }

  /** @param {boolean} on */
  function setDisabled(on) {
    button.disabled = on;
    root.classList.toggle('combo-button--disabled', on);
  }
  setDisabled(true); // until the app has something to hand on
  return { setDisabled };
}

// ==========================================================================
// Section: item — the picture that the address names
// ==========================================================================

/** The address of an app with a picture of the library. @param {string} page @param {string} id */
const itemURL = (page, id) => `${page}?${PARAM}=${encodeURIComponent(id)}`;

/**
 * What comes with a picture. card: the result that was named, if this app made it: the picture is its source, and the settings or points are in
 * card.made.record; attached: JSON for this app;
 * taken: to be called when the app has loaded or offered that JSON, so that it does not load it by itself again
 * @typedef {{card?: Item, attached: import('../lib/library.js').Attachment[], taken: () => void}} Arrived
 */
/** @typedef {{open: (file: File, more: Arrived) => Promise<any>, toasts: Toasts}} Opening */

/**
 * Whether an app opens the source of a picture with its settings instead of the picture: if it made it, says how, and the source
 * is there. @param {Item} item @param {string} app
 */
const opensSource = ({ made, parent, origin }, app) => !!made && made.app === app && appOf(made.record) === app && !!parent && !origin;

/**
 * Files that were opened or dropped in an app: the picture among them, and the JSON for this app that fits it, or the one that is open.
 * @param {App} app @param {File[]} files @param {{name: string, sha256: string} | null} open
 * @returns {Promise<{image: File | undefined, attached: import('../lib/library.js').Attachment[], unusable: string[]}>} unusable: names of the other files, if there is no JSON for this app
 */
async function sortFiles(app, files, open) {
  const image = files.find(isImageFile), others = files.filter((f) => !isImageFile(f)), { records, names } = await readRecords(others);
  const picture = image ? { name: image.name, sha256: await idOf(image) } : open || { name: '', sha256: '' };
  const attached = (attachRecords(records.filter((r) => appOf(r) === app), [picture], names).attached.get(picture.sha256) || []);
  return { image, attached, unusable: attached.length ? [] : others.map((f) => f.name) };
}

/** The first shared picture; the library sends only one, an older service worker maybe several. @param {App} app @param {Opening} opts */
async function openShared(app, { open, toasts }) {
  const failed = () => toasts.show('The shared picture could not be received.', 'error', 6000);
  const error = sharedHere() === 'error';
  forgetShare();
  if (error) { failed(); return; }
  /** @type {File[]} */ let files;
  try { files = await sharedFiles({ take: true }); } catch { failed(); return; }
  if (!files.length) return; // the address opened again: nothing waiting
  const images = files.filter(isImageFile), [file] = images;
  if (!file) { toasts.show(`Nothing to open: the share had no picture (${files[0].name}).`, 'error', 6000); return; }
  if (images.length > 1) toasts.show(`${images.length} pictures were shared; opened the first (${file.name}).`, 'info', 6000);
  const id = await idOf(file), { records, names } = await readRecords(files.filter((f) => !isImageFile(f)));
  const attached = attachRecords(records, [{ name: file.name, sha256: id }], names).attached.get(id) || [];
  await open(file, { attached: attached.filter((a) => a.app === app), taken: () => {} });
}

/**
 * At the start of an app: open the picture that the address names, or that was shared. The address of a picture of the
 * library stays, so a reload opens it again. A result stands for its source in the app that made it, with the settings or
 * points that it was made with, if both are there. @param {App} app @param {Opening} opts
 */
async function openItem(app, { open, toasts }) {
  showKept(toasts);
  if (sharedHere()) { await openShared(app, { open, toasts }); return; }
  const wanted = new URLSearchParams(location.search).get(PARAM);
  if (!wanted) return;
  try {
    const library = await appLibrary();
    const item = (await library?.items())?.find((i) => i.id === wanted && !i.removed);
    const source = item && opensSource(item, app) ? await library?.file(/** @type {string} */ (item.parent)) : null;
    const file = source || (item && await library?.file(item.id));
    if (!library || !item || !file) {
      toasts.show('This picture is not in the library of this browser', 'error', 9000);
      return;
    }
    const id = source && item.parent ? item.parent : item.id, attached = ((await library.items()).find((i) => i.id === id)?.attached || []).filter((a) => a.app === app);
    await library.opened(id);
    await open(file, { ...(source ? { card: item } : {}), attached, taken: () => { if (attached.some((a) => !a.used)) void library.used(id, app).catch(() => {}); } });
  } catch (err) {
    toasts.show(`Could not open the picture from the library: ${reason(err)}`, 'error', 9000);
  }
}

/** Another file was opened: a reload must not bring back the picture of the library, or in the picker of the backend. */
function forgetItem() {
  const params = new URLSearchParams(location.search);
  if (!params.has(PARAM) && !params.has('image')) return;
  params.delete(PARAM);
  params.delete('image');
  history.replaceState(null, '', location.pathname + (params.size ? `?${params}` : '') + location.hash);
}

/** For the help of every app. */
const CONTINUE_HELP = `<li><b class="help__button">Continue in ▾</b> keeps the result with its picture in the library of this browser and opens it in another app, or comes back to the library for the next picture. Opening and saving files keeps nothing there.</li>`;

export { CONTINUE_HELP, createContinueIn, forgetItem, idOf, itemURL, openItem, opensSource, showKept, sortFiles };
