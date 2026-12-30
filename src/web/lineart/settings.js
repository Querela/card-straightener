// @ts-check
/* The settings of the line art page, without DOM (tested in Node): defaults and presets as in
 * src/card_straightener/lineart/options.py (tests/python/test_lineart_page.py compares them), the
 * sliders with their steps, and which step the picture shows after a change.
 */
import { same } from '../lib/history.js';

/** @typedef {{kind: 'subject' | 'background' | 'remove', x: number, y: number, size?: string}} Mark x, y: shares of the card */
/** @typedef {Record<string, any>} Settings names as in LineartOptions */

export const DEFAULTS = Object.freeze(/** @type {Settings} */ ({
  size: 1024, window: null, subject_only: false, upscale: null, overflow: false, text_fill: 100, artwork_text: false,
  find_subject: true, remove_stamps: false, remove_icons: false, marks: [], detail_subject: 50, detail_background: 50,
  edges: 100, drawing: 0, ink: null, borders: null, shortest: 100, gap: 6,
  colors: 14, smoothing: 4, min_area: 800, small_details: 50, join_colors: 0, painted: false, numbered: true, color_names: false, pens: [], pens_only: false, compare_pens: true, poor_match: 9,
  width: 100, width_outline: 5, width_inner: 3, width_background: 2,
}));

/** Settings that only the page knows. `palette`: '' for numbers only, 'names' for colour names, or the id of a palette of pens. */
export const PAGE_DEFAULTS = Object.freeze(/** @type {Settings} */ ({ numbers: false, palette: '', mark_poor: true }));
const ALL = Object.freeze(/** @type {Settings} */ ({ ...DEFAULTS, ...PAGE_DEFAULTS }));
/** @param {string} name */
export const defaultOf = (name) => ALL[name];
/** Only sent with colour by numbers, so that the drawing alone has the same settings with and without them. */
const NUMBER_SETTINGS = ['painted', 'numbered'];
const PEN_SETTINGS = ['pens', 'pens_only', 'compare_pens', 'poor_match'];

export const PRESETS = /** @type {Record<string, Settings>} */ ({
  simple: { detail_subject: 0, detail_background: 0, colors: 8, min_area: 2400 },
  balanced: {},
  detailed: { detail_subject: 100, detail_background: 100, colors: 22, min_area: 300 },
});
const PRESET_KEYS = ['detail_subject', 'detail_background', 'colors', 'min_area'];

/** What a mark can mean: the eye, the head or the whole figure; as in options.py. */
const MARK_SIZES = ['auto', 'small', 'medium', 'large'];

/** Settings of one card, not kept for the next one. */
export const PER_CARD = ['window', 'marks'];

/** Settings of one visit: the page opens with the result, so colour by numbers must not be ticked already. Its palette is kept. */
const PER_VISIT = ['numbers'];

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
  { n: 7, name: 'Colour by numbers', title: 'Areas with the number of their colour, and a legend; switched on in its settings', thumb: 'numbers' },
];

/**
 * @typedef {import('../ui/components.js').SettingField & {step: number, model?: string, values?: Record<string, any>, pens?: boolean}} Field
 *   step: its group, 1 to 7, 0 for the quick sliders; model: without it the setting has no effect;
 *   values: of a select, the setting's value by key, if it is not the key itself; pens: only with a palette of pens
 */

