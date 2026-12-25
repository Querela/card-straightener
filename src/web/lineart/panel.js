// @ts-check
/* The side panel of the line art page: the quick sliders, one foldable group per step, and the layers.
 * Built once from `FIELDS`, then only updated, so a slider keeps its focus while it moves.
 */
import { esc } from '../picker/ui.js';
import { legendNotes } from './palettes.js';
import { defaultOf, FIELDS, optionOf, PRESETS, presetOf, STEPS, usesPens } from './settings.js';
import { MARK_NAMES } from './stage.js';

/** @typedef {import('./settings.js').Field} Field @typedef {import('./settings.js').Settings} Settings */

const MARK_SIZES = [['auto', 'automatic'], ['small', 'small'], ['medium', 'medium'], ['large', 'large']];
const PRESET_NAMES = /** @type {Record<string, [string, string]>} */ ({
  simple: ['Simple', 'Few lines and large areas: for small children'], balanced: ['Balanced', 'The default'], detailed: ['Detailed', 'Nearly all lines, small areas'],
});
const LAYOUTS = /** @type {Record<string, string>} */ ({ unknown: 'Unknown layout: the whole card without its border is taken as art.' });

/** Layers of the Layers tab, bottom to top. */
export const LAYERS = [
  { name: 'art', label: 'Card', info: 'the art before anything is removed' },
  { name: 'filled', label: 'Text removed', info: 'what the lines are drawn from' },
  { name: 'flat', label: 'Flat colours', info: 'the picture in a few colours' },
  { name: 'subject', label: 'Subject', info: 'the background is shaded' },
  { name: 'edges', label: 'Edges', info: 'how sure the edge detector is' },
  { name: 'drawing', label: 'Drawn style', info: 'lines as an illustrator would draw them' },
  { name: 'ink', label: 'Dark strokes', info: 'dark lines of the artist' },
  { name: 'borders', label: 'Colour borders', info: 'borders between the flat colours' },
  { name: 'lines', label: 'Lines', info: 'the chosen lines, all with one width' },
  { name: 'result', label: 'Result', info: 'the finished drawing' },
];

/** @param {Field} f */
function row(f) {
  const id = `field-${f.name}`;
  const reset = `<button type="button" class="setting__reset" data-reset="${f.name}" title="Back to the default" aria-label="Reset ${esc(f.label)}" hidden>↺</button>`;
  const control = f.kind === 'range' ? `<input id="${id}" type="range" name="${f.name}" min="${f.min}" max="${f.max}" step="${f.by}"><output for="${id}"></output>`
    : f.kind === 'check' ? `<input id="${id}" type="checkbox" name="${f.name}"><span></span>`
      : `<select id="${id}" class="bleed-panel__select setting__select" name="${f.name}">${(f.options || []).map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join('')}</select>`;
  return `<div class="setting setting--${f.kind}" title="${esc(f.title)}"><label class="setting__label" for="${id}">${esc(f.label)}</label>${control}${reset}</div>`;
}

/**
 * @param {HTMLElement} settingsRoot @param {HTMLElement} layersRoot
 * @param {{onSetting: (name: string, value: any, label: string, step: number, done: boolean) => void, onPreset: (name: string) => void,
 *   onBelow: (opacity: number) => void, onWindow: (how: string) => void, onMarkSize: (i: number, size: string) => void, onRemoveMark: (i: number) => void,
 *   onLayer: (name: string, opacity: number) => void, onModel: (name: string) => void, onPalette: (id: string) => void, onShowPalette: () => void, onStep: (n: number) => void}} on
 *   onPalette: '', 'names', the id of a palette, or 'load' for a file;
 *   done: false while a slider moves
 */
