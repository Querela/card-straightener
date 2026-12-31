// @ts-check
/* The settings of the mode Analysis: one foldable group per picture, as the steps have them in ../panel.js. */
import { createSettingHelp, esc, settingRow } from '../../ui/components.js';
import { readField, showField, tonesButton, windowNote, windowRow, windowValue } from '../panel.js';
import { defaultOf, FIELDS, otherTones } from '../settings.js';
import { LAYOUT_KINDS, STUDIES } from './studies.js';

const OWN = FIELDS.filter((f) => f.study);

/** @param {HTMLElement} root @param {{onWindow: (how: string) => void, onSetting: (name: string, value: any, label: string, step: string, done: boolean) => void, onCopyTones: () => void,
 *   onKinds: (hidden: string[], label: string, icon: string) => void, onPeekKind: (kind: string) => void, onModel: (name: string) => void}} on
 *   as in ../panel.js */
export function createAnalysisPanel(root, on) {
  root.innerHTML = STUDIES.map((s, i) => `<details class="step-group" data-study="${s.id}"><summary class="step-group__title" title="${esc(s.title)}">${i + 1}. ${s.name}</summary>
    ${s.id === 'card' ? `${windowRow('study-window')}<div data-role="window-note"></div><p class="hint">The same setting as in step 1 of Line art, for both modes.</p>` : ''}
    ${OWN.filter((f) => f.study === s.id).map(settingRow).join('')}
    ${s.id === 'layout' ? `<div class="color-key">${LAYOUT_KINDS.map(([kind, color]) => `<button type="button" class="color-key__kind" data-kind="${kind}"><i class="color-swatch" style="--kind:${color}"></i>${kind}</button>`).join('')}</div>
      <p class="hint">Point at a kind to highlight it, click to hide or show it. What is hidden is not saved either. <button type="button" class="setting__link" data-kinds-all hidden>Show all</button></p><p class="hint">Always of the full card. If the art is recognised wrongly, set the part of the card by hand (<i>Card</i>).</p>` : ''}
    ${s.id === 'tones' ? tonesButton('Use in line art', 'Give the step Shading of Line art these tones') : ''}
    ${s.composed ? `<div data-role="composed-note"></div>` : ''}</details>`).join('');
  createSettingHelp(root);
  /** @type {string[]} */ let hidden = []; // kinds of areas of Card layout
  const select = /** @type {HTMLSelectElement} */ (root.querySelector('[data-role="study-window"]')), note = /** @type {HTMLElement} */ (root.querySelector('[data-role="window-note"]'));
  select.addEventListener('change', () => on.onWindow(select.value));
  /** @param {Event} e */
  const changed = (e) => {
    const el = /** @type {HTMLInputElement} */ (e.target), f = OWN.find((x) => x.name === el.name);
    if (f) on.onSetting(f.name, readField(f, el), f.label, f.step, e.type === 'change');
  };
  root.addEventListener('input', changed);
  root.addEventListener('change', changed);
  root.addEventListener('click', (e) => {
    const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('button')), f = OWN.find((x) => x.name === el?.dataset.reset);
    if (f) on.onSetting(f.name, defaultOf(f.name), f.label, f.step, true);
    if (el && 'copyTones' in el.dataset) on.onCopyTones();
    if (el?.dataset.getModel) on.onModel(el.dataset.getModel);
    const kind = el?.dataset.kind;
    if (kind) { const shows = hidden.includes(kind); on.onKinds(shows ? hidden.filter((k) => k !== kind) : [...hidden, kind], `card layout: ${kind} ${shows ? 'shown' : 'hidden'}`, shows ? 'on' : 'off'); }
    if (el && 'kindsAll' in el.dataset) on.onKinds([], 'card layout: all shown', 'on');
  });
  // Pointing at a kind of area, or reaching it with the keyboard, highlights it.
  const peek = (/** @type {Event} */ e) => { if (!(e instanceof PointerEvent && e.pointerType === 'touch')) on.onPeekKind(/** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-kind]'))?.dataset.kind || ''); };
  root.addEventListener('pointerover', peek);
  root.addEventListener('focusin', (e) => { if (/** @type {HTMLElement} */ (e.target).matches(':focus-visible')) peek(e); });
  for (const type of ['pointerleave', 'focusout']) root.addEventListener(type, () => on.onPeekKind(''));

  const groups = () => /** @type {HTMLDetailsElement[]} */ ([...root.querySelectorAll('details')]);
  return {
    /** @param {{settings: import('../settings.js').Settings, info: any}} s info: of the last drawing, null before */
    update({ settings, info }) {
      select.value = windowValue(settings);
      for (const f of OWN) {
        const el = /** @type {HTMLInputElement} */ (root.querySelector(`[name="${f.name}"]`));
        showField(f, el, settings[f.name]);
        el.disabled = (f.name === 'study_tone_area' && !settings.study_tones) || (!!f.model && !!info && !info.models[f.model]) || (f.name === 'study_plane_subject' && !!info && info.subject_share === null);
        el.closest('.setting')?.classList.toggle('setting--off', el.disabled);
      }
      /** @type {HTMLElement} */ (root.querySelector('[data-role="copy-tones"]')).hidden = !Object.keys(otherTones(settings)).length;
      hidden = settings.study_hidden;
      for (const b of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-kind]'))) {
        const shows = !hidden.includes(b.dataset.kind || '');
        b.setAttribute('aria-pressed', String(shows));
        b.title = `${shows ? 'Hide' : 'Show'} the areas of this kind: ${b.dataset.kind}`;
      }
      /** @type {HTMLElement} */ (root.querySelector('[data-kinds-all]')).hidden = !hidden.length;
      const about = [settings.window ? '' : 'Of the art window, if the card has one.', info && !info.models.depth ? 'Without the depth model only light and dark sort the planes. <button type="button" class="setting__link" data-get-model="depth">Get the model…</button>' : '',
        info && info.subject_share === null ? 'No subject is known: mark one in step 3 of Line art.' : ''].filter(Boolean).join('<br>');
      for (const el of /** @type {NodeListOf<HTMLElement>} */ (root.querySelectorAll('[data-role="composed-note"]'))) if (el.dataset.html !== about) { el.dataset.html = about; el.innerHTML = about && `<p class="hint">${about}</p>`; }
      const html = windowNote(settings, info);
      if (note.innerHTML !== html) note.innerHTML = html;
    },
    /** Open the group of a picture and close the others. @param {string} id */
    openGroup(id) {
      for (const g of groups()) g.open = g.dataset.study === id;
      root.querySelector('details[open]')?.scrollIntoView({ block: 'nearest' });
    },
    /** The open groups, to keep them for the next visit. @returns {string[]} */
    get groups() { return groups().filter((g) => g.open).map((g) => g.dataset.study || ''); },
    set groups(list) { for (const g of groups()) g.open = list.includes(g.dataset.study || ''); },
  };
}
