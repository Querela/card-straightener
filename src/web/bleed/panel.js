// @ts-check
/* The side panel of the print bleed page. Built once from `FIELDS`, then only updated, so a box keeps its
 * focus while a number is typed.
 */
import { createComboButton, createSettingHelp, esc, settingRow } from '../ui/components.js';
import { defaultFor, FIELDS, METHODS, PRESETS, presetOf, shows } from './settings.js';

/** @typedef {import('./settings.js').Settings} Settings */

const SAFE_LINE = '<span class="bleed-panel__line bleed-panel__line--safe"></span>', CUT_LINE = '<span class="bleed-panel__line"></span>';

/**
 * @param {HTMLElement} root
 * @param {{onSetting: (name: string, value: any, done: boolean) => void, onReset: (name: string) => void, onPreset: (index: number) => void}} on
 *   done: false while a number is typed
 */
export function createPanel(root, on) {
  const rows = (/** @type {string} */ group) => FIELDS.filter((f) => f.group === group).map(settingRow).join('');
  root.innerHTML = `<h3 class="setting-heading">Bleed</h3>
    <div class="quick-settings__presets" role="group" aria-label="Preset">${PRESETS.map((p, i) =>
      `<button type="button" class="quick-settings__preset${p.note ? ' bleed-panel__preset--wide' : ''}" data-preset="${i}" title="${esc(p.title)}">${esc(p.label)}${p.note ? ` <small>${esc(p.note)}</small>` : ''}</button>`).join('')}</div>
    ${rows('bleed')}
    <p class="hint" data-role="bleed-px"></p>
    <p class="hint">${CUT_LINE} cut line, rounded like a card · ${SAFE_LINE} safe area: keep text inside</p>
    <h3 class="setting-heading">Method</h3>
    <div class="setting setting--select"><span class="setting__label" id="fill-label">Fill</span><div class="combo-button" data-combo="fill" role="group" aria-labelledby="fill-label"></div>
      <button type="button" class="setting__reset" data-reset="method" title="Back to the default" aria-label="Reset Fill" hidden>↺</button></div>
    <p class="hint" data-role="method-about"></p>
    ${rows('method')}
    <p class="hint" data-role="method-info"></p>
    <h3 class="setting-heading">Card edge</h3>${rows('edge')}
    <h3 class="setting-heading">Resolution</h3>${rows('resolution')}
    <p class="hint" data-role="size"></p>`;

  /** @param {string} sel @returns {any} */
  const $ = (sel) => root.querySelector(sel);
  const fill = createComboButton($('[data-combo="fill"]'), { label: 'Fill', options: METHODS, list: true, onSelect: (v) => on.onSetting('method', v, true) });
  createSettingHelp(root);

  // ---------------------------------------------------------------- input

  /** @param {Event} e */
  function changed(e) {
    const el = /** @type {HTMLInputElement} */ (e.target), done = e.type === 'change';
    const f = FIELDS.find((x) => x.name === el.name);
    if (!f || (f.kind !== 'number' && !done)) return;
    if (f.kind !== 'number') { on.onSetting(f.name, f.kind === 'check' ? el.checked : el.value, true); return; }
    // An empty or half typed number counts as the default: none, or 0 for the bleed.
    const n = el.value === '' ? NaN : Number(el.value);
    on.onSetting(f.name, Number.isFinite(n) ? Math.max(Number(f.min), Math.min(Number(f.max), n)) : f.empty ? null : Number(f.min), done);
  }
  root.addEventListener('input', changed);
  root.addEventListener('change', changed);
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button'));
    if (el?.dataset.preset) on.onPreset(Number(el.dataset.preset));
    if (el?.dataset.reset) on.onReset(el.dataset.reset);
  });

  // ---------------------------------------------------------------- output

  /** @param {string} role @param {string} text @param {boolean} [warn] */
  function hint(role, text, warn = false) {
    const el = $(`[data-role="${role}"]`);
    el.textContent = text;
    el.hidden = !text;
    el.classList.toggle('hint--warn', warn);
  }

  /** @param {Settings} s @param {{original: string, card: {dpi: number, width: number} | undefined,
   *   bleed: string, bleedWrong: boolean, info: string, size: string}} notes original: name of the picture's own resolution; info, size: about the result */
  function update(s, notes) {
    for (const f of FIELDS) {
      const el = $(`[name="${f.name}"]`), row = el.closest('.setting'), v = s[f.name];
      row.hidden = !shows(s, f.name);
      if (f.kind === 'check') el.checked = v;
      else if (f.kind === 'select') el.value = v;
      else if (el !== document.activeElement || (el.value !== '' && Number(el.value) !== v)) el.value = v ?? ''; // not while it is empty: typing goes on
      if (f.group === 'bleed' && f.kind === 'number') row.querySelector('[data-role="unit"]').textContent = s.unit;
      const own = f.name === 'unit' || f.name === 'perSide' || (f.group === 'bleed' && f.name !== 'all'); // no default worth going back to
      row.querySelector('[data-reset]').hidden = own || v === defaultFor(s, f.name, notes.card);
    }
    fill.set(s.method);
    $('[data-reset="method"]').hidden = s.method === 'auto';
    const preset = presetOf(s);
    for (const b of root.querySelectorAll('[data-preset]')) {
      const chosen = Number(/** @type {HTMLElement} */ (b).dataset.preset) === preset;
      b.classList.toggle('quick-settings__preset--on', chosen);
      b.setAttribute('aria-pressed', String(chosen));
    }
    $('[name="resolution"] option[value="original"]').textContent = notes.original;
    hint('bleed-px', notes.bleed, notes.bleedWrong);
    hint('method-about', METHODS.find((m) => m.value === s.method)?.title || '');
    hint('method-info', notes.info);
    hint('size', notes.size);
  }
  return { update };
}
