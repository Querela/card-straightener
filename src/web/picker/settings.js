// @ts-check
/* The settings of the corner picker that are kept beyond a picture, without DOM (tested in Node): those of the detection and of
 * the Output tab with their defaults and valid values, and what a preset holds of them (plan 50; the window is in
 * ../ui/presets.js). Points and guides belong to one picture, the optional models need a download: they are never in a preset.
 */
import { createStore, LINE_SCALE, SHOW_GROUPS } from './picker.js';

/** @typedef {import('../lib/presets.js').Field} Field @typedef {import('../lib/presets.js').Parts} Parts @typedef {import('../lib/presets.js').Values} Values */

/** cards: look for other cards in the photo; check: compare outlines with the known designs (plan 59); official: all are official ones, whose designs are known; occlusion: only in the browser */
export const DETECTION = Object.freeze({ cards: true, check: true, official: false, occlusion: false });
/** width: only of the resolution "custom"; radius: % of a standard card's, null: that one, or what the arc guides say; bend: straighten bends; fill: continue the card into a narrow strip outside the photo */
export const OUTPUT = Object.freeze(/** @type {Values} */ ({ resolution: 'original', width: null, margin: 0, transparent: false, radius: null, bend: true, fill: false }));
const RESOLUTIONS = ['original', '96', '150', '300', '600', 'custom']; // the options in picker.html
const RANGES = /** @type {Record<string, [number, number]>} */ ({ width: [50, 6000], margin: [-500, 500], radius: [0, 200] });

/** @param {'width' | 'margin' | 'radius'} name @param {any} v */
export const inRange = (name, v) => typeof v === 'number' && v >= RANGES[name][0] && v <= RANGES[name][1];
/** The nearest valid number. @param {'width' | 'margin' | 'radius'} name @param {number} v */
export const intoRange = (name, v) => Math.min(RANGES[name][1], Math.max(RANGES[name][0], v));

/** A resolution other than the width that belongs to it would be another picture. */
export const TOGETHER = [['resolution', 'width']];
const onOff = (/** @type {any} */ v) => (v ? 'on' : 'off');

/** @type {Field[]} */
export const SETTING_FIELDS = [
  { name: 'cards', label: 'Look for other cards', group: 'Detection', text: onOff },
  { name: 'check', label: 'Check with known designs', group: 'Detection', text: onOff },
  { name: 'official', label: 'Official cards only', group: 'Detection', text: onOff },
  { name: 'occlusion', label: 'Occlusion layer (in the browser)', group: 'Detection', text: onOff },
  { name: 'resolution', label: 'Resolution', group: 'Output', text: (v) => (v === 'original' ? 'Original' : v === 'custom' ? 'Custom' : `${v} dpi`) },
  { name: 'width', label: 'Card width', group: 'Output', text: (v) => (v === null ? 'from the resolution' : `${v} px`) },
  { name: 'margin', label: 'Margin', group: 'Output', text: (v) => `${v} px` },
  { name: 'bend', label: 'Straighten bends', group: 'Output', text: onOff },
  { name: 'fill', label: 'Fill missing strip', group: 'Output', text: onOff },
  { name: 'transparent', label: 'Transparent, rounded corners', group: 'Output', text: onOff },
  { name: 'radius', label: 'Corner radius', group: 'Output', text: (v) => (v === null ? 'automatic' : `${v} %`) },
];

const AID_NAMES = /** @type {Record<string, string>} */ ({ outside: 'Fade outside', inside: 'Fade card', off: 'Off' });
/** @type {Field[]} */
export const VIEW_FIELDS = [
  { name: 'lines', label: 'Lines', group: 'View', text: (v) => (v === 'segments' ? 'Neighbours' : 'Fitted') },
  { name: 'mask', label: 'Aid', group: 'View', text: (v) => AID_NAMES[v] || '' },
  { name: 'preview', label: 'Live preview', group: 'View', text: onOff },
  { name: 'hidden', label: 'Hidden points and lines', group: 'View', text: (v) => SHOW_GROUPS.filter((g) => (v || []).includes(g.value)).map((g) => g.label).join(', ') || 'none' },
  { name: 'scale', label: 'Width of the lines', group: 'View', text: (v) => `${Math.round(100 * v)} %` },
  { name: 'main', label: 'Show main card', group: 'View', text: onOff },
  { name: 'others', label: 'Show other cards', group: 'View', text: onOff },
];

/** What the store shows, as a preset keeps it. @param {any} s @returns {Values} */
export const viewOf = (s) => ({ lines: s.lineMode, mask: s.mask, preview: s.preview, hidden: SHOW_GROUPS.map((g) => g.value).filter((g) => !s.show[g]), scale: s.lineScale, main: s.cards.main, others: s.cards.show });

/** The actions of the store for a view; only what differs, as showing a group also changes what a click adds. @param {any} s @param {Values} view @returns {any[]} */
export const viewActions = (s, view) => [
  { type: 'setLineMode', mode: view.lines }, { type: 'setAid', mask: view.mask, preview: view.preview }, { type: 'setLineScale', value: view.scale }, { type: 'setCards', main: view.main, show: view.others },
  ...SHOW_GROUPS.filter((g) => s.show[g.value] === view.hidden.includes(g.value)).map((g) => ({ type: 'setShow', group: g.value, on: !s.show[g.value] })),
];

const VIEW = viewOf(createStore().getState());
export const PRESET_DEFAULTS = Object.freeze({ settings: { ...DETECTION, ...OUTPUT }, view: VIEW });

/** Only valid values; the rest is at its default. @param {Parts} parts @returns {Parts} */
export function cleanParts({ settings: s, view: v }) {
  const flag = (/** @type {any} */ value, /** @type {boolean} */ otherwise) => (typeof value === 'boolean' ? value : otherwise);
  /** @type {Parts} */ const out = {};
  if (s) {
    const resolution = RESOLUTIONS.includes(s.resolution) && (s.resolution !== 'custom' || inRange('width', s.width)) ? s.resolution : OUTPUT.resolution;
    out.settings = {
      cards: flag(s.cards, DETECTION.cards), check: flag(s.check, DETECTION.check), official: flag(s.official, DETECTION.official), occlusion: flag(s.occlusion, DETECTION.occlusion),
      resolution, width: resolution === 'custom' ? s.width : null, margin: inRange('margin', s.margin) ? s.margin : OUTPUT.margin,
      transparent: flag(s.transparent, OUTPUT.transparent), radius: inRange('radius', s.radius) ? s.radius : null, bend: flag(s.bend, OUTPUT.bend), fill: flag(s.fill, OUTPUT.fill),
    };
  }
  if (v) {
    out.view = {
      lines: v.lines === 'segments' ? 'segments' : VIEW.lines, mask: v.mask in AID_NAMES ? v.mask : VIEW.mask, preview: flag(v.preview, VIEW.preview),
      hidden: Array.isArray(v.hidden) ? SHOW_GROUPS.map((g) => g.value).filter((g) => v.hidden.includes(g)) : VIEW.hidden,
      scale: v.scale >= LINE_SCALE.min && v.scale <= LINE_SCALE.max ? v.scale : VIEW.scale, main: flag(v.main, VIEW.main), others: flag(v.others, VIEW.others),
    };
  }
  return out;
}
