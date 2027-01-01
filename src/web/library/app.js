// @ts-check
/* The library page (library.html, docs/plans/37-library.md): the pictures that the user keeps in this browser, with what was
 * made from them. The pictures and their rules are in lib/library.js; here: what is shown, and what a click does.
 */
import {
  $$, acceptFiles, anyPopupOpen, createAppSwitcher, createComboButton, createDialog, createObjectMenu, createSidePanel, createStatusBar, createToasts, esc, htmlUpdater,
} from '../ui/components.js';
import { idOf, showKept } from '../ui/handover.js';
import { menuIcon } from '../ui/icons.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { buttonForKey, createKeyHints, keysTaken } from '../lib/keyhints.js';
import { annotationsOf, LibraryFull, lineOf, matches, openLibrary, picturesWith, projectsOf, sorted, versionsOf, waitingText } from '../lib/library.js';
import { attachToLibrary, readRecords } from '../lib/records.js';
import { isImageFile, isZipFile } from '../lib/share.js';
import { allTags, createTagStore, listTags, MOST, parseSearch, suggestedColor, tagKey, toggledSearch } from '../lib/tags.js';
import { wordOf } from '../lib/tag-words.js';
import { offerUpdates } from '../lib/update.js';
import { downloadBlob } from '../lib/warp.js';
import { receiveShared } from './arrival.js';
import { createBackup } from './backup.js';
import { createDetails } from './details.js';
import './icons.js'; // registers them
import { GROUPS, rowsHTML } from './rows.js';
import { createTagWindow } from './tag-window.js';
import { createTagPicker, createTagSearch, fitTags, targetOf, unknownTag } from './tags.js';
import { count, size } from './texts.js';

/** @typedef {import('../lib/library.js').Project} Project */
/** @typedef {import('../lib/library.js').Item} Item */

const KEY = 'cs.library'; // localStorage: {order, layout, told}
const UNDO_MS = 10000; // how long a message offers Undo
const LOW = 200e6; // bytes of free space that are little
const SHOWN = [{ value: 'all', label: 'All', title: 'Every project' }, ...GROUPS, { value: 'starred', label: 'Starred', title: 'Marked with ☆, in every group' },
  { value: 'untagged', label: 'Without tags', title: 'Neither the project nor one of its pictures has a tag' }];
const ORDERS = [
  { value: 'newest', label: 'Newest', title: 'What was added or changed last is first' },
  { value: 'oldest', label: 'Oldest', title: 'What has waited longest is first' },
  { value: 'name', label: 'Name A–Z', title: 'By the name of the original' },
  { value: 'name-reversed', label: 'Name Z–A', title: 'The same, backwards' },
  { value: 'tags', label: 'Tags A–Z', title: 'By the tags of the project; those without tags are last' },
];
const LAYOUTS = [
  { value: 'steps', label: 'Steps', title: 'Each original with everything that was made from it' },
  { value: 'originals', label: 'Originals', title: 'Only the originals, with a count of what was made from them' },
];
const BACKUPS = [
  { value: 'all', label: 'Save all', title: 'Every picture with its notes, points and results in one ZIP file, with your presets and palettes' },
  { value: 'project', label: 'Save the project', title: 'The same, only for the project of the chosen picture' },
  { value: 'presets', label: 'Save presets and palettes', title: 'The presets of all apps and your own palettes of pens, without a picture' },
  { value: 'load', label: 'Load…', title: 'Add what is in a backup, or in a file with presets. What is here stays' },
];
/** @type {import('../lib/keyhints.js').ButtonKey[]} */
const KEYS = [
  { button: '[data-action="add"]', key: 'Ctrl+O', press: 'o' },
  { button: '[data-combo="groups"]', key: 'S', press: 's' },
  { button: '[data-combo="layout"]', key: 'V', press: 'v' },
  { button: '[data-combo="order"]', key: 'O', press: 'o' },
  { button: '[data-role="search"]', key: '/' },
  { button: '[data-action="tags"]', key: 'T', press: 't' },
  { button: '[data-combo="backup"]', key: 'B', press: 'b' },
  { button: '[data-action="remove"]', key: 'Del' },
  { button: '[data-action="help"]', key: '?' },
  { button: '.side-panel [data-role="collapse"]', key: 'P', press: 'p' },
];

/** @param {string} sel @returns {any} */
const $ = (sel) => document.querySelector(sel);

