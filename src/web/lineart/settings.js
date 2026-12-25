// @ts-check
/* The settings of the line art page, without DOM (tested in Node): defaults and presets as in
 * src/card_straightener/lineart/options.py (tests/python/test_lineart_page.py compares them), the
 * sliders with their steps, which step the picture shows after a change, and the undo history.
 */

/** @typedef {{kind: 'subject' | 'background' | 'remove', x: number, y: number, size?: string}} Mark x, y: shares of the card */
/** @typedef {Record<string, any>} Settings names as in LineartOptions */

export const DEFAULTS = Object.freeze(/** @type {Settings} */ ({
  size: 1024, window: null, subject_only: false, upscale: null, overflow: false, text_fill: 100, artwork_text: false,
  find_subject: true, remove_stamps: false, marks: [], detail_subject: 50, detail_background: 50,
  edges: 100, drawing: 0, ink: null, borders: null, shortest: 100, gap: 6,
  colors: 14, smoothing: 4, min_area: 800, small_details: 50, color_names: false,
  width: 100, width_outline: 5, width_inner: 3, width_background: 2,
}));

export const PRESETS = /** @type {Record<string, Settings>} */ ({
  simple: { detail_subject: 0, detail_background: 0, colors: 8, min_area: 2400 },
  balanced: {},
  detailed: { detail_subject: 100, detail_background: 100, colors: 22, min_area: 300 },
});
const PRESET_KEYS = ['detail_subject', 'detail_background', 'colors', 'min_area'];

/** Settings of one card, not kept for the next one. */
export const PER_CARD = ['window', 'marks'];

/** The part of the card for the next one: a frame set by hand belongs to one card, the choice of the art window does not. @param {Settings} s */
export const keptWindow = (s) => (s.window === 'art' ? 'art' : null);

/** The steps of the drawing. `layers`: the pictures shown for it, bottom to top (names of lineart/pictures.py). */
export const STEPS = [
  { n: 1, name: 'Card', title: 'The card and the part of it that is drawn. Drag the frame to change it.', thumb: 'art' },
  { n: 2, name: 'Text', title: 'Printed text, stamps and removed objects give way to the picture around them', thumb: 'filled' },
  { n: 3, name: 'Subject', title: 'What counts as subject; the rest is shaded', thumb: 'subject' },
  { n: 4, name: 'Colours', title: 'The picture in a few flat colours', thumb: 'flat' },
  { n: 5, name: 'Lines', title: 'The lines, all with the same width', thumb: 'lines' },
  { n: 6, name: 'Result', title: 'The finished drawing', thumb: 'result' },
];

/**
 * @typedef {object} Field
 * @property {string} name
 * @property {number} step its group: 1 to 6, 0 for the quick sliders
 * @property {'range' | 'check' | 'select'} kind
 * @property {string} label
 * @property {string} title
 * @property {number} [min]
 * @property {number} [max]
 * @property {number} [by] step of the slider
 * @property {string} [unit]
 * @property {string} [model] without this model it has no effect
 * @property {[string, string][]} [options] value and label of a select
 */

