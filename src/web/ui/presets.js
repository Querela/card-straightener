// @ts-check
/* The presets of an app (plan 50): the button in the toolbar and its window, the same in every app. The list is in
 * ../lib/presets.js; what an app has as settings, and how they are set, comes from the app (`PresetApp`).
 */
import { createObjectMenu, createToasts, esc } from './components.js';
import { menuIcon, registerIcons, ACCENT, disc, INK, path, rect } from './icons.js';
import { changedFields, cleanPresets, createPresetStore, defaultsEntry, freeName, isPresets, layered, LONGEST_NAME, merged, newId, presetsFile, withoutPreset, withPreset } from '../lib/presets.js';
import { downloadBlob } from '../lib/warp.js';

/** @typedef {import('../lib/presets.js').Preset} Preset @typedef {import('../lib/presets.js').Presets} Presets */
/** @typedef {import('../lib/presets.js').Parts} Parts @typedef {import('../lib/presets.js').Field} Field @typedef {import('../lib/presets.js').Values} Values */
/** @typedef {{label: string, run: () => void}} Action */
/**
 * What an app says about its presets.
 * @typedef {object} PresetApp
 * @property {import('../lib/presets.js').App} app
 * @property {string} name of the app
 * @property {ReturnType<typeof import('./components.js').createDialog>} dialog
 * @property {ReturnType<typeof createToasts>} toasts
 * @property {Field[]} fields the settings that change the result, in the order of the page; empty: the app has none
 * @property {Field[]} viewFields what is only shown; empty: nothing that a preset could keep
 * @property {string[][]} [together] names of settings that mean something only together
 * @property {Required<Parts>} defaults
 * @property {{name: string, note: string, settings: Values}[]} [builtIn] each with only the settings that it changes
 * @property {() => Required<Parts>} current
 * @property {(parts: Parts) => Parts} clean only what is valid, the rest as the defaults
 * @property {(parts: Parts, label: string, preset: Preset | null) => void | string | Promise<void | string>} apply set these settings, this view, or both; preset: where they come from. The answer is what the message says in addition
 * @property {boolean} [inHistory] the settings are steps of Undo; else the message has a button for it
 * @property {() => import('../lib/maker.js').Maker} maker
 * @property {string} shown what the view is, in words
 * @property {string} [left] what belongs to one picture and is not saved
 */

const UNDO_MS = 10000, LARGEST = 5e6; // bytes of a file with presets
const NAMES = /** @type {Record<string, string>} */ ({ picker: 'Corner picker', bleed: 'Print bleed', lineart: 'Line art', info: 'Card info' });
const many = (/** @type {number} */ n, /** @type {string} */ what) => `${n} ${what}${n === 1 ? '' : 's'}`;

registerIcons({
  'preset-apply': {
    all: rect(3, 3, 24, 14, 2, INK) + path('M8 10L13 14.5L22 6', ACCENT, 2),
    changed: path('M3 5H27M3 15H27', INK, 1.4) + path('M3 10H27', ACCENT, 2) + disc(18, 10, 3.2, ACCENT),
    settings: path('M3 5H27M3 10H27M3 15H27', INK, 1.4) + disc(10, 5, 2.6, ACCENT) + disc(20, 10, 2.6, ACCENT) + disc(13, 15, 2.6, ACCENT),
    view: path('M3 10Q9 3 15 3Q21 3 27 10Q21 17 15 17Q9 17 3 10z', INK, 1.5) + disc(15, 10, 3, ACCENT),
  },
  preset: {
    update: path('M21.5 7A7.5 7.5 0 1 0 22.5 11.5M22.5 2.5V7.5H17.5', INK, 1.7),
    rename: path('M9 16.5L10 12L20.5 2.5L24 6L13.5 15.5z', INK, 1.5) + path('M4 18H26', ACCENT, 1.5),
    file: path('M5 9V17H21V9', INK, 1.6) + path('M13 2V13M9 9L13 13L17 9', ACCENT, 1.6),
    remove: path('M8 5H22M12.5 5V2.5H17.5V5M9.5 5L10.5 18H19.5L20.5 5', INK, 1.5),
  },
});