// ==========================================================================
// Section: state
// ==========================================================================

/** @type {Awaited<ReturnType<typeof openLibrary>> | null} null: not open yet, or this browser has none */
let library = null;
let problem = ''; // why there is none
/** @type {Project[]} all */ let projects = [];
/** @type {number | null} free bytes */ let free = null;
let read = false; // for the first time
let offered = false; // the first entry of Backup was chosen
let show = 'all', search = '';
/** @type {string | null} the picture in the details */ let chosen = null;
let adding = ''; // what is being added now
/** @type {Set<string>} stacks of versions that are unfolded, by their first version */ const unfolded = new Set();
/** @type {Set<string>} projects that are shown the other way than View says, until it is changed */ const flipped = new Set();
/** @type {Map<string, string>} addresses of the previews */ const thumbs = new Map();
/** @type {Map<string, import('../lib/library.js').Annotations>} */ let annotations = new Map();

/** @type {{order?: string, layout?: string, told?: boolean}} */ let kept = {};
try { kept = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch { /* the defaults */ }
/** @param {typeof kept} change */
function keep(change) {
  kept = { ...kept, ...change };
  try { localStorage.setItem(KEY, JSON.stringify(kept)); } catch { /* only for the next visit */ }
}
const order = () => /** @type {import('../lib/library.js').Order} */ (ORDERS.some((o) => o.value === kept.order) ? kept.order : 'newest');

const layout = () => (kept.layout === 'originals' ? 'originals' : 'steps');
/** Whether a project shows only its original. @param {string} id */
const isFolded = (id) => (layout() === 'originals') !== flipped.has(id);

const toasts = createToasts($('[data-role="toasts"]')), dialog = createDialog($('[data-role="dialog"]')), statusBar = createStatusBar($('[data-role="status"]'));
/** @param {unknown} err */
const failed = (err) => { toasts.show(err instanceof LibraryFull ? 'Not saved: the storage of the browser is full' : `Not saved: ${/** @type {Error} */ (err)?.message || err}`, 'error', 9000); };

let reading = 0;
/** Read everything again: something changed, here, in another tab or in an app. */
async function refresh() {
  if (!library) return;
  const mine = ++reading;
  const items = await library.items(), here = items.filter((i) => !i.removed);
  const more = await Promise.all(here.filter((i) => !thumbs.has(i.id)).map(async (i) => /** @type {const} */ ([i.id, await library?.thumb(i.id)])));
  const room = await library.free();
  if (mine !== reading) return; // a newer one is on its way
  for (const [id, blob] of more) if (blob && !thumbs.has(id)) thumbs.set(id, URL.createObjectURL(blob));
  annotations = new Map(here.map((i) => [i.id, annotationsOf(i.id)]));
  projects = projectsOf(items, (id) => annotations.get(id) || {});
  free = room;
  read = true;
  tagsChanged();
}

/** @param {string | null} id @returns {{item: Item, project: Project} | null} */
function find(id) {
  for (const project of projects) for (const item of project.items) if (item.id === id) return { item, project };
  return null;
}

// ==========================================================================
// Section: tags
// ==========================================================================

const tagStore = createTagStore();
/** @type {import('../lib/tags.js').Listed[] | null} null: has to be put together again */ let listed = null;
/** All tags, the most used first. */
const allListed = () => (listed ||= listTags(tagStore.tags, projects));
const tagKeys = () => new Set(allListed().map((t) => t.key));
/** What is known of these tags. @param {string[]} names */
const knownTags = (names) => { const all = new Map(allListed().map((t) => [t.key, t])); return names.map((n) => all.get(tagKey(n)) || unknownTag(n)); };
/** The keys of the tags that the search asks for. */
const filteredKeys = () => new Set(parseSearch(search, tagKeys()).include.filter((t) => t.exact).map((t) => t.key));

function tagsChanged() { listed = null; render(); tagPicker.refresh(); tagWindow.refresh(); }

/** Make a tag, if there is none: with the colour and description of the word list, or a colour that is not used much. @param {string} name */
function defineTag(name) {
  const key = tagKey(name);
  if (!key || tagKeys().has(key)) return;
  tagStore.replace([], [{ name, color: suggestedColor(name, allListed().map((t) => t.color)), description: wordOf(key)?.text || '', created: new Date().toISOString() }]);
  listed = null;
}

/** @param {string} text */
function searchFor(text) { search = $('[data-role="search"]').value = text; render(); }

/** The names of the cards that card info found: of a picture and what belongs to it, or of the whole project. @param {Project} project @param {string} [picture] */
function cardNames({ items }, picture) {
  const line = picture && lineOf(items, picture);
  return [...new Set(items.filter((i) => !line || line.has(i.id)).flatMap((i) => annotations.get(i.id)?.info?.card?.replace(/\s*\([^)]*\)$/, '') || []))].slice(0, 4);
}