/** @type {Field[]} */
export const FIELDS = [
  { name: 'detail_subject', step: 0, kind: 'range', label: 'Subject detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the subject gets: 0 only the clearest, 100 nearly all' },
  { name: 'detail_background', step: 0, kind: 'range', label: 'Background detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the background gets: 0 only the clearest, 100 nearly all' },
  { name: 'width', step: 0, kind: 'range', label: 'Line width', min: 40, max: 250, by: 5, unit: '%', title: 'All lines thinner or thicker; the single widths are under Result' },

  { name: 'overflow', step: 1, kind: 'check', label: 'Subject may leave the frame', title: 'For cards whose subject reaches over the art window. The background still ends at the frame. Without effect on the full card.', model: 'subject' },
  { name: 'upscale', step: 1, kind: 'select', label: 'Enlarge smoothly', title: 'Enlarge the picture with a model, so its lines do not follow the pixels. It adds no detail.', model: 'upscale',
    options: [['auto', 'small pictures'], ['on', 'always'], ['off', 'never']] },

  { name: 'text_fill', step: 2, kind: 'range', label: 'Remove printed text', min: 0, max: 100, by: 10, unit: '%', title: '100: the text gives way to the colours around it, 0: it is drawn like the rest', model: 'ocr' },
  { name: 'artwork_text', step: 2, kind: 'check', label: 'Also lettering in the art', title: 'Large lettering that belongs to the art, e.g. attack names of Mega Attack Rares', model: 'ocr' },
  { name: 'remove_stamps', step: 2, kind: 'check', label: 'Remove known stamps', title: 'Set logos on promo cards and the anniversary Pikachu. Others: choose Click: Remove and click on them.' },

  { name: 'find_subject', step: 3, kind: 'check', label: 'Find the subject', title: 'The subject gets the outline and its own detail. Off: the whole picture is drawn alike.', model: 'subject' },

  { name: 'colors', step: 4, kind: 'range', label: 'Colours', min: 2, max: 40, by: 1, title: 'How many colours at most' },
  { name: 'smoothing', step: 4, kind: 'range', label: 'Smoothing', min: 0, max: 10, by: 1, title: 'More rounds remove texture and shading' },
  { name: 'min_area', step: 4, kind: 'range', label: 'Smallest area', min: 0, max: 4000, by: 100, unit: 'px', title: 'Smaller areas join a neighbour' },
  { name: 'small_details', step: 4, kind: 'range', label: 'Keep small details', min: 0, max: 100, by: 5, unit: '%', title: 'Small areas that stand out from everything around them stay: eyes, mouths' },

  { name: 'color_names', step: 6, kind: 'check', label: 'Colour names', title: 'Colour by numbers: write the names of the colours beside the numbers in the legend' },
  { name: 'edges', step: 5, kind: 'range', label: 'Edges', min: 0, max: 200, by: 10, unit: '%', title: 'Lines where a learned detector sees an edge', model: 'edges' },
  { name: 'drawing', step: 5, kind: 'range', label: 'Drawn style', min: 0, max: 200, by: 10, unit: '%', title: 'Lines as an illustrator would draw them, joined with the others', model: 'drawing' },
  { name: 'ink', step: 5, kind: 'range', label: 'Dark strokes', min: 0, max: 200, by: 10, unit: '%', title: 'Dark lines that the artist drew. Automatic: only without the edge and the drawn style models' },
  { name: 'borders', step: 5, kind: 'range', label: 'Colour borders', min: 0, max: 200, by: 10, unit: '%', title: 'Borders between the flat colours. Automatic: only without the edge and the drawn style models' },
  { name: 'shortest', step: 5, kind: 'range', label: 'Shortest line', min: 0, max: 400, by: 25, unit: '%', title: 'Drop more or fewer of the short lines' },
  { name: 'gap', step: 5, kind: 'range', label: 'Close gaps', min: 0, max: 20, by: 1, unit: 'px', title: 'Join line ends that are closer than this to another line' },

  { name: 'subject_only', step: 6, kind: 'check', label: 'Only the subject', title: 'Leave the background out', model: 'subject' },
  { name: 'width_outline', step: 6, kind: 'range', label: 'Outline', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the line around the subject' },
  { name: 'width_inner', step: 6, kind: 'range', label: 'Inner lines', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the lines inside the subject' },
  { name: 'width_background', step: 6, kind: 'range', label: 'Background', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the lines in the background' },
];

/** @param {any} a @param {any} b */
const same = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);

/** What to send: only what differs from the defaults. @param {Settings} s @returns {Settings} */
export function toOptions(s) {
  return Object.fromEntries(Object.entries(s).filter(([k, v]) => k in DEFAULTS && !same(v, DEFAULTS[k])));
}

/** Settings from storage: known names only, wrong types and values outside the slider are dropped. @param {any} data @returns {Settings} */
export function fromStored(data) {
  /** @type {Settings} */ const out = { ...DEFAULTS, window: data && typeof data === 'object' ? keptWindow(data) : null };
  for (const f of FIELDS) {
    const v = data && typeof data === 'object' ? data[f.name] : undefined;
    if (v === undefined) continue;
    if (f.kind === 'range' ? typeof v === 'number' && v >= Number(f.min) && v <= Number(f.max)
      : f.kind === 'check' ? typeof v === 'boolean' : f.name === 'upscale' ? typeof v === 'boolean' : (f.options || []).some(([o]) => o === v)) out[f.name] = v;
  }
  return out;
}

/** @param {Settings} s @param {string} name */
export const withPreset = (s, name) => ({ ...s, ...Object.fromEntries(PRESET_KEYS.map((k) => [k, PRESETS[name][k] ?? DEFAULTS[k]])) });

/** The preset these settings match, null for none. @param {Settings} s */
export const presetOf = (s) => Object.keys(PRESETS).find((p) => PRESET_KEYS.every((k) => s[k] === (PRESETS[p][k] ?? DEFAULTS[k]))) || null;

/**
 * The step to show after a change of a setting of step `step`: the shown one if it depends on the
 * setting, else the setting's own. Opening a group never changes the picture.
 * @param {number} step 0: a quick slider @param {number} shown @param {boolean} colorsShow the lines or the shown result use the flat colours
 */
export function stepAfterChange(step, shown, colorsShow) {
  if (step === 0) return shown < 5 ? 6 : shown;
  if (shown < step) return step;
  return step === 4 && shown > 4 && !colorsShow ? 4 : shown;
}

/** A value as the undo list shows it. @param {Field} f @param {any} v */
export function valueText(f, v) {
  if (f.kind === 'check') return v ? 'on' : 'off';
  if (f.name === 'upscale') v = v === null ? 'auto' : v ? 'on' : 'off';
  if (f.kind === 'select') return (f.options || []).find(([o]) => o === v)?.[1] || String(v);
  return v === null ? 'automatic' : `${v}${f.unit ? ` ${f.unit}` : ''}`;
}

/**
 * Undo history. A slider that moves is one step: `set` with the same `key` replaces the last one until `close`.
 * @template T @param {T} initial
 */
export function createHistory(initial) {
  /** @type {{label: string, state: T}[]} */ let past = [];
  /** @type {{label: string, state: T}[]} */ let future = [];
  let state = initial;
  let open = ''; // key of the step that still takes changes
  return {
    get state() { return state; },
    /** What each step did, the next one to undo or redo first. */
    get pastLabels() { return past.map((e) => e.label).reverse(); },
    get futureLabels() { return future.map((e) => e.label).reverse(); },
    /** @param {T} next @param {string} label @param {string} [key] more changes with this key belong to the same step */
    set(next, label, key = '') {
      if (same(next, state)) return;
      if (key && open === key) past[past.length - 1].label = label;
      else past.push({ label, state });
      open = key;
      if (past.length > 200) past = past.slice(-200);
      future = [];
      state = next;
    },
    /** The slider was let go: the next change is a new step. */
    close() { open = ''; },
    undo(steps = 1) {
      for (; steps > 0 && past.length; steps--) { const last = /** @type {{label: string, state: T}} */ (past.pop()); future.push({ label: last.label, state }); state = last.state; }
      open = '';
    },
    redo(steps = 1) {
      for (; steps > 0 && future.length; steps--) { const next = /** @type {{label: string, state: T}} */ (future.pop()); past.push({ label: next.label, state }); state = next.state; }
      open = '';
    },
    /** @param {T} next */
    reset(next) { past = []; future = []; state = next; open = ''; },
  };
}