// ==========================================================================
// Section: files
// ==========================================================================

/** A file with a list of presets. @param {string} name @param {Presets} data */
function savePresetsFile(name, data) { downloadBlob(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }), name); }

/**
 * Put the presets of a file into the list. @param {ReturnType<typeof createPresetStore>} store @param {any} raw
 * @returns {{added: Preset[], known: number, undo: () => void}} throws if they cannot be read or kept
 */
function addPresets(store, raw) {
  const { data, added, known } = merged(store.data, cleanPresets(raw));
  if (!added.length && !known) throw new Error('it holds no presets that can be used');
  if (added.length) store.set(data);
  return { added, known, undo: () => store.set(added.reduce((d, p) => withoutPreset(d, p.id), store.data)) };
}

/** What happened to the presets of a file. @param {{added: Preset[], known: number}} done @param {string} [app] the open one */
function addedText({ added, known }, app) {
  const others = [...new Set(added.filter((p) => p.app !== app).map((p) => NAMES[p.app]))];
  return [added.length === 1 ? `Added the preset ${added[0].name}` : added.length ? `Added ${added.length} presets` : 'No new presets', others.length ? ` (${app && others.length ? 'in ' : ''}${others.join(', ')})` : '',
    known ? `; ${known === 1 ? 'one is' : `${known} are`} here already` : ''].join('');
}

/** The files with presets among others, as they are dropped or opened. @param {File[]} files @returns {Promise<{found: {file: File, raw: any}[], rest: File[]}>} */
async function findPresets(files) {
  /** @type {{file: File, raw: any}[]} */ const found = [], /** @type {File[]} */ rest = [];
  for (const file of files) {
    let raw = null;
    if (/\.json$/i.test(file.name) && file.size <= LARGEST) try { raw = JSON.parse(await file.text()); } catch { /* somebody else says so */ }
    if (isPresets(raw)) found.push({ file, raw }); else rest.push(file);
  }
  return { found, rest };
}

// ==========================================================================
// Section: the button and the window
// ==========================================================================

