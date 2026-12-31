// @ts-check
/* What a preset of card info holds (plan 50), without DOM (tested in Node): only what is shown, as nothing else of the page can be
 * set. Not in it: corrections and answers, which belong to a card, and whether pictures may be loaded from other sites, as a
 * preset must not switch that on. The window is in ../ui/presets.js.
 */
import { ICONS, LABELS, LINE_WIDTH, PLACES } from './values.js';

/** @typedef {import('../lib/presets.js').Field} Field @typedef {import('../lib/presets.js').Parts} Parts */

const NAMES = /** @type {Record<string, string>} */ ({ layout: 'Art window', border: 'Border', stamp: 'Stamp', ...ICONS });
/** What an entry of values.js is called. @param {string} id */
const nameOf = (id) => (id.startsWith('text:') ? PLACES[id.slice(5)] || id.slice(5) : NAMES[id] || id);
const onOff = (/** @type {any} */ v) => (v ? 'on' : 'off');

/** @type {Field[]} */
export const VIEW_FIELDS = [
  { name: 'width', label: 'Line width', group: 'Drawing', text: (v) => `${v}×` },
  { name: 'labels', label: 'Labels', group: 'Drawing', text: (v) => LABELS.find((l) => l.value === v)?.label || '' },
  { name: 'hidden', label: 'Hidden boxes', group: 'Drawing', text: (v) => (v || []).map(nameOf).join(', ') || 'none' },
  { name: 'beside', label: 'Side by side', group: 'Official card', text: onOff },
  { name: 'loupe', label: 'Loupe', group: 'Official card', text: onOff },
];

/** Only valid values; the rest is at its default. Settings of the result there are none. @param {Parts} parts @returns {Parts} */
export const cleanParts = ({ view: v }) => (v ? { view: {
  width: v.width >= LINE_WIDTH.min && v.width <= LINE_WIDTH.max ? Number(v.width) : 1, labels: LABELS.some((l) => l.value === v.labels) ? v.labels : LABELS[0].value,
  hidden: Array.isArray(v.hidden) ? [...new Set(v.hidden.filter((/** @type {any} */ id) => typeof id === 'string' && id.length <= 40))].sort() : [], beside: v.beside === true, loupe: v.loupe === true,
} } : {});

export const PRESET_DEFAULTS = Object.freeze({ settings: {}, view: /** @type {import('../lib/presets.js').Values} */ (cleanParts({ view: {} }).view) });