export function createPanel(settingsRoot, layersRoot, on) {
  const rows = (/** @type {number} */ step) => FIELDS.filter((f) => f.step === step).map(row);
  const [numbersOn, ...penRows] = rows(7);
  // The legend is chosen from a list that changes; what is about pens hides without them.
  const numbersGroup = `${numbersOn}<div class="setting setting--select" title="What stands beside the numbers"><label class="setting__label" for="field-palette">Legend</label>
      <select id="field-palette" class="bleed-panel__select setting__select" data-role="palette"></select><span></span></div>
    <div data-role="pens"><div class="setting setting--select"><span></span><button type="button" class="setting__button" data-show-palette title="What the palette is and its pens; take the tick off those that you do not have">Show the palette…</button></div>${penRows.join('')}</div>`;
  const quick = FIELDS.filter((f) => f.step === 0);
  settingsRoot.innerHTML = `<div class="quick-settings">
      <div class="quick-settings__presets" role="group" aria-label="Preset">${Object.keys(PRESETS).map((p) =>
        `<button type="button" class="quick-settings__preset" data-preset="${p}" title="${esc(PRESET_NAMES[p][1])}">${PRESET_NAMES[p][0]}</button>`).join('')}</div>
      ${quick.map(row).join('')}
      <div class="setting setting--range" title="How strongly the card shines through below the result, to compare"><label class="setting__label" for="field-below">Card below</label>
        <input id="field-below" type="range" data-role="below" min="0" max="100" step="5"><output for="field-below"></output>
        <button type="button" class="setting__reset" data-reset="below" title="Back to the default" aria-label="Reset Card below" hidden>↺</button></div>
    </div>
    ${STEPS.map((s) => `<details class="step-group" data-step="${s.n}"><summary class="step-group__title" title="${esc(s.title)}">${s.n}. ${s.name}</summary>
      ${s.n === 1 ? `<div class="setting setting--select" title="Which part of the card is drawn. The art window is recognised by the layout of the card; a frame can be dragged in the picture."><label class="setting__label" for="field-window">Part of the card</label>
        <select id="field-window" class="bleed-panel__select setting__select" data-role="window"><option value="full">the full card</option><option value="art">the art window</option><option value="hand">set by hand</option></select><span></span></div>` : ''}
      ${s.n === 7 ? numbersGroup : rows(s.n).join('')}
      <div data-role="note-${s.n}"></div></details>`).join('')}`;

  layersRoot.innerHTML = `<p class="layer-panel__hint">Drawn in this order, bottom to top. Choosing a step or a view sets them again.</p>${LAYERS.map((l) =>
    `<div class="layer-panel__row" data-layer="${l.name}"><label class="layer-panel__label"><input type="checkbox" data-role="on"> <span class="layer-panel__name">${l.label}</span></label>
      <input class="layer-panel__opacity" type="range" data-role="opacity" min="5" max="100" step="5" value="100" aria-label="Opacity of ${esc(l.label)}">
      <p class="layer-panel__info">${esc(l.info)}</p></div>`).join('')}`;

  /** @param {string} sel @returns {any} */
  const $ = (sel) => settingsRoot.querySelector(sel);

  // ---------------------------------------------------------------- input

  /** @param {Event} e */
  function changed(e) {
    const el = /** @type {HTMLInputElement} */ (e.target), done = e.type === 'change';
    if (el.dataset.role === 'below') { on.onBelow(Number(el.value) / 100); return; }
    if (el.dataset.role === 'window') { if (done) on.onWindow(el.value); return; }
    if (el.dataset.role === 'palette') { if (done) on.onPalette(el.value); return; }
    if (el.dataset.markSize) { if (done) on.onMarkSize(Number(el.dataset.markSize), el.value); return; }
    const f = FIELDS.find((x) => x.name === el.name);
    if (!f || (f.kind !== 'range' && !done)) return;
    const value = f.kind === 'range' ? Number(el.value) : f.kind === 'check' ? el.checked : f.values ? f.values[el.value] : el.value;
    on.onSetting(f.name, value, f.label, f.step, done);
  }
  settingsRoot.addEventListener('input', changed);
  settingsRoot.addEventListener('change', changed);
  settingsRoot.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button'));
    if (!el) return;
    if (el.dataset.preset) on.onPreset(el.dataset.preset);
    if (el.dataset.removeMark) on.onRemoveMark(Number(el.dataset.removeMark));
    if (el.dataset.getModel) on.onModel(el.dataset.getModel);
    if ('showPalette' in el.dataset) on.onShowPalette();
    if (el.dataset.goStep) on.onStep(Number(el.dataset.goStep));
    if (el.dataset.reset === 'below') on.onBelow(0);
    else if (el.dataset.reset) {
      const f = /** @type {Field} */ (FIELDS.find((x) => x.name === el.dataset.reset));
      on.onSetting(f.name, defaultOf(f.name), f.label, f.step, true);
    }
  });
  /** @param {Event} e */
  const layerChanged = (e) => {
    const line = /** @type {HTMLElement} */ (/** @type {HTMLElement} */ (e.target).closest('[data-layer]'));
    const box = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="on"]')), range = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="opacity"]'));
    if (e.target === range) box.checked = true;
    on.onLayer(/** @type {string} */ (line.dataset.layer), box.checked ? Number(range.value) / 100 : 0);
  };
  layersRoot.addEventListener('input', layerChanged);

  // ---------------------------------------------------------------- output

  /** @param {HTMLElement} el @param {string} html only when it changes: a click in between must arrive */
  const put = (el, html) => { if (el.dataset.html !== html) { el.dataset.html = html; el.innerHTML = html; } };
  /** @param {string} model @param {string} text */
  const wants = (model, text) => `<p class="bleed-panel__hint">${text} <button type="button" class="setting__link" data-get-model="${model}">Get the model…</button></p>`;

  /** @param {{settings: Settings, below: number, info: any, layers: Record<string, number>, canModels: boolean,
   *   palettes: {id: string, name: string}[], pens: number, legend: import('./palettes.js').Legend | null}} s
   *   info, legend: of the last drawing, null before; pens: how many the chosen palette has */
  function update({ settings, below, info, layers, canModels, palettes, pens, legend }) {
    const has = (/** @type {string | undefined} */ m) => !m || !info || info.models[m];
    for (const f of FIELDS) {
      const el = $(`[name="${f.name}"]`), line = el.closest('.setting'), v = settings[f.name];
      if (f.kind === 'check') el.checked = v;
      else if (f.kind === 'select') el.value = optionOf(f, v);
      else {
        const auto = v === null;
        el.value = String(auto ? (info && info.sources.includes(f.name) ? 100 : 0) : v);
        line.querySelector('output').textContent = auto ? 'auto' : `${v}${f.unit ? ` ${f.unit}` : ''}`;
      }
      // Without its model a control has no effect; the note below the group says so and offers it.
      el.disabled = f.name === 'find_subject' || f.name === 'upscale' ? !has(f.model) && !has('figure') : !has(f.model) || (f.name === 'overflow' && !settings.window) || (f.step === 7 && f.name !== 'numbers' && !settings.numbers);
      line.classList.toggle('setting--off', el.disabled);
      line.querySelector('[data-reset]').hidden = v === defaultOf(f.name);
    }
    const box = $('[data-role="below"]');
    box.value = String(Math.round(below * 100));
    box.nextElementSibling.textContent = `${box.value} %`;
    $('[data-reset="below"]').hidden = below === 0;
    const preset = presetOf(settings);
    for (const b of settingsRoot.querySelectorAll('[data-preset]')) {
      const chosen = /** @type {HTMLElement} */ (b).dataset.preset === preset;
      b.classList.toggle('quick-settings__preset--on', chosen);
      b.setAttribute('aria-pressed', String(chosen));
    }

    // Colour by numbers: the palettes, and the settings about pens only with one.
    const known = ['', 'names'].includes(settings.palette) || palettes.some((p) => p.id === settings.palette);
    const select = $('[data-role="palette"]');
    put(select, `<option value="">numbers only</option><option value="names">colour names</option>
      ${palettes.length || !known ? `<optgroup label="Pens">${palettes.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('')}${known ? '' : `<option value="${esc(settings.palette)}">${esc(settings.palette.replace(/^file:/, ''))} (not here)</option>`}</optgroup>` : ''}
      <option value="load">load a palette…</option>`);
    select.value = settings.palette;
    select.disabled = !settings.numbers;
    select.closest('.setting').classList.toggle('setting--off', !settings.numbers);
    $('[data-role="pens"]').hidden = !usesPens(settings) || !known;

    // What the last drawing found, and what is missing.
    const w = settings.window;
    $('[data-role="window"]').value = !w ? 'full' : w === 'art' ? 'art' : 'hand';
    /** @type {string[]} */ const notes = ['', '', '', '', '', '', '', ''];
    const hint = (/** @type {string} */ text) => `<p class="bleed-panel__hint">${text}</p>`;
    if (info) {
      if (w === 'art') notes[1] += hint(LAYOUTS[info.layout] || `Recognised layout: ${esc(info.layout)}.`);
      if (!has('ocr') && canModels) notes[2] += wants('ocr', 'Printed text is not found without the text model.');
      if (settings.remove_stamps) notes[2] += hint(info.stamps.length ? `Removed: ${esc(info.stamps.join(', '))}.` : 'No known stamp found.');
      if (!has('subject') && !has('figure') && canModels) notes[3] += wants('subject', 'The subject is not found without a model.');
      else if (settings.find_subject) notes[3] += hint(info.subject_share === null ? 'No subject found. Choose Click: Subject and click on it in the picture.' : `The subject covers ${Math.round(info.subject_share * 100)} % of the picture.`);
      if (!has('edges') && canModels) notes[5] += wants('edges', 'Without the edge model the lines come from dark strokes and colour borders and are busier.');
      if (!has('drawing') && canModels) notes[5] += wants('drawing', 'The drawn style needs its own model.');
      if (info.sources.length) notes[5] += hint(`Used: ${info.sources.map((/** @type {string} */ n) => (LAYERS.find((l) => l.name === n)?.label || n).toLowerCase()).join(', ')}.`);
    }
    if (settings.numbers) {
      if (!known) notes[7] += hint('This palette is not here: it belongs to a backend that is not connected, or to another browser. The page has numbers only.');
      else if (usesPens(settings) && !pens) notes[7] += hint('No pen of this palette is ticked, so the page has numbers only.');
      if (legend) notes[7] += hint(`${legendNotes(legend).map(esc).join('<br>')}<br>More or fewer colours: <button type="button" class="setting__link" data-go-step="4">Colours in step 4</button>`);
    } else notes[7] += hint('Switch it on for a page with a number in every area, to paint with pens or pencils.');
    notes[3] += settings.marks.map((/** @type {any} */ m, /** @type {number} */ i) => `<div class="mark-row"><span class="mark-row__name">${i + 1}. ${MARK_NAMES[m.kind]}</span>
      <label class="mark-row__size" title="A point can mean the eye, the head or the whole figure">object <select class="bleed-panel__select" data-mark-size="${i}">${MARK_SIZES.map(([v, l]) => `<option value="${v}"${v === (m.size || 'auto') ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <button type="button" class="setting__reset" data-remove-mark="${i}" title="Remove this mark" aria-label="Remove mark ${i + 1}">×</button></div>`).join('');
    for (const { n: i } of STEPS) put($(`[data-role="note-${i}"]`), notes[i]);

    for (const line of layersRoot.querySelectorAll('[data-layer]')) {
      const name = /** @type {string} */ (/** @type {HTMLElement} */ (line).dataset.layer), o = layers[name] || 0;
      const check = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="on"]')), range = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="opacity"]'));
      check.checked = o > 0;
      if (o > 0) range.value = String(Math.round(o * 100));
      const there = !!info && (info.pictures.includes(name) || name === 'flat');
      check.disabled = range.disabled = !there;
      line.classList.toggle('setting--off', !there);
    }
  }

  return {
    update,
    /** Open the group of a step and close the others (a click on the step's picture). @param {number} n */
    openGroup(n) {
      for (const g of settingsRoot.querySelectorAll('details')) g.open = Number(g.dataset.step) === n;
      settingsRoot.querySelector('details[open]')?.scrollIntoView({ block: 'nearest' });
    },
    /** The open groups, to keep them for the next visit. @returns {number[]} */
    get groups() { return [...settingsRoot.querySelectorAll('details')].filter((g) => g.open).map((g) => Number(g.dataset.step)); },
    set groups(list) { for (const g of settingsRoot.querySelectorAll('details')) g.open = list.includes(Number(g.dataset.step)); },
  };
}