/** @type {Field[]} */
export const FIELDS = [
  { name: 'detail_subject', step: 0, kind: 'range', label: 'Subject detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the subject gets: 0 only the clearest, 100 nearly all' },
  { name: 'detail_background', step: 0, kind: 'range', label: 'Background detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the background gets: 0 only the clearest, 100 nearly all' },
  { name: 'width', step: 0, kind: 'range', label: 'Line width', min: 40, max: 250, by: 5, unit: '%', title: 'All lines thinner or thicker; the single widths are under Result' },

  { name: 'overflow', step: 1, kind: 'check', label: 'Subject may leave the frame', title: 'For cards whose subject reaches over the art window. The background still ends at the frame. Without effect on the full card.', model: 'subject' },
  { name: 'upscale', step: 1, kind: 'select', label: 'Enlarge smoothly', title: 'Enlarge the picture with a model, so its lines do not follow the pixels. It adds no detail.', model: 'upscale',
    options: [['auto', 'small pictures'], ['on', 'always'], ['off', 'never']], values: { auto: null, on: true, off: false } },

  { name: 'text_fill', step: 2, kind: 'range', label: 'Remove printed text', min: 0, max: 100, by: 10, unit: '%', title: '100: the text gives way to the colours around it, 0: it is drawn like the rest', model: 'ocr' },
  { name: 'artwork_text', step: 2, kind: 'check', label: 'Also lettering in the art', title: 'Large lettering that belongs to the art, e.g. attack names of Mega Attack Rares', model: 'ocr' },
  { name: 'remove_stamps', step: 2, kind: 'check', label: 'Remove known stamps', title: 'Set logos on promo cards and the anniversary Pikachu. Others: choose Click: Remove and click on them.' },
  { name: 'remove_icons', step: 2, kind: 'check', label: 'Remove icons and labels', title: 'For full art cards: stage, energy types and costs, the row with weakness, the rule box and the set' },

  { name: 'find_subject', step: 3, kind: 'check', label: 'Find the subject', title: 'The subject gets the outline and its own detail. Off: the whole picture is drawn alike.', model: 'subject' },

  { name: 'colors', step: 4, kind: 'range', label: 'Colours', min: 2, max: 40, by: 1, title: 'How many colours at most' },
  { name: 'smoothing', step: 4, kind: 'range', label: 'Smoothing', min: 0, max: 10, by: 1, title: 'More rounds remove texture and shading' },
  { name: 'min_area', step: 4, kind: 'range', label: 'Smallest area', min: 0, max: 4000, by: 100, unit: 'px', title: 'Smaller areas join a neighbour' },
  { name: 'small_details', step: 4, kind: 'range', label: 'Keep small details', min: 0, max: 100, by: 5, unit: '%', title: 'Small areas that stand out from everything around them stay: eyes, mouths' },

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
  { name: 'join_colors', step: 6, kind: 'range', label: 'Join colours within the lines', min: 0, max: 100, by: 5, unit: '%', title: 'For Colours and lines and for Colour by numbers: similar colours within what the lines and the subject’s edge enclose become one. The lines stay as they are. 0: the colours of step 4' },

  { name: 'numbers', step: 7, kind: 'check', label: 'Colour by numbers', title: 'Also make a page with a number in every area and a legend. Takes a few seconds more per change.' },
  { name: 'painted', step: 7, kind: 'check', label: 'Colour it in', title: 'The areas in the colours that the legend gives for them, to see how the finished page will look. With a palette these are its pens.' },
  { name: 'numbered', step: 7, kind: 'check', label: 'Show the numbers', title: 'Off: no numbers in the areas and in the legend, which still lists the colours, every pen once' },
  { name: 'pens_only', step: 7, kind: 'select', label: 'Use the pens', title: 'To name them: the areas and colours of the card stay, the legend names the closest pen. To paint: only their colours are used, and neighbouring areas with the same pen become one.', pens: true,
    options: [['name', 'to name the colours'], ['paint', 'to paint only with them']], values: { name: false, paint: true } },
  { name: 'compare_pens', step: 7, kind: 'check', label: 'Card’s colour beside the pen’s', title: 'Two colours per entry of the legend: left what the card shows, right the pen', pens: true },
  { name: 'poor_match', step: 7, kind: 'range', label: 'Poor match from', min: 2, max: 30, by: 1, title: 'Colour difference from which a pen is no good match: 1 is just visible, from about 10 on two colours no longer look alike. The legend marks it with a ?', pens: true },
  { name: 'mark_poor', step: 7, kind: 'check', label: 'Mark poor matches in the picture', title: 'Stripes over the areas without a good match. Only here, not in the saved page.', pens: true },
];

/** The key of a select's option with this value. @param {Field} f @param {any} v */
export const optionOf = (f, v) => (f.values ? Object.keys(f.values).find((k) => f.values?.[k] === v) || '' : v);
/** @param {Settings} s */
export const usesPens = (s) => s.numbers && !['', 'names'].includes(s.palette);

/** What to send: only what differs from the defaults, and nothing about pens if there are none.
 * @param {Settings} s @param {{code: string, hex: string, name?: string}[]} [pens] of the chosen palette @returns {Settings} */
export function toOptions(s, pens = []) {
  /** @type {Settings} */ const all = { ...s, color_names: !!s.numbers && s.palette === 'names', pens: usesPens(s) ? pens : [] };
  return Object.fromEntries(Object.entries(all).filter(([k, v]) => k in DEFAULTS && !same(v, DEFAULTS[k]) && (all.pens.length || !PEN_SETTINGS.includes(k)) && (s.numbers || !NUMBER_SETTINGS.includes(k))));
}

/** What to keep for the next visit. @param {Settings} s @returns {Settings} */
export const toStored = (s) => Object.fromEntries(Object.entries(s).filter(([k, v]) => k in ALL && !PER_VISIT.includes(k) && !same(v, ALL[k])));

