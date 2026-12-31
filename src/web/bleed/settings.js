// @ts-check
/* The settings of the print bleed page, without DOM (tested in Node): the rows of its side panel, defaults,
 * presets, units, and the options for lib/bleed.js.
 */
import { CARD_W_MM, MM_PER_INCH, parseLength } from '../lib/bleed.js';
import { same } from '../lib/history.js';

/** @typedef {Record<string, any>} Settings numbers, choices and switches; the bleed in `unit`, null: empty */
/** @typedef {import('../ui/components.js').SettingField & {group: string}} Field */

export const SIDES = ['top', 'right', 'bottom', 'left'];
export const DEFAULTS = Object.freeze(/** @type {Settings} */ ({
  unit: 'in', perSide: false, all: 0.125, top: null, right: null, bottom: null, left: null,
  method: 'auto', color_mode: 'along', smear_radius: 2, inpaint_radius: 5,
  corners: 'auto', inset: 0, band: null, resolution: 'original',
}));
export const GUIDES = ['cut', 'safe'];

export const PRESETS = [
  { value: 0.125, unit: 'in', label: '1/8 in', note: 'MakePlayingCards', title: '1/8 inch on every side: MakePlayingCards and most proxy printers' },
  { value: 3, unit: 'mm', label: '3 mm', note: '', title: '3 mm on every side: common for European print shops' },
  { value: 0, unit: 'mm', label: 'None', note: '', title: 'No bleed: only square the corners' },
];

export const METHODS = [
  { value: 'auto', label: 'Automatic', title: 'Colour for plain borders, mirror for everything else.' },
  { value: 'replicate', label: 'Replicate', title: 'Stretches the outermost pixels outward.' },
  { value: 'mirror', label: 'Mirror', title: 'Reflects the card border at the cut line.' },
  { value: 'color', label: 'Colour', title: 'Fills with the border colour sampled near the edge.' },
  { value: 'smear', label: 'Smear', title: 'Continues the edge and softens it with distance.' },
  { value: 'inpaint', label: 'Inpaint', title: 'Fills from the surroundings (Telea); slow on large cards.' },
];
/** @param {string} method */
export const methodName = (method) => (METHODS.find((m) => m.value === method)?.label || method).toLowerCase();

/** The rows of the panel, except the list of methods. @type {Field[]} */
export const FIELDS = [
  { name: 'all', group: 'bleed', kind: 'number', label: 'All sides', title: '', min: 0, max: 1e5, by: 'any', unit: 'in' },
  ...SIDES.map((name) => /** @type {Field} */ ({ name, group: 'bleed', kind: 'number', label: name[0].toUpperCase() + name.slice(1), title: '', min: 0, max: 1e5, by: 'any', unit: 'in' })),
  { name: 'unit', group: 'bleed', kind: 'select', label: 'Unit', title: '',
    options: [['mm', 'millimetres'], ['in', 'inches'], ['pt', 'points (1/72 in)'], ['px', 'pixels'], ['%', '% of the card width']] },
  { name: 'perSide', group: 'bleed', kind: 'check', label: 'Different per side', title: '' },

  { name: 'color_mode', group: 'method', kind: 'select', label: 'Colour', title: '',
    options: [['along', 'following the edge'], ['sides', 'one per side'], ['uniform', 'one for the whole card']] },
  { name: 'smear_radius', group: 'method', kind: 'number', label: 'Softness', title: 'Neighbourhood that is averaged; larger is softer', min: 1, max: 8, by: 1 },
  { name: 'inpaint_radius', group: 'method', kind: 'number', label: 'Radius', title: 'Neighbourhood that is considered for each filled pixel', min: 1, max: 15, by: 1, unit: 'px' },

  { name: 'corners', group: 'edge', kind: 'select', label: 'Corners', title: 'Which pixels are card content. The rest, the rounded corners, is generated.',
    options: [['auto', 'automatic'], ['alpha', 'transparent pixels'], ['round', 'standard rounded shape'], ['none', 'already square']] },
  { name: 'inset', group: 'edge', kind: 'number', label: 'Ignore edge', title: 'Pixels of the card edge to generate again instead of keeping, e.g. a white scan edge or a dark cut line', min: 0, max: 100, by: 1, unit: 'px' },
  { name: 'band', group: 'edge', kind: 'number', label: 'Sampled border', title: 'Depth of the border that is looked at for its colours and to tell whether it is plain. Empty: 2 % of the card width, or 1 % for a narrow border.', min: 1, max: 200, by: 1, unit: 'px', empty: 'auto' },

  { name: 'resolution', group: 'resolution', kind: 'select', label: 'Card', title: 'Original keeps the pixels of the picture. A dpi value resamples the card to its real width of 63 mm at that resolution.',
    options: [['original', 'Original'], ['300', '300 dpi'], ['600', '600 dpi'], ['1200', '1200 dpi']] },
];