// ==========================================================================
// Section: what is shown
// ==========================================================================

createAppSwitcher($('[data-role="apps"]'), 'library');
const showCombo = createComboButton($('[data-combo="groups"]'), { label: 'Show', key: 'S', options: SHOWN, onSelect: (v) => { show = v; render(); } });
const layoutCombo = createComboButton($('[data-combo="layout"]'), { label: 'View', key: 'V', options: LAYOUTS, onSelect: (v) => { keep({ layout: v }); flipped.clear(); render(); chooseVisible(); } });
const orderCombo = createComboButton($('[data-combo="order"]'), { label: 'Order', key: 'O', options: ORDERS, onSelect: (v) => { keep({ order: v }); render(); } });
const backup = createBackup({ library: () => library, toasts, version: () => about?.version, undoMs: UNDO_MS, refresh, busy: (text) => { adding = text; render(); } });
const backupCombo = createComboButton($('[data-combo="backup"]'), { label: 'Backup', key: 'B', split: true, more: 'one project, only the presets, or loading', options: BACKUPS, onSelect: (v) => {
  if (v === 'load') $('[data-role="backup-file"]').click();
  else if (v === 'all') saveBackup();
  else if (v === 'presets') queue = queue.then(() => backup.saveExtras()).catch(failed);
  else if (chosen && find(chosen)) saveBackup(find(chosen)?.project);
  else toasts.show('Click a picture of the project first', 'info');
} });
/** @param {Project} [one] only this project, and the file is named after it */
function saveBackup(one) {
  queue = queue.then(() => backup.save((one ? [one] : projects).flatMap((p) => p.items), one?.head.name)).catch(failed);
}
const side = createSidePanel($('[data-role="side"]'), () => {});
/** @type {Map<string, number>} how far each project is scrolled sideways */ let places = new Map();
let rowsNow = ''; // the HTML of the projects; after a mouse click in them it is drawn a little later (`htmlUpdater`)
const rows = $('[data-role="rows"]'), setRows = htmlUpdater(rows, () => {
  for (const el of $$(rows, '[data-project]')) if (places.get(el.dataset.project)) el.querySelector('.project__tree').scrollLeft = places.get(el.dataset.project);
  markChosen();
  fitTags(rows);
});
let rowsWidth = 0;
new ResizeObserver(([{ contentRect: { width } }]) => { if (width !== rowsWidth) { rowsWidth = width; fitTags(rows); } }).observe(rows);
const details = createDetails($('[data-role="details"]'), {
  note: (id, text, start) => /** @type {NonNullable<typeof library>} */ (library).note(id, text, start).catch((err) => { failed(err); throw err; }),
  previousNote: (id) => { library?.previousNote(id).catch(failed); },
});

const tagPicker = createTagPicker({
  tags: allListed,
  projects: () => projects,
  has(target) {
    const { picture, project: id } = targetOf(target), project = picture ? find(picture)?.project : projects.find((p) => p.id === id);
    return project ? { own: picture ? find(picture)?.item.ownTags || [] : project.tags, project: picture ? project.tags : [], words: cardNames(project, picture) } : { own: [], project: [], words: [] };
  },
  async set(target, name, on) {
    const { picture, project } = targetOf(target);
    try {
      if (on) defineTag(name);
      await library?.tag({ picture, project }, on ? { add: [name] } : { remove: [name] });
      await refresh();
    } catch (err) { failed(err); }
  },
  full: () => { toasts.show(`There are ${MOST} tags already, more are not possible`, 'info'); },
});
const tagWindow = createTagWindow({ dialog, store: tagStore, tags: allListed, library: () => library, define: defineTag, changed: tagsChanged, reread: () => { listed = null; return refresh(); }, show: (key) => { show = 'all'; searchFor(`#${key}`); } });
const tagSearch = createTagSearch($('[data-role="search"]'), allListed);

