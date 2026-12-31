// @ts-check
/* The side panel of the line art page: the quick sliders, one foldable group per step, and the layers.
 * Built once from `FIELDS`, then only updated, so a slider keeps its focus while it moves.
 */
import { createSettingHelp, esc, settingHelp, settingName, settingRow } from '../ui/components.js';
import { legendNotes, paletteOptions } from './palettes.js';
import { defaultOf, FIELDS, fromSlider, numberOf, optionOf, otherTones, PRESETS, presetOf, STEPS, tonesShow, toSlider, usesPens, valueText } from './settings.js';
import { MARK_NAMES } from './stage.js';

/** @typedef {import('./settings.js').Field} Field @typedef {import('./settings.js').Settings} Settings */

const MARK_SIZES = [['auto', 'automatic'], ['small', 'small'], ['medium', 'medium'], ['large', 'large']];
export const PRESET_NAMES = /** @type {Record<string, [string, string]>} */ ({
  simple: ['Simple', 'Few lines and large areas: for small children'], balanced: ['Balanced', 'The default'], detailed: ['Detailed', 'Nearly all lines, small areas'],
});
const LAYOUTS = /** @type {Record<string, string>} */ ({ unknown: 'Unknown layout: the whole card without its border is taken as art.' });

const BELOW_HELP = 'How strongly the card shines through below the result, to compare';
const WINDOW_HELP = 'Which part of the card is drawn. The art window is recognised by the layout of the card; a frame can be dragged in the picture.';

/** The row for the part of the card; both modes have it. @param {string} role */
export const windowRow = (role) => `<div class="setting setting--select" title="${WINDOW_HELP}">${settingName(`field-${role}`, 'Part of the card', WINDOW_HELP)}
        <select id="field-${role}" class="field-select setting__select" data-role="${role}"><option value="full">the full card</option><option value="art">the art window</option><option value="hand">set by hand</option></select><span></span>${settingHelp(`field-${role}`, WINDOW_HELP)}</div>`;
/** Its value. @param {Settings} s */
export const windowValue = (s) => (!s.window ? 'full' : s.window === 'art' ? 'art' : 'hand');
/** What was recognised. @param {Settings} s @param {any} info */
export const windowNote = (s, info) => (info && s.window === 'art' ? `<p class="hint">${LAYOUTS[info.layout] || `Recognised layout: ${esc(info.layout)}.`}</p>` : '');

/** The value that a control was set to. @param {Field} f @param {HTMLInputElement} el */
export const readField = (f, el) => (f.kind === 'range' ? fromSlider(f, Number(el.value)) : f.kind === 'check' ? el.checked : f.values ? f.values[el.value] : el.value);
/** Show a value on its control. @param {Field} f @param {any} el @param {any} v @param {number} [automatic] where the slider stands without a value of its own */
export function showField(f, el, v, automatic = 0) {
  const line = el.closest('.setting');
  if (f.kind === 'check') el.checked = v;
  else if (f.kind === 'select') el.value = optionOf(f, v);
  else {
    el.value = String(v === null ? automatic : toSlider(f, v));
    line.querySelector('output').textContent = v === null ? 'auto' : valueText(f, v);
  }
  line.querySelector('[data-reset]').hidden = v === defaultOf(f.name);
}
/** The button that copies the tones of the other mode. @param {string} text @param {string} title */
export const tonesButton = (text, title) => `<div class="setting setting--select" data-role="copy-tones" hidden><span></span><button type="button" class="setting__button" data-copy-tones title="${title}">${text}</button></div>`;

/** Layers of the Layers tab, bottom to top. */
export const LAYERS = [
  { name: 'art', label: 'Card', info: 'the art before anything is removed' },
  { name: 'filled', label: 'Text removed', info: 'what the lines are drawn from' },
  { name: 'flat', label: 'Flat colours', info: 'the picture in a few colours' },
  { name: 'tones', label: 'Tones', info: 'the picture in a few greys' },
  { name: 'light', label: 'Light and shadow', info: 'with the lines, on the colours chosen in Shading' },
  { name: 'subject', label: 'Subject', info: 'the background is shaded' },
  { name: 'edges', label: 'Edges', info: 'how sure the edge detector is' },
  { name: 'drawing', label: 'Drawn style', info: 'lines as an illustrator would draw them' },
  { name: 'ink', label: 'Dark strokes', info: 'dark lines of the artist' },
  { name: 'borders', label: 'Colour borders', info: 'borders between the flat colours' },
  { name: 'planes', label: 'Enclosed areas', info: 'what the lines enclose, a colour each: similar colours can join within one' },
  { name: 'lines', label: 'Lines', info: 'the chosen lines, all with one width' },
  { name: 'result', label: 'Result', info: 'the finished drawing' },
];

