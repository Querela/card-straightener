// @ts-check
/* What a preset of line art holds (plan 50), without DOM (tested in Node): the settings with their names and values in words, what
 * the page shows, and which values are valid. The window is in ../ui/presets.js. Marks, a frame set by hand and picked colours
 * belong to one card and are never in a preset.
 */
import { STUDIES } from './analysis/studies.js';
import { GUIDES, MIRRORS, readGuides } from './guides.js';
import { LAYERS, PRESET_NAMES } from './panel.js';
import { defaultOf, FIELDS, fromRecord, fromStored, keptWindow, presetSettings, PRESETS, STEPS, toRecord, usesPens, valueText } from './settings.js';

/** @typedef {import('./settings.js').Settings} Settings @typedef {import('./palettes.js').Pen} Pen */
/** @typedef {import('../lib/presets.js').Field} Field @typedef {import('../lib/presets.js').Parts} Parts */

/** The palette of the legend goes with its pens, as it may be missing elsewhere. */
export const TOGETHER = [['palette', 'palette_name', 'pens']];

/** @param {import('./settings.js').Field} f */
const groupOf = (f) => (f.step === 'quick' ? 'Main settings' : f.step === 'analysis' ? `Analysis: ${STUDIES.find((s) => s.id === f.study)?.name || ''}` : STEPS.find((s) => s.id === f.step)?.name || '');
/** @param {string} name of a step @param {Field[]} more */
const after = (name, more) => ({ name, more });

/** What is a setting of its own beside the rows of the panel, and the row that it follows. */
const OTHERS = [
  after('width', [
    { name: 'window', label: 'Part of the card', group: 'Card', text: (v) => (v === 'art' ? 'art window' : 'whole card') },
    { name: 'size', label: 'Size of the picture', group: 'Card', text: (v) => `${v} px` },
  ]),
  after('study_names', [
    { name: 'study_hidden', label: 'Hidden areas', group: 'Analysis: Card layout', text: (v) => (v?.length ? v.join(', ') : 'none') },
  ]),
  after('numbers', [
    // two palettes with the same pens count as the same, whatever they are called here
    { name: 'palette', label: 'Legend', group: 'Colour by numbers', value: (all) => (all.pens ? all.pens.map((/** @type {Pen} */ c) => `${c.code} ${c.hex}`).sort() : all.palette),
      text: (v, all) => (all.pens ? `${all.palette_name || 'pens'} (${all.pens.length} pens)` : v === '' ? 'numbers only' : v === 'names' ? 'colour names' : String(v).replace(/^file:/, '')) },
  ]),
];

/** @type {Field[]} */
export const SETTING_FIELDS = FIELDS.filter((f) => f.name !== 'mark_poor').flatMap((f) => [
  { name: f.name, label: f.label, group: groupOf(f), text: (/** @type {any} */ v) => valueText(f, v) },
  ...(OTHERS.find((o) => o.name === f.name)?.more || []),
]);

const VIEW_NAMES = /** @type {Record<string, string>} */ ({ result: 'Result', side: 'Side by side', colors: 'Colours and lines', tones: 'Tones', light: 'Light and shadow' });
const share = (/** @type {number} */ v) => `${Math.round(v * 100)} %`;
/** @type {Field[]} */
export const VIEW_FIELDS = [
  { name: 'view', label: 'View', group: 'View', text: (v) => VIEW_NAMES[v] || '' },
  { name: 'below', label: 'Card below', group: 'View', text: share },
  { name: 'layers', label: 'Own layers', group: 'View', text: (v) => (v ? LAYERS.filter((l) => v[l.name]).map((l) => `${l.label} ${share(v[l.name])}`).join(', ') || 'none' : 'off') },
  { name: 'mark_poor', label: 'Mark poor matches', group: 'View', text: (v) => (v ? 'on' : 'off') },
  { name: 'guides', label: 'Guides', group: 'View', value: (all) => (all.guides || []).map((/** @type {string} */ g) => [g, all.mirrors?.[g] || 'off']),
    text: (v, all) => (v || []).map((/** @type {string} */ g) => `${GUIDES.find((o) => o.value === g)?.label}${all.mirrors?.[g] ? ` (${MIRRORS.find((m) => m.value === all.mirrors[g])?.label.toLowerCase()})` : ''}`).join(', ') || 'none' },
];

/** The settings of the page as a preset keeps them. @param {Settings} s @param {{name: string, colors: Pen[]} | null} pens as for `toRecord` @returns {Settings} */
export function presetOfPage(s, pens) {
  const { marks: _, ...all } = toRecord({ ...s, window: keptWindow(s) }, pens);
  return all;
}

/** What the page shows. @param {{view: string, below: number, layers: Record<string, number> | null, mark_poor: boolean, guides: string[], mirrors: Record<string, string>}} now */
export const viewOfPage = ({ guides, mirrors, ...now }) => ({ ...now, guides: [...guides], mirrors: Object.fromEntries(guides.filter((g) => (mirrors[g] || 'off') !== 'off').map((g) => [g, mirrors[g]])) });

/** Only valid values; the rest is at its default. The pens are checked when they are used (`fitting` of palettes.js). @param {Parts} parts @returns {Parts} */
export function cleanParts({ settings, view }) {
  /** @type {Parts} */ const out = {};
  if (settings) {
    const s = fromRecord(settings, false).settings, pens = Array.isArray(settings.pens) ? settings.pens.filter((/** @type {any} */ c) => typeof c?.code === 'string' && typeof c.hex === 'string') : [];
    out.settings = presetOfPage(s, usesPens(s) && pens.length ? { name: String(settings.palette_name || ''), colors: pens } : null);
  }
  if (view) {
    const opacity = (/** @type {any} */ v) => (typeof v === 'number' && v >= 0 && v <= 1 ? v : 0);
    const layers = view.layers && typeof view.layers === 'object' ? Object.fromEntries(LAYERS.filter((l) => opacity(view.layers[l.name])).map((l) => [l.name, opacity(view.layers[l.name])])) : null;
    out.view = viewOfPage({ view: view.view in VIEW_NAMES ? view.view : 'result', below: opacity(view.below), layers, mark_poor: view.mark_poor !== false, ...readGuides(view) });
  }
  return out;
}

export const PRESET_DEFAULTS = /** @type {Required<Parts>} */ (cleanParts({ settings: fromStored(null), view: { mark_poor: defaultOf('mark_poor') } }));

/** The buttons at the top of the panel. */
export const BUILT_IN = Object.keys(PRESETS).map((id) => ({ name: PRESET_NAMES[id][0], note: `${PRESET_NAMES[id][1]}.`, settings: presetSettings(id) }));