function render() {
  const all = projects.length, used = projects.flatMap((p) => p.items).reduce((n, i) => n + i.size, 0), pictures = projects.reduce((n, p) => n + p.items.length, 0);
  const keys = tagKeys(), inShow = (/** @type {Project} */ p) => show === 'all' || (show === 'starred' ? p.star : show === 'untagged' ? !allTags(p).length : p.group === show);
  const shown = sorted(projects.filter((p) => inShow(p) && matches(p, search, keys)), order());

  // 1. The projects. Those that scroll sideways keep their place.
  places = new Map($$(rows, '[data-project]').map((el) => [el.dataset.project, el.querySelector('.project__tree').scrollLeft]));
  rowsNow = rowsHTML(shown, { thumb: (id) => thumbs.get(id) || '', annotations: (id) => annotations.get(id) || {}, open: unfolded, folded: isFolded, tags: knownTags, filtered: filteredKeys() });
  setRows(rowsNow);
  if (chosen && read && !find(chosen)) chosen = null;
  markChosen();

  // 2. What is there instead
  const empty = $('[data-role="empty"]');
  const text = problem ? ['The library cannot be used here', `This browser does not let the page keep pictures (${problem}). In a private window that is normal. The other apps work without the library.`]
    : !read || shown.length ? null
      : all ? ['Nothing found', 'No project fits what is chosen in Show and typed in Search.']
        : ['Add, drop or paste pictures', 'The library keeps photos and scans in this browser, with a note, a star and everything that is made from them. From here they open in the apps, and Continue in keeps here what an app made. Nothing is uploaded.',
          `The library belongs to this address (${location.host || 'a local file'}). Used another one before? Save a backup there and load it here.`];
  empty.hidden = !text;
  if (text) empty.innerHTML = `<p class="viewer__empty-title">${esc(text[0])}</p>${text.slice(1).map((t, i) => `<p class="viewer__empty-text${i ? ' library__address' : ''}">${esc(t)}</p>`).join('')}`;

  // 3. The bars and the details
  showCombo.set(show);
  layoutCombo.set(layout());
  orderCombo.set(order());
  $('[data-action="add"]').disabled = !library;
  backupCombo.setDisabled(!library);
  if (read && !offered) { offered = true; if (!all) backupCombo.set('load'); } // an empty library: Load comes first
  const found = find(chosen);
  details.update(found?.item || null, { thumb: thumbs.get(chosen || '') || '', parent: found?.item.origin ? undefined : find(found?.item.parent || null)?.item, versions: found ? versionsOf(found.project.items, found.item) : [], annotations: annotations.get(chosen || '') || {},
    tags: { own: knownTags(found?.item.ownTags || []), project: knownTags(found?.project.tags || []), alone: found?.project.items.length === 1, filtered: filteredKeys() } });
  const waiting = waitingText(projects);
  statusBar.update(adding ? [[{ text: adding }]] : !read ? [[{ text: problem ? '' : 'Opening the library…' }]] : [
    ...(shown.length < all ? [[{ text: `${shown.length} of ${count(all, 'project')}` }]] : []),
    ...(waiting ? [[{ text: waiting }]] : []),
    [{ text: all ? `${count(pictures, 'picture')}, ${size(used)}${free === null ? '' : ` (${size(free)} free)`}` : 'No pictures yet' }],
    ...(all && !chosen ? [[{ text: 'click a picture: details' }]] : []),
  ]);
  hints.update();
}

/** Mark the chosen picture. In its project only what it was made from and what was made from it keeps its full strength; in the others
 * the same for the pictures that have the tags of the search. */
function markChosen() {
  const own = '.picture:not(.picture--aside)', { include } = parseSearch(search, tagKeys()), found = find(chosen)?.project;
  /** @type {Map<string, Set<string>>} what stays, by project */ const lines = new Map();
  if (include.length) for (const p of projects) lines.set(p.id, new Set([...picturesWith(p, include)].flatMap((id) => [...lineOf(p.items, id)])));
  if (found) lines.set(found.id, lineOf(found.items, chosen || ''));
  for (const el of $$(rows, '.picture')) {
    el.classList.toggle('picture--chosen', el.dataset.value === chosen);
    el.classList.toggle('picture--aside', lines.get(el.closest('[data-project]').dataset.project)?.has(el.dataset.value) === false);
    el.setAttribute('aria-pressed', String(el.dataset.value === chosen));
  }
  for (const el of $$(rows, '.project__arrow')) el.classList.toggle('project__arrow--aside', !(el.nextElementSibling.matches(own) || el.nextElementSibling.querySelector(own)));
}