/**
 * @param {HTMLElement} settingsRoot @param {HTMLElement} layersRoot
 * @param {{onSetting: (name: string, value: any, label: string, step: string, done: boolean) => void, onPreset: (name: string) => void,
 *   onBelow: (opacity: number) => void, onWindow: (how: string) => void, onMarkSize: (i: number, size: string) => void, onRemoveMark: (i: number) => void,
 *   onLayer: (name: string, opacity: number) => void, onModel: (name: string) => void, onPalette: (id: string) => void, onShowPalette: () => void, onStep: (id: string) => void,
 *   onShade: (name: string) => void, onCopyTones: () => void}} on
 *   onShade: the picture of the step Shading, 'tones' or 'light';
 *   onPalette: '', 'names', the id of a palette, or 'load' for a file;
 *   done: false while a slider moves
 */
export function createPanel(settingsRoot, layersRoot, on) {
  const rows = (/** @type {string} */ step) => FIELDS.filter((f) => f.step === step).map(settingRow);
  const [numbersOn, painted, numbered, ...penRows] = rows('numbers');
  // The legend is chosen from a list that changes; what is about pens hides without them.
  const numbersGroup = `${numbersOn}${painted}${numbered}<div class="setting setting--select" title="What stands beside the colours below the picture"><label class="setting__label" for="field-palette">Legend</label>
      <select id="field-palette" class="field-select setting__select" data-role="palette"></select><span></span></div>
    <div data-role="pens"><div class="setting setting--select"><span></span><button type="button" class="setting__button" data-show-palette title="What the palette is and its pens; take the tick off those that you do not have">Show the palette…</button></div>${penRows.join('')}</div>`;
  // Two pictures in one step: the list above chooses which one shows. The tones can lie below light and shadow, so their settings always stay; the other way round nothing shows.
  const [tones, toneArea, toneFrom, tonesOn, ...lightRows] = rows('shading');
  const shadingGroup = `<div class="setting setting--select" title="This step has two pictures"><label class="setting__label" for="field-shade">Picture</label>
      <select id="field-shade" class="field-select setting__select" data-role="shade"><option value="tones">Tones</option><option value="light">Light and shadow</option></select><span></span></div>
    ${tones}${toneArea}${toneFrom}${tonesButton('Take from Analysis', 'The settings of the tones as they are in Analysis')}${tonesOn}
    <div data-role="light-rows">${lightRows.join('')}</div>`;
  const quick = FIELDS.filter((f) => f.step === 'quick');
  settingsRoot.innerHTML = `<div class="quick-settings">
      <div class="quick-settings__presets" role="group" aria-label="Preset">${Object.keys(PRESETS).map((p) =>
        `<button type="button" class="quick-settings__preset" data-preset="${p}" title="${esc(PRESET_NAMES[p][1])}">${PRESET_NAMES[p][0]}</button>`).join('')}</div>
      ${quick.map(settingRow).join('')}
      <div class="setting setting--range" title="${BELOW_HELP}">${settingName('field-below', 'Card below', BELOW_HELP)}
        <input id="field-below" type="range" data-role="below" min="0" max="100" step="5"><output for="field-below"></output>
        <button type="button" class="setting__reset" data-reset="below" title="Back to the default" aria-label="Reset Card below" hidden>↺</button>${settingHelp('field-below', BELOW_HELP)}</div>
    </div>
    ${STEPS.map((s) => `<details class="step-group" data-step="${s.id}"><summary class="step-group__title" title="${esc(s.title)}">${numberOf(s.id)}. ${s.name}</summary>
      ${s.id === 'card' ? windowRow('window') : ''}
      ${s.id === 'numbers' ? numbersGroup : s.id === 'shading' ? shadingGroup : rows(s.id).join('')}
      <div data-role="note-${s.id}"></div></details>`).join('')}`;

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
    if (el.dataset.role === 'shade') { if (done) on.onShade(el.value); return; }
    if (el.dataset.role === 'window') { if (done) on.onWindow(el.value); return; }
    if (el.dataset.role === 'palette') { if (done) on.onPalette(el.value); return; }
    if (el.dataset.markSize) { if (done) on.onMarkSize(Number(el.dataset.markSize), el.value); return; }
    const f = FIELDS.find((x) => x.name === el.name);
    if (!f || (f.kind !== 'range' && !done)) return;
    on.onSetting(f.name, readField(f, el), f.label, f.step, done);
  }
  createSettingHelp(settingsRoot);
  settingsRoot.addEventListener('input', changed);
  settingsRoot.addEventListener('change', changed);
  settingsRoot.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button'));
    if (!el) return;
    if (el.dataset.preset) on.onPreset(el.dataset.preset);
    if (el.dataset.removeMark) on.onRemoveMark(Number(el.dataset.removeMark));
    if (el.dataset.getModel) on.onModel(el.dataset.getModel);
    if ('copyTones' in el.dataset) on.onCopyTones();
    if ('showPalette' in el.dataset) on.onShowPalette();
    if (el.dataset.goStep) on.onStep(el.dataset.goStep);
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
  const wants = (model, text) => `<p class="hint">${text} <button type="button" class="setting__link" data-get-model="${model}">Get the model…</button></p>`;

  /** @param {{settings: Settings, shade: string, below: number, info: any, layers: Record<string, number>, canModels: boolean,
   *   palettes: import('./palettes.js').Palette[], pens: number, legend: import('./palettes.js').Legend | null}} s
   *   info, legend: of the last drawing, null before; pens: how many the chosen palette has */
  function update({ settings, shade, below, info, layers, canModels, palettes, pens, legend }) {
    const has = (/** @type {string | undefined} */ m) => !m || !info || info.models[m];
    for (const f of FIELDS) {
      if (f.study) continue; // analysis/panel.js has them
      const el = $(`[name="${f.name}"]`), line = el.closest('.setting');
      showField(f, el, settings[f.name], info && info.sources.includes(f.name) ? 100 : 0);
      // Without its model a control has no effect; the note below the group says so and offers it.
      el.disabled = f.name === 'find_subject' || f.name === 'upscale' ? !has(f.model) && !has('figure') : !has(f.model) || (f.name === 'overflow' && !settings.window) || (f.step === 'numbers' && f.name !== 'numbers' && !settings.numbers)
        || (f.name === 'light_on_numbers' && !settings.numbers) || (f.name === 'tone_area' && !settings.tones) || (['tones', 'tone_area', 'tone_from'].includes(f.name) && !tonesShow(settings, shade)) || (f.name === 'light_base' && settings.tones_as_colors);
      line.classList.toggle('setting--off', el.disabled);
    }
    $('[data-role="shade"]').value = shade;
    $('[data-role="light-rows"]').hidden = shade !== 'light';
    $('[data-role="copy-tones"]').hidden = !tonesShow(settings, shade) || !Object.keys(otherTones(settings)).length;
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
    put(select, `<option value="">${settings.numbered ? 'numbers only' : 'colours only'}</option><option value="names">colour names</option>${paletteOptions(palettes, settings.palette)}`);
    select.value = settings.palette;
    select.disabled = !settings.numbers;
    select.closest('.setting').classList.toggle('setting--off', !settings.numbers);
    $('[data-role="pens"]').hidden = !usesPens(settings) || !known;

    // What the last drawing found, and what is missing.
    $('[data-role="window"]').value = windowValue(settings);
    const notes = Object.fromEntries(STEPS.map((s) => [s.id, '']));
    const hint = (/** @type {string} */ text) => `<p class="hint">${text}</p>`;
    if (info) {
      notes.card += windowNote(settings, info);
      if (!has('ocr') && canModels) notes.text += wants('ocr', 'Printed text is not found without the text model.');
      if (settings.remove_stamps) notes.text += hint(info.stamps.length ? `Removed: ${esc(info.stamps.join(', '))}.` : 'No known stamp found.');
      if (settings.remove_icons && !info.icons.length) notes.text += hint('No known icon found.');
      if (!has('subject') && !has('figure') && canModels) notes.subject += wants('subject', 'The subject is not found without a model.');
      else if (settings.find_subject) notes.subject += hint(info.subject_share === null ? 'No subject found. Choose Click: Subject and click on it in the picture.' : `The subject covers ${Math.round(info.subject_share * 100)} % of the picture.`);
      if (!has('edges') && canModels) notes.lines += wants('edges', 'Without the edge model the lines come from dark strokes and colour borders and are busier.');
      if (!has('drawing') && canModels) notes.lines += wants('drawing', 'The drawn style needs its own model.');
      if (info.sources.length) notes.lines += hint(`Used: ${info.sources.map((/** @type {string} */ n) => (LAYERS.find((l) => l.name === n)?.label || n).toLowerCase()).join(', ')}.`);
    }
    if (!tonesShow(settings, shade)) notes.shading += hint(settings.tones_as_colors ? 'Hints are shown on white paper here, so the tones do not show in this picture.' : 'The tones change this picture only with Use the tones as colours.');
    if (settings.numbers) {
      if (!known) notes.numbers += hint('This palette is not here: it belongs to a backend that is not connected, or to another browser. The legend has no pens.');
      else if (usesPens(settings) && !pens) notes.numbers += hint('No pen of this palette is ticked, so the legend has none.');
      if (legend) notes.numbers += hint(`${legendNotes(legend, settings.numbered).map(esc).join('<br>')}<br>More or fewer colours: ${settings.tones_as_colors && settings.tones ? `<button type="button" class="setting__link" data-go-step="shading">Tones in step ${numberOf('shading')}</button>` : `<button type="button" class="setting__link" data-go-step="colors">Colours in step ${numberOf('colors')}</button>`}<br>Larger areas: <button type="button" class="setting__link" data-go-step="result">Join colours within the lines in step ${numberOf('result')}</button>`);
    } else notes.numbers += hint('Switch it on for a page with a number in every area, to paint with pens or pencils.');
    notes.subject += settings.marks.map((/** @type {any} */ m, /** @type {number} */ i) => `<div class="mark-row"><span class="mark-row__name">${i + 1}. ${MARK_NAMES[m.kind]}</span>
      <label class="mark-row__size" title="A point can mean the eye, the head or the whole figure">object <select class="field-select" data-mark-size="${i}">${MARK_SIZES.map(([v, l]) => `<option value="${v}"${v === (m.size || 'auto') ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
      <button type="button" class="setting__reset" data-remove-mark="${i}" title="Remove this mark" aria-label="Remove mark ${i + 1}">×</button></div>`).join('');
    for (const { id } of STEPS) put($(`[data-role="note-${id}"]`), notes[id]);

    for (const line of layersRoot.querySelectorAll('[data-layer]')) {
      const name = /** @type {string} */ (/** @type {HTMLElement} */ (line).dataset.layer), o = layers[name] || 0;
      const check = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="on"]')), range = /** @type {HTMLInputElement} */ (line.querySelector('[data-role="opacity"]'));
      check.checked = o > 0;
      if (o > 0) range.value = String(Math.round(o * 100));
      const there = !!info && (info.pictures.includes(name) || name === 'flat' || name === 'light');
      check.disabled = range.disabled = !there;
      line.classList.toggle('setting--off', !there);
    }
  }

  return {
    update,
    /** Open the group of a step and close the others (a click on the step's picture). @param {string} id */
    openGroup(id) {
      for (const g of settingsRoot.querySelectorAll('details')) g.open = g.dataset.step === id;
      settingsRoot.querySelector('details[open]')?.scrollIntoView({ block: 'nearest' });
    },
    /** The open groups, to keep them for the next visit. @returns {string[]} */
    get groups() { return [...settingsRoot.querySelectorAll('details')].filter((g) => g.open).map((g) => g.dataset.step || ''); },
    set groups(list) { for (const g of settingsRoot.querySelectorAll('details')) g.open = list.includes(g.dataset.step || ''); },
  };
}