/** A value in words, as the undo list and the presets show it. @param {string} name @param {any} value @param {string} [unit] of the bleed */
export function valueText(name, value, unit) {
  if (name === 'method') return methodName(value);
  const f = FIELDS.find((x) => x.name === name);
  if (f?.kind === 'check') return value ? 'on' : 'off';
  if (f?.kind === 'select') return (f.options || []).find(([v]) => v === value)?.[1] || String(value);
  const of = f?.group === 'bleed' ? unit : f?.unit;
  return value === null ? 'automatic' : `${value}${of ? ` ${of}` : ''}`;
}

/** Which rows count with these settings; the others are hidden. @param {Settings} s @param {string} name */
export function shows(s, name) {
  if (name === 'all') return !s.perSide;
  if (SIDES.includes(name)) return s.perSide;
  if (name === 'color_mode') return s.method === 'color' || s.method === 'auto';
  if (name === 'smear_radius') return s.method === 'smear';
  if (name === 'inpaint_radius') return s.method === 'inpaint';
  return true;
}

/** Settings from storage; also the texts that were stored before 0.9.0. Unknown and wrong values are dropped. @param {any} data @returns {Settings} */
export function fromStored(data) {
  /** @type {Settings} */ const out = { ...DEFAULTS };
  if (!data || typeof data !== 'object') return out;
  for (const f of FIELDS) {
    const v = data[f.name];
    if (v === undefined) continue;
    if (f.kind === 'number') {
      const n = v === '' || v === null ? null : Number(v);
      if (n === null ? DEFAULTS[f.name] === null : n >= Number(f.min) && n <= Number(f.max)) out[f.name] = n;
    } else if (f.kind === 'check' ? typeof v === 'boolean' : (f.options || []).some(([o]) => o === v)) out[f.name] = v;
  }
  if (METHODS.some((m) => m.value === data.method)) out.method = data.method;
  return out;
}

/** The settings for a file: all of them, since a default may change. @param {Settings} s @returns {Settings} */
export const toRecord = (s) => ({ ...Object.fromEntries(Object.keys(DEFAULTS).map((k) => [k, s[k] ?? null])), all: s.all ?? 0 });

/** The guides that are on, from storage. Before 0.9.0 one switch was for both. @param {any} v @returns {string[]} */
export const guidesFromStored = (v) => (Array.isArray(v) ? GUIDES.filter((g) => v.includes(g)) : v === false ? [] : [...GUIDES]);

/** Target print resolution, or null for the picture's own pixels. @param {Settings} s */
export const chosenDpi = (s) => (s.resolution === 'original' ? null : Number(s.resolution));

/** The bleed for lib/bleed.js, e.g. "0.125in" or "3mm 2mm 3mm 2mm". @param {Settings} s */
export function bleedSpec(s) {
  const v = (/** @type {string} */ n) => `${s[n] ?? 0}${s.unit}`;
  return s.perSide ? SIDES.map(v).join(' ') : v('all');
}

/** @param {Settings} s @returns {import('../lib/bleed.js').BleedOptions} */
export const toOptions = (s) => ({
  bleed: bleedSpec(s), method: s.method, color_mode: s.color_mode, inset: Math.round(s.inset ?? 0), band: s.band ? Math.round(s.band) : null,
  corners: s.corners, dpi: chosenDpi(s), smear_radius: Math.round(s.smear_radius || DEFAULTS.smear_radius), inpaint_radius: Math.round(s.inpaint_radius || DEFAULTS.inpaint_radius),
});

/** A length in another unit. @param {number} value @param {string} from @param {string} to @param {number} dpi @param {number} width of the card in px */
export const convert = (value, from, to, dpi, width) => (from === to ? value
  : Math.round(parseLength(`${value}${from}`, dpi, width) / parseLength(`1${to}`, dpi, width) * 1000) / 1000);

/** One setting changed; what depends on it follows. @param {Settings} s @param {string} name @param {any} value
 * @param {{dpi: number, width: number}} [card] for the units; without a card one at 300 dpi @returns {Settings} */
export function withChange(s, name, value, card = { dpi: 300, width: 300 * CARD_W_MM / MM_PER_INCH }) {
  /** @type {Settings} */ const next = { ...s, [name]: value };
  if (name === 'unit') for (const n of ['all', ...SIDES]) if (s[n] !== null) next[n] = convert(s[n], s.unit, value, card.dpi, card.width); // the bleed stays as large as it is
  if (name === 'perSide' && value) for (const n of SIDES) if (s[n] === null) next[n] = s.all;
  return next;
}

/** The default of a row; that of the bleed in the unit that is set. @param {Settings} s @param {string} name @param {{dpi: number, width: number}} [card] */
export const defaultFor = (s, name, card) => (name === 'all' ? withChange(DEFAULTS, 'unit', s.unit, card).all : DEFAULTS[name]);

/** @param {Settings} s @param {typeof PRESETS[number]} p @returns {Settings} */
export const withPreset = (s, p) => ({ ...s, perSide: false, all: p.value, unit: p.unit });
/** The preset that these settings match, or -1. @param {Settings} s */
export const presetOf = (s) => PRESETS.findIndex((p) => !s.perSide && s.all === p.value && (s.unit === p.unit || p.value === 0));

/** What to keep for the next visit. @param {Settings} s @returns {Settings} */
export const toStored = (s) => Object.fromEntries(Object.entries(s).filter(([k, v]) => !same(v, DEFAULTS[k])));