/** Show a picture in the details; the one that is shown already: close them. @param {string} id */
function choose(id) {
  const close = chosen === id && side.open;
  details.flush();
  chosen = close ? null : id;
  side.toggle(!close);
  render();
  $$(rows, '.picture').find((el) => el.dataset.value === id)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); // the rows are narrower now
}

/** After folding: if the chosen picture is hidden now, choose the one in front of it, so that Del never removes a picture that is not shown.
 * Looks at `rowsNow`, as the page may not be drawn yet. */
function chooseVisible() {
  const next = document.createElement('template');
  next.innerHTML = rowsNow;
  const found = find(chosen), el = found && $$(next.content, '[data-project]').find((p) => p.dataset.project === found.project.id);
  if (!found || !el) return;
  const shown = $$(el, '.picture').map((p) => p.dataset.value);
  if (shown.includes(found.item.id)) return;
  details.flush();
  chosen = [versionsOf(found.project.items, found.item)[0].id, found.project.head.id].find((id) => shown.includes(id)) || null;
  render();
}

// ==========================================================================
// Section: changes
// ==========================================================================

/** @type {Promise<void>} */ let queue = Promise.resolve();
/**
 * Add pictures one after the other, so that many large photos do not fill the memory. What could not be added is named.
 * A backup among the files is loaded. JSON is attached to the pictures that it fits, also to those that are there already.
 * @param {File[]} all
 */
async function add(all) {
  if (!library) return;
  for (const file of all.filter(isZipFile)) await backup.load(file);
  all = await backup.loadPresets(all.filter((f) => !isZipFile(f)));
  if (!all.length) return;
  const files = all.filter(isImageFile), { records, names, unusable } = await readRecords(all.filter((f) => !isImageFile(f)));
  /** @type {{name: string, sha256: string}[]} */ const fresh = [];
  if (records.length) for (const file of files) fresh.push({ name: file.name, sha256: await idOf(file) });
  const there = projects.flatMap((p) => p.items).map((i) => ({ name: i.name, sha256: i.id }));
  const { attached, left } = attachToLibrary(records, fresh, there, names);
  const before = projects.length;
  let added = 0, known = 0, full = 0;
  /** @type {string[]} */ const unreadable = [];
  for (const [i, file] of files.entries()) {
    adding = files.length > 1 ? `Adding ${i + 1} of ${files.length}: ${file.name}` : `Adding ${file.name}`;
    render();
    try {
      const own = records.length ? await idOf(file) : '';
      if ((await library.add(file, attached.get(own))).known) known++; else added++;
      attached.delete(own); // the same file twice: once
    } catch (err) {
      if (err instanceof LibraryFull) { full = files.length - i; break; }
      unreadable.push(file.name);
    }
  }
  adding = '';
  /** @type {import('../lib/library.js').Undo | null} */ let undo = null;
  const isNew = new Set(fresh.map((f) => f.sha256));
  for (const id of attached.keys()) if (isNew.has(id)) attached.delete(id); // its picture could not be added
  if (attached.size) undo = await library.attach(attached);
  if (added && (show !== 'all' || search)) { show = 'all'; search = $('[data-role="search"]').value = ''; } // else the new ones could be hidden
  await refresh();

  if (added || known) toasts.show([added ? `Added ${count(added, 'picture')}` : '', known ? `${known === 1 ? 'one was' : `${known} were`} already in the library` : ''].filter(Boolean).join(', ').replace(/^one/, 'This one'), added ? 'ok' : 'info');
  if (undo) {
    const back = undo, [id] = attached.keys(), one = attached.size === 1 && there.find((t) => t.sha256 === id)?.name;
    toasts.show(`Attached JSON to ${one || count(attached.size, 'picture')}. The app that it fits loads it when you open the picture there.`, 'ok', UNDO_MS, { label: 'Undo', run: () => { library?.undo(back).catch(failed); } });
  }
  const lost = [...new Set(left.map((r) => names.get(r)))];
  if (lost.length) toasts.show(`${lost.join(', ')}: ${count(left.length, 'annotation')} fit${left.length === 1 ? 's' : ''} no picture in the library. Add the picture too, together with the JSON.`, 'error', 9000);
  if (unusable.length) toasts.show(`Neither a picture nor JSON of the apps: ${unusable.slice(0, 3).join(', ')}${unusable.length > 3 ? ` and ${unusable.length - 3} more` : ''}`, 'error', 9000);
  if (unreadable.length) toasts.show(`Not a picture that this browser can read: ${unreadable.slice(0, 3).join(', ')}${unreadable.length > 3 ? ` and ${unreadable.length - 3} more` : ''}`, 'error', 9000);
  if (full) toasts.show(`The storage of the browser is full: ${count(full, 'picture')} not added. Save a backup, then remove pictures that you no longer need.`, 'error', 12000);
  else if (added) await space(!before);
}