/** Settings from storage: known names only, wrong types and values outside the slider are dropped. @param {any} data @returns {Settings} */
export function fromStored(data) {
  /** @type {Settings} */ const out = { ...ALL, window: data && typeof data === 'object' ? keptWindow(data) : null };
  if (data && typeof data.palette === 'string') out.palette = data.palette;
  else if (data && data.color_names === true) out.palette = 'names'; // before 0.8
  for (const f of FIELDS) {
    const v = data && typeof data === 'object' ? data[f.name] : undefined;
    if (v === undefined || PER_VISIT.includes(f.name)) continue; // versions before 0.9 stored them
    if (f.kind === 'range' ? typeof v === 'number' && v >= Number(f.min) && v <= Number(f.max)
      : f.kind === 'check' ? typeof v === 'boolean' : (f.options || []).some(([o]) => o === optionOf(f, v))) out[f.name] = v;
  }
  return out;
}

/**
 * The settings for a file: all of them, since a default may change, with the marks and the frame of the card and the pens
 * themselves, as the palette may be missing elsewhere. Not what is only on the screen.
 * @param {Settings} s @param {{name: string, colors: {code: string, hex: string, name?: string}[]} | null} pens those that are used, null: none
 * @returns {Settings}
 */
export function toRecord(s, pens) {
  const { color_names: _, mark_poor: __, pens: ___, ...all } = { ...ALL, ...s };
  return { ...all, ...(usesPens(s) && pens ? { palette_name: pens.name, pens: pens.colors } : {}) };
}

const share = (/** @type {any} */ v) => typeof v === 'number' && v >= 0 && v <= 1;
/** @param {any} v */
const isFrame = (v) => Array.isArray(v) && v.length === 4 && v.every(share) && v[0] < v[2] && v[1] < v[3];

/**
 * Settings from a file or a kept drawing; unknown and wrong values are dropped. The palette is the caller's matter.
 * @param {any} data @param {boolean} own for the same picture; else its marks and its frame are left out
 * @returns {{settings: Settings, left: string}} left: what was left out, in words
 */
export function fromRecord(data, own) {
  const settings = fromStored(data);
  settings.numbers = data?.numbers === true;
  if (Number.isInteger(data?.size) && data.size >= 256 && data.size <= 2048) settings.size = data.size; // as in options.py
  const marks = (Array.isArray(data?.marks) ? data.marks : []).filter((/** @type {any} */ m) => m && ['subject', 'background', 'remove'].includes(m.kind) && share(m.x) && share(m.y))
    .map((/** @type {any} */ { kind, x, y, size }) => ({ kind, x, y, ...(MARK_SIZES.includes(size) ? { size } : {}) }));
  const frame = isFrame(data?.window) ? data.window : null;
  if (own) Object.assign(settings, { marks }, frame ? { window: frame } : {});
  return { settings, left: own ? '' : [marks.length ? 'the marks' : '', frame ? 'the frame' : ''].filter(Boolean).join(' and ') };
}

/** @param {Settings} s @param {string} name */
export const withPreset = (s, name) => ({ ...s, ...Object.fromEntries(PRESET_KEYS.map((k) => [k, PRESETS[name][k] ?? DEFAULTS[k]])) });

/** The preset these settings match, null for none. @param {Settings} s */
export const presetOf = (s) => Object.keys(PRESETS).find((p) => PRESET_KEYS.every((k) => s[k] === (PRESETS[p][k] ?? DEFAULTS[k]))) || null;

/**
 * The step to show after a change of a setting of step `step`: the shown one if it depends on the
 * setting, else the setting's own. Opening a group never changes the picture. Colour by numbers (7)
 * is made from the flat colours, so the subject and the lines show there only if colours join within them,
 * and the widths of the lines never.
 * @param {number} step 0: a quick slider @param {number} shown @param {boolean} colorsShow the lines or the shown result use the flat colours
 * @param {boolean} [joins] colours join within the lines
 */
export function stepAfterChange(step, shown, colorsShow, joins = false) {
  if (shown === 7) return (joins ? [6] : [0, 3, 5, 6]).includes(step) ? step || 6 : 7;
  if (step === 0) return shown < 5 ? 6 : shown;
  if (shown < step) return step;
  return step === 4 && shown > 4 && !colorsShow ? 4 : shown;
}

/** A value as the undo list shows it. @param {Field} f @param {any} v */
export function valueText(f, v) {
  if (f.kind === 'check') return v ? 'on' : 'off';
  if (f.kind === 'select') return (f.options || []).find(([o]) => o === optionOf(f, v))?.[1] || String(v);
  return v === null ? 'automatic' : `${v}${f.unit ? ` ${f.unit}` : ''}`;
}