/** @param {HTMLElement} button @param {PresetApp} app @param {Pick<Storage, 'getItem' | 'setItem'>} [storage] of the gallery, whose example must not get into the list of an app */
function createPresets(button, app, storage) {
  const { dialog, toasts, fields, viewFields } = app;
  const store = createPresetStore(() => redraw(), storage);
  /** @type {Set<string>} */ const unfolded = new Set(), /** @type {Set<string>} */ complete = new Set(); // rows; those with all values
  /** What happened last, in the window: a toast could not be clicked below it. @type {{text: string, error?: boolean, undo?: () => void} | null} */ let note = null;
  /** @type {(() => void) | null} */ let redrawWindow = null;
  const redraw = () => redrawWindow?.();
  const own = () => store.data.presets.filter((p) => p.app === app.app);
  const find = (/** @type {string} */ id) => own().find((p) => p.id === id);

  /** @param {any} err */
  const failed = (err) => { note = { text: `Not done: ${err?.message || err}`, error: true }; };

  // ---------------------------------------------------------------- what a preset changes

  /** The defaults that it was saved with, or those of today if they are not known. @param {Preset} p @returns {{values: Required<Parts>, known: boolean}} */
  function defaultsOf(p) {
    const then = store.data.defaults.find((d) => d.id === p.defaults)?.values;
    return { known: !!then, values: { settings: { ...app.defaults.settings, ...then?.settings }, view: { ...app.defaults.view, ...then?.view } } };
  }
  const partsOf = (/** @type {Preset} */ p) => app.clean({ ...(p.settings && fields.length ? { settings: p.settings } : {}), ...(p.view ? { view: p.view } : {}) });
  /** @param {Preset} p */
  function changesOf(p) {
    const parts = partsOf(p), { values, known } = defaultsOf(p);
    return { parts, values, known, settings: parts.settings ? changedFields(fields, parts.settings, values.settings) : [], view: parts.view ? changedFields(viewFields, parts.view, values.view) : [] };
  }
  /** The settings now are those of the preset; of one without settings: the view. @param {Preset} p @param {Required<Parts>} now */
  function inUse(p, now) {
    const { settings, view } = partsOf(p);
    return settings ? !changedFields(fields, settings, now.settings).length : !!view && !changedFields(viewFields, view, now.view).length;
  }

  // ---------------------------------------------------------------- changing the list

  /**
   * The name, the text and what to keep.
   * @param {{title: string, confirm: string, name?: string, description?: string, id?: string, parts?: {settings: boolean, view: boolean}}} o parts: ask what to keep
   */
  async function ask({ title, confirm, name = '', description = '', id, parts }) {
    const now = app.current(), choose = !!parts && fields.length > 0 && viewFields.length > 0; // an app with only one of the two has no choice
    const count = changedFields(fields, now.settings, app.defaults.settings).length;
    const box = (/** @type {string} */ part, /** @type {boolean} */ on, /** @type {string} */ label, /** @type {string} */ about) => `<label class="preset-form__check"><input type="checkbox" name="${part}"${on ? ' checked' : ''}> <span>${label}</span><small>${esc(about)}</small></label>`;
    const answer = await dialog.form({
      title, narrow: true,
      html: `<label class="preset-form__field">Name <input class="dialog__input" type="text" name="name" maxlength="${LONGEST_NAME}" autocomplete="off" data-first value="${esc(name)}"></label>
        <label class="preset-form__field">Description (optional) <textarea class="dialog__input" name="description" rows="2" maxlength="1000">${esc(description)}</textarea></label>
        ${choose ? box('settings', !!parts?.settings, 'Settings of the result', `All of them; ${count === 1 ? '1 differs' : `${count} differ`} from the defaults`) + box('view', !!parts?.view, 'What is shown', app.shown) : ''}
        ${parts && app.left ? `<p class="presets__meta">${esc(app.left)}</p>` : ''}`,
      buttons: [{ label: confirm, value: 'ok', primary: true }, { label: 'Cancel', value: '' }],
      check: ({ texts, checked }) => (!texts.name ? 'It needs a name.'
        : freeName(own(), app.app, texts.name, id) !== texts.name ? 'There is a preset with this name already.'
          : choose && !checked.size ? 'Choose at least one of the two.' : ''),
    });
    return answer.value ? { name: answer.texts.name, description: answer.texts.description || '', settings: choose ? answer.checked.has('settings') : fields.length > 0, view: choose ? answer.checked.has('view') : viewFields.length > 0 } : null;
  }

  /** The current settings as a preset. @param {Pick<Preset, 'id' | 'name' | 'description' | 'created'>} about @param {{settings: boolean, view: boolean}} which */
  async function keep(about, which) {
    const { settings, view } = app.current(), maker = app.maker();
    const defaults = await defaultsEntry(app.app, maker.version || '', app.defaults);
    store.set(withPreset(store.data, { ...about, app: app.app, updated: new Date().toISOString(), maker, defaults: defaults.id, ...(which.settings ? { settings } : {}), ...(which.view ? { view } : {}) }, defaults));
  }

  async function saveCurrent() {
    const answer = await ask({ title: 'Save as preset', confirm: 'Save', parts: { settings: true, view: false } });
    if (answer) {
      const id = newId();
      try {
        await keep({ id, name: answer.name, description: answer.description, created: new Date().toISOString() }, answer);
        unfolded.add(id);
        note = { text: `Saved ${answer.name}` };
      } catch (err) { failed(err); }
    }
    open(true);
  }

  /** Put a preset back as it was, with its defaults. @param {Preset} p @param {Presets} before */
  const back = (p, before) => () => { store.set(withPreset(store.data, p, before.defaults.find((d) => d.id === p.defaults))); };

  /** An entry of ⋮. @param {string} id @param {string} what */
  async function manage(id, what) {
    const p = find(id), before = store.data;
    if (!p) { redraw(); return; } // removed in another tab
    try {
      if (what === 'file') savePresetsFile(`${p.name.replace(/[^\p{L}\p{N} ._-]+/gu, '_')}-preset.json`, presetsFile(before, [p]));
      if (what === 'remove') { store.set(withoutPreset(before, id)); note = { text: `Deleted ${p.name}`, undo: back(p, before) }; }
      if (what === 'update') { await keep(p, { settings: !!p.settings, view: !!p.view }); note = { text: `${p.name} has the current settings now`, undo: back(p, before) }; }
      if (what === 'rename') {
        const answer = await ask({ title: 'Name and description', confirm: 'Save', name: p.name, description: p.description, id });
        if (answer) store.set(withPreset(store.data, { ...(find(id) || p), name: answer.name, description: answer.description }));
        open(true);
      }
    } catch (err) { failed(err); }
    redraw();
  }

  /** Files with presets go into the list, wherever they are opened. @param {File[]} files @param {boolean} [inWindow] @returns {Promise<File[]>} the others */
  async function takeFiles(files, inWindow = false) {
    const { found, rest } = await findPresets(files);
    for (const { file, raw } of found) {
      try {
        const done = addPresets(store, raw), text = addedText(done, app.app), undo = done.added.length ? done.undo : undefined;
        if (inWindow) note = { text, undo };
        else toasts.show(`${text}.${done.added.some((p) => p.app === app.app) ? ' The sliders button at the top right lists them.' : ''}`, 'ok', UNDO_MS, undo && { label: 'Undo', run: undo });
      } catch (err) {
        const text = `${file.name} cannot be used: ${/** @type {Error} */ (err).message}`;
        if (inWindow) note = { text, error: true }; else toasts.show(text, 'error', 9000);
      }
    }
    return rest;
  }

  // ---------------------------------------------------------------- applying

  /** What an entry of the ▾ at Apply sets. @param {Preset} p @param {string} how @param {Required<Parts>} now @returns {Parts} */
  function chosen(p, how, now) {
    const { parts, settings: changed } = changesOf(p), { settings, view } = parts;
    if (how === 'changed' && settings) return { settings: layered(now.settings, settings, changed.map((f) => f.name), app.together) }; // laid over the current ones
    if (how === 'settings') return { settings };
    return how === 'view' ? { view } : parts;
  }

  /** The values that would be different after setting these parts. @param {Parts} parts @param {Required<Parts>} now @returns {Field[]} */
  const changesNow = ({ settings, view }, now) => [...(settings ? changedFields(fields, settings, now.settings) : []), ...(view ? changedFields(viewFields, view, now.view) : [])];
  const nowText = (/** @type {number} */ n) => (n ? `Changes ${many(n, 'value')} now` : 'Changes nothing now');

  /** @param {Parts} parts @param {string} label of the step @param {string} text of the message @param {Preset | null} [preset] */
  async function set(parts, label, text, preset = null) {
    const before = app.current(), back = !app.inHistory || !parts.settings;
    /** @type {HTMLDialogElement | null} */ (document.querySelector('dialog[open]'))?.close();
    const more = await app.apply(parts, label, preset);
    const undo = async () => { await app.apply({ ...(parts.settings ? { settings: before.settings } : {}), ...(parts.view ? { view: before.view } : {}) }, 'earlier settings', null); };
    toasts.show(`${text}${more ? ` ${more}` : ''}${back ? '' : ' Undo brings back the earlier settings.'}`, 'ok', back ? UNDO_MS : 5000, back ? { label: 'Undo', run: () => { void undo(); } } : undefined);
  }

  /** @param {string} id @param {string} how an entry of the ▾ at Apply */
  async function apply(id, how) {
    const p = find(id);
    if (!p) { redraw(); return; }
    const parts = chosen(p, how, app.current());
    if (how === 'changed') await set(parts, `changes of preset ${p.name}`, `Applied ${many(changesOf(p).settings.length, 'changed setting')} of ${p.name}.`, p);
    else if (how === 'settings') await set(parts, `preset ${p.name}`, `Applied the settings of ${p.name}.`, p);
    else if (how === 'view') await set(parts, `view of preset ${p.name}`, `Applied what ${p.name} shows.`, p);
    else await set(parts, `preset ${p.name}`, `Applied ${p.name}.`, p);
  }

  const applyMenu = createObjectMenu('preset-apply', 'Apply', (id) => {
    const p = find(id);
    if (!p) return [];
    const { parts, settings } = changesOf(p), n = settings.length, both = !!parts.settings && !!parts.view, now = app.current();
    const entry = (/** @type {string} */ value, /** @type {string} */ label, /** @type {string} */ text, mod = '') => ({ value, label, text: mod ? text : `${nowText(changesNow(chosen(p, value, now), now).length)}. ${text}`, mod, icon: menuIcon('preset-apply', value) });
    return [
      entry('all', both ? 'Everything' : 'All settings', both ? 'All settings and what is shown' : 'Also those that are at their default'),
      entry('changed', `Only the ${many(n, 'changed setting')}`, n ? `The other settings${parts.view ? ' and the view' : ''} stay as they are` : 'All of them are at their default', n ? '' : 'disabled'),
      ...(both ? [entry('settings', 'Only the settings', 'All of them; the view stays as it is'), entry('view', 'Only what is shown', 'The settings stay as they are')] : []),
    ];
  }, (id, how) => { void apply(id, how); });
  const manageMenu = createObjectMenu('preset', 'Preset', () => [
    ['update', 'Update with the current settings', 'It then has the settings of now instead of its own'], ['rename', 'Rename and describe…', ''],
    ['file', 'Save as file', 'JSON, for another browser or device'], ['remove', 'Delete', ''],
  ].map(([value, label, text]) => ({ value, label, text, icon: menuIcon('preset', value) })), (id, what) => { void manage(id, what); });

  // ---------------------------------------------------------------- the window

  /** A part of a table with a row per setting: group, setting, value; with the current value where it is another one. A line separates it from the part above. @param {Field[]} list @param {Field[]} changed @param {Values} from @param {Values} to @param {Values} now @param {string} [group] instead of those of the fields */
  function table(list, changed, from, to, now, group) {
    const other = changedFields(list, to, now);
    let last = '';
    const rows = list.map((f) => {
      const name = group || f.group, first = name !== last, value = (/** @type {Values} */ all) => esc(f.text(all[f.name] ?? null, all));
      last = name;
      return `<tr><th scope="row">${first ? esc(name) : ''}</th><td>${esc(f.label)}</td><td>${changed.includes(f) ? `<span class="presets__from">${value(from)} →</span> <b>${value(to)}</b>` : value(to)}${other.includes(f) ? ` <span class="presets__now">now ${value(now)}</span>` : ''}</td></tr>`;
    });
    return rows.length ? `<tbody>${rows.join('')}</tbody>` : '';
  }

  /** @param {Preset} p @param {Required<Parts>} now */
  function details(p, now) {
    const { parts, values, known, settings, view } = changesOf(p), all = complete.has(p.id), day = new Date(p.updated).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
    const since = known && parts.settings ? changedFields(fields, values.settings, app.defaults.settings) : [];
    const other = changesNow(parts, now), hidden = all ? 0 : other.filter((f) => !settings.includes(f) && !view.includes(f)).length;
    const rows = (parts.settings ? table(all ? fields : settings, settings, values.settings, parts.settings, now.settings) : '') + (parts.view ? table(all ? viewFields : view, view, values.view, parts.view, now.view, fields.length ? 'What is shown' : undefined) : '');
    return `<div class="presets__body">
      ${p.description ? `<p class="presets__text">${esc(p.description)}</p>` : ''}
      <p class="presets__meta">${esc([day, p.maker?.version && `version ${p.maker.version}`].filter(Boolean).join(', '))}${hidden ? ` · <span class="presets__now">${hidden === other.length ? '' : `${hidden} of the ${other.length} `}different now only under Show all values</span>` : ''}</p>
      ${rows ? `<table class="presets__values">${rows}</table>` : '<p class="presets__meta">Everything is at its default.</p>'}
      ${parts.settings && !known ? '<p class="presets__meta">The defaults of its time are not known; it is compared with those of today.</p>' : ''}
      ${since.length ? `<p class="presets__meta">Other defaults since then: ${esc(since.map((f) => `${f.label} ${f.text(app.defaults.settings[f.name] ?? null, app.defaults.settings)}`).join(', '))}.</p>` : ''}
      <button type="button" class="setting__link" data-panel-action="values" data-value="${p.id}">${all ? 'Show only what is changed' : 'Show all values'}</button></div>`;
  }

  /** @param {{id: string, name: string, count: string, other: number, used: boolean, body: () => string, buttons: string}} o */
  function row({ id, name, count, other, used, body, buttons }) {
    const open = unfolded.has(id);
    return `<li class="presets__row${open ? ' presets__row--open' : ''}"><div class="presets__line">
      <button type="button" class="presets__fold" data-panel-action="fold" data-value="${esc(id)}" aria-expanded="${open}"><span class="presets__arrow" aria-hidden="true">${open ? '▾' : '▸'}</span><span class="presets__name" title="${esc(name)}">${esc(name)}</span>${used ? '<span class="presets__use">in use</span>' : ''}<span class="presets__count">${esc(count)}${other ? ` · <span class="presets__now">${other} different now</span>` : ''}</span></button>
      <span class="presets__buttons">${buttons}</span></div>${open ? body() : ''}</li>`;
  }

  function html() {
    const now = app.current(), list = own(), builtIn = app.builtIn || [];
    const presets = list.map((p) => {
      const { parts, settings, view } = changesOf(p), id = esc(p.id), name = esc(p.name);
      const count = !fields.length ? `${view.length} changed` : parts.settings ? `${settings.length} changed${parts.view ? ' · with view' : ''}` : 'only the view';
      return row({ id: p.id, name: p.name, count, other: changesNow(parts, now).length, used: inUse(p, now), body: () => details(p, now),
        buttons: `${parts.settings ? `<span class="combo-button"><button type="button" class="combo-button__main" data-panel-action="apply" data-value="${id}" aria-label="Apply ${name}">Apply</button><button type="button" class="combo-button__toggle" data-panel-action="how" data-value="${id}" aria-haspopup="menu" title="Apply only a part" aria-label="Apply only a part of ${name}">▾</button></span>`
          : `<button type="button" class="toolbar__button" data-panel-action="apply" data-value="${id}" aria-label="Apply ${name}">Apply</button>`}
          <button type="button" class="toolbar__button toolbar__button--icon" data-panel-action="more" data-value="${id}" aria-haspopup="menu" title="Update, rename, save as file, delete" aria-label="More for ${name}">⋮</button>` });
    });
    const fixed = builtIn.map(({ name, note: about, settings }, i) => {
      const has = fields.filter((f) => f.name in settings), all = { ...app.defaults.settings, ...settings };
      return row({ id: `built-in:${i}`, name, count: many(has.length, 'setting'), other: changedFields(has, all, now.settings).length, used: false,
        body: () => `<div class="presets__body">${about ? `<p class="presets__text">${esc(about)}</p>` : ''}<table class="presets__values">${table(has, changedFields(has, all, app.defaults.settings), app.defaults.settings, all, now.settings)}</table></div>`,
        buttons: `<button type="button" class="toolbar__button" data-panel-action="built-in" data-value="${i}" aria-label="Apply ${esc(name)}">Apply</button>` });
    });
    return `<div class="presets"><div class="presets__tools">
        <button type="button" class="toolbar__button toolbar__button--primary" data-panel-action="save">Save current settings…</button>
        <button type="button" class="toolbar__button" data-panel-action="reset" title="${fields.length ? 'Every setting' : 'Everything that a preset can hold'} back to its default">Reset all</button>
        <button type="button" class="toolbar__button" data-panel-action="load" title="Add the presets of a file; none here is replaced">Load…</button></div>
      <p class="presets__note${note?.error ? ' presets__note--error' : ''}" role="status">${note ? `${esc(note.text)}${note.undo ? ' <button type="button" class="setting__link" data-panel-action="undo">Undo</button>' : ''}` : ''}</p>
      ${builtIn.length ? '<h3 class="presets__heading">Yours</h3>' : ''}
      ${presets.length ? `<ul class="presets__list">${presets.join('')}</ul>` : '<p class="presets__empty">A preset keeps the settings under a name, to use them again for other cards. Set everything as you like it, then save it here.</p>'}
      ${fixed.length ? `<h3 class="presets__heading">Built in <span>· each changes only its own settings and leaves the others</span></h3><ul class="presets__list">${fixed.join('')}</ul>` : ''}</div>`;
  }

  /** @param {string} action @param {HTMLElement} el */
  function act(action, el) {
    const id = el.dataset.value || '';
    if (action === 'how') { applyMenu.toggle(el, id); return undefined; }
    if (action === 'more') { manageMenu.toggle(el, id); return undefined; }
    const last = note;
    note = null;
    if (action === 'fold') { if (!unfolded.delete(id)) unfolded.add(id); }
    if (action === 'values') { if (!complete.delete(id)) complete.add(id); }
    if (action === 'undo') { try { last?.undo?.(); } catch (err) { failed(err); } }
    if (action === 'save') return saveCurrent();
    if (action === 'apply') return apply(id, 'all');
    if (action === 'load') input.click();
    if (action === 'reset') return fields.length ? set({ settings: app.defaults.settings }, 'all settings reset', 'All settings are at their default.') : set({ view: app.defaults.view }, 'view reset', 'Everything is at its default.');
    if (action === 'built-in') {
      const p = app.builtIn?.[Number(id)];
      if (p) return set({ settings: { ...app.current().settings, ...p.settings } }, `preset ${p.name}`, `Applied ${p.name}.`);
    }
    return undefined;
  }

  /** @param {boolean} [again] after a question that took its place: with the message */
  function open(again = false) {
    if (!again) { note = null; complete.clear(); }
    const panel = dialog.panel({ title: `Presets: ${app.name}`, render: html, onAction: act });
    redrawWindow = panel.refresh;
    void panel.done.then(() => { if (redrawWindow === panel.refresh) redrawWindow = null; });
  }

  const TITLE = 'Presets: keep the settings under a name and use them again (R)';
  /** The tooltip names the preset that is in use. Only when somebody is about to read it: the app has no settings yet while it is starting. */
  function describe() {
    const list = own(), now = list.length ? app.current() : null, used = now && list.find((p) => inUse(p, now));
    button.title = `${TITLE}${used ? `. In use: ${used.name}` : ''}`;
  }

  const input = Object.assign(document.createElement('input'), { type: 'file', accept: '.json,application/json', multiple: true, hidden: true });
  input.dataset.role = 'preset-file';
  input.addEventListener('change', async () => {
    const rest = await takeFiles([...(input.files || [])], true);
    if (rest.length) note = { text: `${rest[0].name} holds no presets`, error: true };
    input.value = '';
    redraw();
  });
  document.body.append(input);
  button.addEventListener('click', () => open());
  for (const type of ['pointerenter', 'focus']) button.addEventListener(type, describe);
  button.title = TITLE;
  return { open, takeFiles };
}

/** The entry in the help of an app. @param {string} what a preset keeps @param {string} [more] about this app */
const presetsHelp = (what, more = '') => `<li>The sliders at the right end of the toolbar (<kbd>R</kbd>) open the <i>Presets</i>: ${what} under a name of your own, to use again for other cards. A row unfolds to what the preset changes. ${more}<i>Reset all</i> goes back to the defaults. The library saves the presets with <i>Backup ▾</i>.</li>`;

export { addedText, addPresets, createPresets, findPresets, presetsHelp };