/** Tell about the storage: once that the browser may clear it, and when it gets tight. @param {boolean} first the first pictures of the library */
async function space(first) {
  if (first && library && await library.persist() === false && !kept.told) {
    keep({ told: true });
    toasts.show('The browser may clear the library if the disk gets full. Save a backup of what you cannot lose.', 'info', 9000);
  }
  const used = projects.flatMap((p) => p.items).reduce((n, i) => n + i.size, 0);
  if (free !== null && free < Math.min(LOW, 0.1 * (free + used))) toasts.show(`Only ${size(free)} left for the library. Save a backup, then remove what is finished.`, 'error', 9000);
}

/** @param {string[]} ids @param {string} text what is said */
async function remove(ids, text) {
  if (!library) return;
  const undo = await library.remove(ids);
  toasts.show(text, 'info', UNDO_MS, { label: 'Undo', run: () => { library?.undo(undo).catch(failed); } });
}

/** The ⋮ of a project. */
const menu = createObjectMenu('project', 'Project', (id) => {
  const project = projects.find((p) => p.id === id), own = project?.head.group || null;
  const results = (project?.items.length || 1) - 1;
  return [
    { value: '', label: 'Group', mod: 'heading' },
    { value: 'group:', label: 'Automatic', text: 'Follows from what was done', mod: own ? undefined : 'selected', check: !own },
    ...GROUPS.map((g) => ({ value: `group:${g.value}`, label: g.label, icon: menuIcon('groups', g.value), mod: own === g.value ? 'selected' : undefined, check: own === g.value })),
    { value: '', label: 'Project', mod: 'heading' },
    { value: 'backup', label: 'Save a backup', text: 'All its pictures, notes and points in one ZIP file' },
    { value: 'remove', label: 'Remove project', text: `${results ? `The original and ${count(results, 'result')}` : 'The picture'}; can be undone` },
  ];
}, (id, value) => {
  const project = projects.find((p) => p.id === id);
  if (!project) return;
  if (value === 'backup') { saveBackup(project); return; }
  if (value === 'remove') { remove(project.items.map((i) => i.id), `Removed ${project.head.name}`).catch(failed); return; }
  library?.project(id, { group: /** @type {import('../lib/library.js').Group} */ (value.slice('group:'.length)) || null }).catch(failed);
});

// ==========================================================================
// Section: the page
// ==========================================================================

