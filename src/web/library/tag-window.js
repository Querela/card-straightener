// @ts-check
/* The window with all tags (plan 55; blocks: tag-window, and presets, whose rows it has): names, colours, descriptions, merging
 * and removing. Everything is saved at once.
 *
 * `dialog.panel` would replace a field while it is typed in. So its content is a fixed frame, and only the list in it is drawn
 * again, but not while a text field in it has the focus: then when it is left.
 */
import { $, $$, createObjectMenu, esc, htmlUpdater } from '../ui/components.js';
import { cleanName, LONGEST_TAG, LONGEST_TEXT, ranked, TAG_COLORS, tagKey } from '../lib/tags.js';
import { wordOf } from '../lib/tag-words.js';
import { plainChip, unknownTag, usedBy } from './tags.js';

/** @typedef {import('../lib/tags.js').Listed} Listed */
/** @typedef {import('../lib/tags.js').Tag} Tag */
/** @typedef {import('../lib/library.js').Undo} Undo */

const PAUSE = 700; // ms after the last key until a description is saved, as the notes
const ORDERS = { used: 'Most used', name: 'Name A–Z' };

/**
 * @param {{dialog: ReturnType<typeof import('../ui/components.js').createDialog>, store: ReturnType<typeof import('../lib/tags.js').createTagStore>, tags: () => Listed[],
 *   library: () => {retag: (from: string, to: string | null) => Promise<Undo>, undo: (undo: Undo) => Promise<void>} | null, define: (name: string) => void, changed: () => void, reread: () => Promise<void>, show: (key: string) => void}} env
 *   define: make a tag that is new; changed: a definition is another one now; reread: the pictures have other tags now; show: the projects with this tag
 */
