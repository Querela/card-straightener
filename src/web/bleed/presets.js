// @ts-check
/* What a preset of print bleed holds (plan 50), without DOM (tested in Node): the settings with their names and values in
 * words, what the page shows, and which values are valid. The window is in ../ui/presets.js.
 */
import { DEFAULTS, FIELDS, fromStored, GUIDES, guidesFromStored, PRESETS, SIDES, toRecord, valueText } from './settings.js';

/** @typedef {import('../lib/presets.js').Field} Field @typedef {import('../lib/presets.js').Parts} Parts */

const AMOUNTS = ['all', ...SIDES];
/** An amount means nothing without its unit, and one side nothing without the others. */
export const TOGETHER = [[...AMOUNTS, 'unit', 'perSide']];
const GROUPS = /** @type {Record<string, string>} */ ({ bleed: 'Bleed', method: 'Method', edge: 'Card edge', resolution: 'Resolution' }); // as in the panel

/** Only what counts: one amount for all sides, or one for each. @param {string} name @param {import('./settings.js').Settings} s */
const counts = (name, s) => !AMOUNTS.includes(name) || (name === 'all') !== s.perSide;

const rows = FIELDS.map((f) => /** @type {Field} */ ({
  name: f.name, label: f.name === 'color_mode' ? 'Colour of the fill' : f.label, group: GROUPS[f.group],
  text: (v, all) => (counts(f.name, all) ? valueText(f.name, v, all.unit) : '–'),
  ...(AMOUNTS.includes(f.name) ? { value: (/** @type {any} */ all) => (counts(f.name, all) ? all[f.name] ?? null : null) } : {}),
}));
/** @type {Field[]} */
export const SETTING_FIELDS = rows.flatMap((f) => (f.name === 'color_mode' ? [{ name: 'method', label: 'Fill', group: 'Method', text: (/** @type {any} */ v) => valueText('method', v) }, f] : [f]));

const VIEW_NAMES = /** @type {Record<string, string>} */ ({ single: 'Result', compare: 'Compare methods' });
const GUIDE_NAMES = /** @type {Record<string, string>} */ ({ cut: 'Cut line', safe: 'Safe area' });
/** @type {Field[]} */
export const VIEW_FIELDS = [
  { name: 'view', label: 'View', group: 'View', text: (v) => VIEW_NAMES[v] || '' },
  { name: 'guides', label: 'Guides', group: 'View', text: (v) => (v || []).map((/** @type {string} */ g) => GUIDE_NAMES[g]).join(', ') || 'none' },
];

/** Only valid values; the rest is at its default. @param {Parts} parts @returns {Parts} */
export const cleanParts = ({ settings, view }) => ({
  ...(settings ? { settings: toRecord(fromStored(settings)) } : {}),
  ...(view ? { view: { view: view.view in VIEW_NAMES ? view.view : 'single', guides: guidesFromStored(view.guides) } } : {}),
});

export const PRESET_DEFAULTS = /** @type {Required<Parts>} */ (cleanParts({ settings: DEFAULTS, view: { guides: GUIDES } }));

/** The amounts at the top of the panel. */
export const BUILT_IN = PRESETS.map(({ value, unit, label, title }) => ({ name: label, note: `${title}.`, settings: { perSide: false, all: value, unit } }));