function helpHTML() {
  const entries = (/** @type {string} */ name, /** @type {readonly {value: string, label: string, title: string}[]} */ list) => list.map((o) =>
    `<li><span class="help__entry">${menuIcon(name, o.value)}<b>${o.label}</b></span>: ${o.title}</li>`).join('');
  return `<div class="help"><div class="help__column">
    <p class="help__intro">The library keeps photos and scans in this browser, together with what was made from them. Nothing is uploaded, and the other apps also work without it.</p>
    <h3 class="help__heading">In short</h3><ul class="help__list help__list--plain">
    <li><span class="toolbar__button">Add…</span>, drop or paste pictures. The same file is kept only once.</li>
    <li>A click on a picture shows its details; a second click closes them.</li>
    <li>JSON that the apps saved can be added with its picture, or later: it is attached to the picture that it fits, and the app loads it when you open the picture there.</li>
    <li><i>Open in</i> in the details opens the picture in an app. There, <i>Continue in ▾</i> keeps the result here and goes on with it in another app, or comes back for the next picture. Opening a file directly in an app keeps nothing.</li>
    <li>A straightened card opens in the corner picker as its photo, with its points. Results of print bleed and line art open in their app as their card, with the settings that they were made with. <i>Points changed since</i> marks a card whose points you changed without keeping it again.</li>
    <li>Notes are saved by themselves. <i>↺ Previous note</i> brings back the text from before your last change, and a second click swaps back.</li>
    <li>Tags sort projects by your own words. The tag button on a project, or <i>Add tag</i> in the details, finds one or makes a new one; in the details a single picture can have its own, for example one card of a photo. <i>Tags…</i> lists all of them, to rename, colour, describe, merge or remove them.</li>
    <li>Removing can be undone as long as the message is there. What was made from a removed picture stays, and goes back below it if you add that picture again.</li>
    <li>If a result was kept in several versions, the newest is in front and the earlier ones lie behind it: <i>+ 2 earlier versions</i> unfolds them. An earlier one that something was made from is always shown.</li>
    <li>An update only replaces the newest version, and only if nothing was made from it. If you change an earlier one, or one with further results, it stays, and the change becomes a new version with the next number.</li>
    <li>The icons on the border of a picture are the apps that have saved points or corrections for it, or that attached JSON is for.</li>
    <li>The library belongs to this browser and this address. Clearing the data of the browser removes it, so save a <i>Backup</i> of what you cannot lose. It is a ZIP file with the pictures, their tags and the JSON of the apps in folders.</li>
    <li><i>Backup: Load…</i> adds its pictures, also in another browser or on another device. Nothing here is replaced; the newer points count, the others are a choice in the corner picker. You can also unpack a backup and delete or add folders of projects before you load it.</li>
    <li>A full backup also has your presets of all apps and your own palettes of pens; <i>Backup: Save presets and palettes</i> saves only those. <i>Load…</i> takes either, and a single preset file.</li></ul></div>
    <div class="help__column"><h3 class="help__heading">Groups</h3><ul class="help__list help__list--plain">${entries('groups', SHOWN)}</ul>
    <p>The group follows from what was done. The ⋮ of a project puts it into another one.</p>
    <h3 class="help__heading">View</h3><ul class="help__list help__list--plain">${entries('layout', LAYOUTS)}<li>▸ and ▾ on a project do the same for this one alone</li></ul>
    <h3 class="help__heading">Order</h3><ul class="help__list help__list--plain">${entries('order', ORDERS)}</ul>
    <h3 class="help__heading">Search</h3><ul class="help__list help__list--plain"><li>Every word has to occur in the names, notes or tags of a project. Upper and lower case and accents do not matter.</li>
    <li><b>#gift</b> shows only what has this tag, as a click on the tag does. Of several tags one picture needs all, and the others in its project fade.</li><li><b>-#gift</b> leaves out what has it</li></ul>
    <h3 class="help__heading">Keys</h3><ul class="help__list help__list--plain">
    <li><kbd>Ctrl</kbd>+<kbd>O</kbd> add · <kbd>/</kbd> search · <kbd>#</kbd> search for a tag · <kbd>T</kbd> tags · <kbd>B</kbd> backup · <kbd>S</kbd> show · <kbd>V</kbd> view · <kbd>O</kbd> order · <kbd>P</kbd> side panel · <kbd>Del</kbd> remove the chosen picture</li>
    <li>A tap on <kbd>Alt</kbd> shows the keys on the buttons</li></ul></div></div>`;
}