function createTagWindow({ dialog, store, tags, library, define, changed, reread, show }) {
  /** @type {string} the unfolded one */ let open = '';
  let order = /** @type {keyof typeof ORDERS} */ ('used');
  /** What happened last, in the window: a toast could not be clicked below it. @type {{text: string, error?: boolean, label?: string, run?: () => Promise<void> | void} | null} */ let note = null;
  /** @type {{draw: () => void, root: HTMLElement} | null} while the window is open */ let shown = null;
  /** @type {{key: string, text: string, timer: ReturnType<typeof setTimeout>} | null} a description that is not saved yet */ let typed = null;
  let later = false; // it has to be drawn when the field is left

  const find = (/** @type {string} */ key) => tags().find((t) => t.key === key);
  /** @param {any} err */
  const failed = (err) => { note = { text: `Not done: ${err?.message || err}`, error: true }; };

  // ---------------------------------------------------------------- changes

  /** Colour or description. @param {string} key @param {Partial<Tag>} change */
  function describe(key, change) {
    const tag = find(key);
    if (!tag) return;
    const { name, color, description, created } = tag;
    try { store.replace([key], [{ name, color, description, created: created || new Date().toISOString(), ...change }]); changed(); } catch (err) { failed(err); }
  }

  function flush() {
    if (!typed) return;
    const { key, text, timer } = typed;
    clearTimeout(timer);
    typed = null;
    describe(key, { description: text.trim().slice(0, LONGEST_TEXT) });
  }

  /**
   * On the pictures and in the list of definitions, with a way back. @param {string} from key @param {string | null} to another name, or null to remove it
   * @param {Tag[]} definitions what is there instead @param {string} text
   */
  async function retag(from, to, definitions, text) {
    const lib = library(), keys = [from, ...definitions.map((t) => tagKey(t.name))], before = store.tags.filter((t) => keys.includes(tagKey(t.name)));
    if (!lib) return;
    try {
      const undo = await lib.retag(from, to);
      store.replace([from], definitions);
      note = { text, label: 'Undo', run: async () => { await lib.undo(undo); store.replace(keys, before); note = null; } };
    } catch (err) { failed(err); }
    await reread();
  }

  /** @param {string} key @param {string} text typed @returns {Promise<boolean>} false: it keeps its name */
  async function rename(key, text) {
    const tag = find(key), name = cleanName(text), to = tagKey(name), other = to !== key ? find(to) : undefined;
    if (!tag || name === tag.name) return false;
    if (!to) { note = { text: 'A tag needs a name.', error: true }; return false; }
    if (other) { note = { text: `There is a tag ${other.name} already.`, error: true, label: `Merge ${tag.name} into it`, run: () => merge(key, to) }; return false; }
    const { color, description, created } = tag;
    if (open === key) open = to;
    await retag(key, name, [{ name, color, description, created }], `${tag.name} is called ${name} now`);
    return true;
  }

  /** @param {string} key @param {string} into */
  async function merge(key, into) {
    const tag = find(key), other = find(into);
    if (!tag || !other) return;
    const { name, color, description, created } = other;
    open = into;
    await retag(key, name, [{ name, color, description: description || tag.description, created }], `${tag.name} is ${name} now${usedBy(tag) ? `, on ${usedBy(tag, ' and ')}` : ''}`);
  }

  // ---------------------------------------------------------------- drawing

  const mergeMenu = createObjectMenu('tag-merge', 'Merge into', (key) => tags().filter((t) => t.key !== key).map((t) => ({ value: t.key, label: '', icon: plainChip(t), text: usedBy(t) || 'not used' })), (key, into) => { void merge(key, into).then(draw); });

  /** @param {Listed} tag */
  function body(tag) {
    const { name, color, description, key } = tag, used = usedBy(tag), word = wordOf(key), value = esc(key), own = !Object.values(TAG_COLORS).includes(color);
    const suggest = !word ? 'The word list of this app has no sentence for this tag' : word.text === description ? 'This is the sentence of the word list' : `Write: ${word.text}`;
    return `<div class="presets__body tag-window__fields">
      <label for="tag-name">Name</label><div class="tag-window__line"><input type="text" id="tag-name" data-field="name" data-key="${value}" maxlength="${LONGEST_TAG}" autocomplete="off" value="${esc(name)}"><code title="This finds it in the search">#${value}</code></div>
      <span>Colour</span><div class="tag-window__colors" role="group" aria-label="Colour">${Object.entries(TAG_COLORS).map(([label, c]) => `<button type="button" class="tag-window__color" style="--tag:${c}" data-panel-action="tag-color" data-value="${value} ${c}" aria-pressed="${c === color}" title="${label}" aria-label="${label}"></button>`).join('')}
        <label class="toolbar__button tag-window__own${own ? ' tag-window__own--on' : ''}" title="Any other colour">${own ? `<span class="tag-window__color" style="--tag:${color}"></span>` : ''}Own…<input type="color" data-field="color" data-key="${value}" value="${color}" aria-label="Own colour"></label></div>
      <label for="tag-text">Description</label><div class="tag-window__line"><textarea id="tag-text" data-field="description" data-key="${value}" rows="2" maxlength="${LONGEST_TEXT}">${esc(description)}</textarea><button type="button" class="toolbar__button" data-panel-action="tag-suggest" data-value="${value}" title="${esc(suggest)}"${!word || word.text === description ? ' disabled' : ''}>Suggest</button></div>
      <div class="tag-window__line tag-window__actions"><button type="button" class="toolbar__button" data-panel-action="tag-show" data-value="${value}"${used ? '' : ' disabled title="No project has it"'}>Show projects</button>
        <button type="button" class="toolbar__button" data-panel-action="tag-merge" data-value="${value}" aria-haspopup="menu" title="Give its projects another tag instead"${tags().length > 1 ? '' : ' disabled'}>Merge into ▾</button>
        <button type="button" class="toolbar__button" data-panel-action="tag-remove" data-value="${value}" title="Take it off every project and delete it">Remove</button></div></div>`;
  }

  function html() {
    const all = tags(), text = cleanName(/** @type {HTMLInputElement | null} */ (shown?.root.querySelector('[data-field="find"]'))?.value || ''), key = tagKey(text);
    const sorted = order === 'name' ? [...all].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: 'base' })) : all;
    const row = (/** @type {Listed} */ t) => `<li class="presets__row${open === t.key ? ' presets__row--open' : ''}"><div class="presets__line"><button type="button" class="presets__fold tag-window__fold" data-panel-action="tag-fold" data-value="${esc(t.key)}" aria-expanded="${open === t.key}"><span class="presets__arrow" aria-hidden="true">${open === t.key ? '▾' : '▸'}</span>${plainChip(t)}`
      + `<span class="presets__count">${usedBy(t) || 'not used'}</span><span class="tag-window__text">${open === t.key ? '' : esc(t.description)}</span></button></div>${open === t.key ? body(t) : ''}</li>`;
    const create = key && !all.some((t) => t.key === key) ? `<li class="presets__row"><div class="presets__line"><button type="button" class="presets__fold tag-window__fold" data-panel-action="tag-create" data-value="${esc(text)}"><span class="presets__arrow" aria-hidden="true">+</span>${plainChip(unknownTag(text))}<span class="presets__count">create this tag (Enter)</span></button></div></li>` : '';
    return `<p class="presets__note${note?.error ? ' presets__note--error' : ''}" role="status">${note ? `${esc(note.text)}${note.label ? ` <button type="button" class="setting__link" data-panel-action="tag-note">${esc(note.label)}</button>` : ''}` : ''}</p>
      ${all.length || create ? `<ul class="presets__list">${create}${ranked(sorted, text).map(row).join('')}</ul>` : '<p class="presets__empty">A tag is a word that you give to projects or single pictures, to find them again. Type one above to make it, or use the tag button on a project.</p>'}`;
  }

  function draw() {
    if (!shown) return;
    const active = document.activeElement;
    later = !!active?.matches('[data-field="name"], [data-field="description"]') && shown.root.contains(active);
    if (!later) shown.draw();
  }

  // ---------------------------------------------------------------- what a click and the keys do

  /** @param {string} action @param {HTMLElement} el */
  async function act(action, el) {
    const value = el.dataset.value || '', tag = find(value), last = note;
    if (action === 'tag-merge') { mergeMenu.toggle(el, value); return; }
    flush();
    note = null;
    if (action === 'tag-order') { order = order === 'used' ? 'name' : 'used'; orderLabel(); }
    if (action === 'tag-fold') open = open === value ? '' : value;
    if (action === 'tag-create') create(value);
    if (action === 'tag-note') { try { await last?.run?.(); await reread(); } catch (err) { failed(err); } }
    if (action === 'tag-color') { const [key, color] = value.split(' '); describe(key, { color }); }
    if (action === 'tag-suggest') { const before = tag?.description; describe(value, { description: wordOf(value)?.text || '' }); if (before) note = { text: 'The description is that of the word list now', label: 'Undo', run: () => { describe(value, { description: before }); note = null; } }; }
    if (action === 'tag-remove' && tag) { open = ''; await retag(value, null, [], `Removed ${tag.name}${usedBy(tag) ? ` from ${usedBy(tag, ' and ')}` : ''}`); }
    if (action === 'tag-show') { /** @type {HTMLDialogElement | null} */ (document.querySelector('dialog[open]'))?.close(); show(value); }
    draw();
  }

  /** @param {string} name */
  function create(name) {
    try { define(name); } catch (err) { failed(err); return; }
    open = tagKey(name);
    if (shown) $(shown.root, '[data-field="find"]').value = '';
    changed();
  }

  function orderLabel() { if (shown) $(shown.root, '[data-role="order"]').textContent = ORDERS[order]; }

  /** @param {string} [key] the one to unfold */
  function openWindow(key = '') {
    note = null;
    open = key;
    const panel = dialog.panel({ title: 'Tags', onAction: act, render: () => `<div class="presets tag-window"><div class="tag-window__tools">
      <input type="text" data-field="find" maxlength="60" autocomplete="off" placeholder="Find or create a tag" aria-label="Find or create a tag">
      <button type="button" class="toolbar__button" data-panel-action="tag-order" title="By how often they are used, or by name"><span class="tag-window__label">Order:</span> <span data-role="order"></span></button></div><div data-role="list"></div></div>` });
    const root = /** @type {HTMLElement} */ (document.querySelector('.tag-window')), set = htmlUpdater($(root, '[data-role="list"]')), field = /** @type {HTMLInputElement} */ ($(root, '[data-field="find"]'));
    shown = { root, draw: () => set(html()) };
    orderLabel();
    draw();
    void panel.done.then(() => { flush(); if (shown?.root === root) shown = null; });

    root.addEventListener('input', (e) => {
      const el = /** @type {HTMLInputElement} */ (e.target), id = el.dataset.key || '';
      if (el === field) { note = null; draw(); }
      if (el.dataset.field !== 'description') return;
      clearTimeout(typed?.timer);
      typed = { key: id, text: el.value, timer: setTimeout(flush, PAUSE) };
    });
    root.addEventListener('change', async (e) => {
      const el = /** @type {HTMLInputElement} */ (e.target), id = el.dataset.key || '';
      if (el.dataset.field === 'color') describe(id, { color: el.value.toLowerCase() });
      if (el.dataset.field === 'name') {
        const name = find(id)?.name || '';
        if (!await rename(id, el.value) && el.isConnected) el.value = name;
      }
      draw();
    });
    root.addEventListener('focusout', (e) => {
      if (/** @type {HTMLElement} */ (e.target).dataset.field === 'description') flush();
      if (later) setTimeout(draw); // the focus is at its next place then
    });
    root.addEventListener('keydown', (e) => {
      const el = /** @type {HTMLInputElement} */ (e.target);
      if (e.key !== 'Enter' || e.isComposing || !(el instanceof HTMLInputElement) || el.type !== 'text') return;
      e.preventDefault(); // it would close the window
      if (el !== field) { el.blur(); return; }
      const name = cleanName(field.value), there = find(tagKey(name));
      if (there) open = there.key; else if (tagKey(name)) create(name);
      draw();
    });
    if (key) $$(root, '[data-panel-action="tag-fold"]').find((el) => el.dataset.value === key)?.scrollIntoView({ block: 'nearest' });
    if (!matchMedia('(pointer: coarse)').matches) field.focus({ preventScroll: true });
  }

  return { open: openWindow, /** The tags or projects have changed. */ refresh: draw };
}

export { createTagWindow };