/** @type {any} */ let about = null;
/** @type {Record<string, (el: HTMLElement) => void>} */
const ACTIONS = {
  add: () => $('[data-role="file"]').click(),
  help: () => { void dialog.info('Library', helpHTML()); },
  about: () => { openAbout(about); },
  choose: (el) => choose(el.dataset.value || ''),
  star: (el) => { library?.project(el.dataset.value || '', { star: el.getAttribute('aria-pressed') !== 'true' }).catch(failed); },
  versions(el) {
    const id = el.dataset.value || '';
    if (!unfolded.delete(id)) unfolded.add(id);
    render();
    chooseVisible();
    $$(rows, '.versions__toggle').find((b) => b.dataset.value === id)?.focus(); // it was drawn again
  },
  fold(el) {
    const id = el.dataset.value || '';
    if (!flipped.delete(id)) flipped.add(id);
    render();
    chooseVisible();
    $$(rows, '.project__fold').find((b) => b.dataset.value === id)?.focus(); // it was drawn again
  },
  menu: (el) => menu.toggle(el, el.dataset.value || ''),
  details: (el) => { if (chosen !== el.dataset.value || !side.open) choose(el.dataset.value || ''); },
  tags: () => tagWindow.open(),
  'tag-filter': (el) => searchFor(toggledSearch(search, el.dataset.value || '')),
  'tag-add': (el) => tagPicker.toggle(el, el.dataset.value || ''),
  'tag-off': (el) => {
    const { picture, project, key } = targetOf(el.dataset.value || ''), [{ name }] = knownTags([key]);
    library?.tag({ picture, project }, { remove: [key] }).then((undo) => {
      toasts.show(`Took ${name} off the ${picture ? 'picture' : 'project'}`, 'info', UNDO_MS, { label: 'Undo', run: () => { library?.undo(undo).catch(failed); } });
    }).catch(failed);
  },
  async download() {
    const file = chosen && await library?.file(chosen);
    if (file) { downloadBlob(file, file.name); toasts.show(`Saved ${file.name}`, 'ok'); } else toasts.show('The picture is no longer in the library', 'error');
  },
  remove() {
    const found = find(chosen);
    if (!found) return;
    const stays = found.project.items.some((i) => i.parent === found.item.id); // not to be seen if the project is folded
    remove([found.item.id], `Removed ${found.item.name}${stays ? '; what was made from it stays' : ''}`).catch(failed);
  },
};
document.addEventListener('click', (e) => {
  const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
  if (el) ACTIONS[el.dataset.action || '']?.(el);
});
acceptFiles($('[data-role="drop-area"]'), $('[data-role="file"]'), (files) => { queue = queue.then(() => add(files)).catch(failed); });
$('[data-role="backup-file"]').addEventListener('change', (/** @type {Event} */ e) => {
  const input = /** @type {HTMLInputElement} */ (e.target), files = [...(input.files || [])];
  input.value = ''; // the same file can be chosen again
  queue = queue.then(async () => { for (const file of await backup.loadPresets(files)) await backup.load(file); }).catch(failed);
});
$('[data-role="search"]').addEventListener('input', (/** @type {Event} */ e) => { search = /** @type {HTMLInputElement} */ (e.target).value; render(); });

addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey;
  if (document.querySelector('dialog[open]') || anyPopupOpen() || (keysTaken(e.target) && !mod)) return;
  if (!mod && e.key === '?') { ACTIONS.help(document.body); return; }
  if (!mod && !e.altKey && e.key === '/') { e.preventDefault(); $('[data-role="search"]').focus(); return; }
  if (!mod && e.key === '#') { // go on with a tag in the search
    e.preventDefault();
    const field = $('[data-role="search"]');
    searchFor(`${search.trim()} #`.trimStart());
    field.focus();
    field.setSelectionRange(field.value.length, field.value.length);
    tagSearch.update();
    return;
  }
  if (!mod && !e.altKey && !e.shiftKey && (e.key === 'Delete' || e.key === 'Backspace')) { // only what is marked; a held key removes one
    if (chosen && !e.repeat) { e.preventDefault(); ACTIONS.remove(document.body); }
    return;
  }
  const button = buttonForKey(e, KEYS);
  if (!button) return;
  e.preventDefault();
  if (!button.disabled) button.click();
});
const hints = createKeyHints(KEYS);

// the apps change points and corrections, also in another tab or before Back leads here again
addEventListener('storage', () => { listed = null; void refresh(); });
addEventListener('pageshow', (e) => { if (e.persisted) void refresh(); });
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') void refresh(); });

render();
showKept(toasts);
openLibrary(() => { void refresh(); }).then(async (opened) => {
  library = opened;
  await library.purge();
  await refresh();
}).catch((err) => { problem = err?.message || String(err); render(); }).then(() => receiveShared({
  dialog, toasts, usable: () => !!library, known: (id) => !!find(id), busy: (text) => { adding = text; render(); },
  add: (files) => { queue = queue.then(() => add(files)).catch(failed); return queue; },
}));
offerUpdates($('[data-role="toasts"]'));
mountAbout($('[data-role="about"]')).then((a) => { about = a; });

/** For the end-to-end test and the console. */
/** @type {any} */ (globalThis).CS = { libraryApp: { get library() { return library; }, get ready() { return read && !adding; }, get projects() { return projects; }, get chosen() { return chosen; } } };
