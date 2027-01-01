// @ts-check
/* The settings of the line art page, without DOM (tested in Node): defaults and presets as in
 * src/card_straightener/lineart/options.py (tests/python/test_lineart_page.py compares them), the
 * sliders with their steps, and which step the picture shows after a change.
 */
import { same } from '../lib/history.js';
import { LAYOUT_KINDS } from './analysis/studies.js';

/** @typedef {{kind: 'subject' | 'background' | 'remove', x: number, y: number, size?: string}} Mark x, y: shares of the card */
/** @typedef {Record<string, any>} Settings names as in LineartOptions */

export const DEFAULTS = Object.freeze(/** @type {Settings} */ ({
  size: 1024, window: null, subject_only: false, upscale: null, overflow: false, text_fill: 100, artwork_text: false,
  find_subject: true, remove_stamps: false, remove_icons: false, marks: [], detail_subject: 50, detail_background: 50,
  edges: 100, drawing: 0, ink: null, borders: null, shortest: 100, gap: 6,
  colors: 14, smoothing: 4, min_area: 800, small_details: 50, join_colors: 0,
  tones: 4, tone_area: 1600, tone_from: 'lightness', study_tones: 4, study_tone_area: 1600, study_tone_from: 'lightness', study_names: true, study_hidden: [],
  study_planes: 4, study_plane_depth: 60, study_plane_simplify: 50, study_plane_area: 2, study_plane_subject: true, study_shape_from: 'planes', study_shape_polygons: false, study_shape_area: 1.5,
  study_lines: 8, study_line_smooth: 50, study_line_length: 8, tones_as_colors: false,
  light: 60, light_base: 'lines', light_look: 'areas', light_on_colors: false, light_on_numbers: false, painted: false, numbered: true, color_names: false, pens: [], pens_only: false, compare_pens: true, poor_match: 9,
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

/** The steps of the drawing, in their order. thumb: its picture in the strip (names of lineart/pictures.py). */
export const STEPS = [
  { id: 'card', name: 'Card', title: 'The card and the part of it that is drawn. Drag the frame to change it.', thumb: 'art' },
  { id: 'text', name: 'Text', title: 'Printed text, stamps and removed objects give way to the picture around them', thumb: 'filled' },
  { id: 'subject', name: 'Subject', title: 'What counts as subject; the rest is shaded', thumb: 'subject' },
  { id: 'colors', name: 'Colours', title: 'The picture in a few flat colours', thumb: 'flat' },
  { id: 'lines', name: 'Lines', title: 'The lines, all with the same width', thumb: 'lines' },
  { id: 'shading', name: 'Shading', title: 'The picture in a few greys, and where light and shadow lie', thumb: 'tones' },
  { id: 'result', name: 'Result', title: 'The finished drawing', thumb: 'result' },
  { id: 'numbers', name: 'Colour by numbers', title: 'Areas with the number of their colour, and a legend; switched on in its settings', thumb: 'numbers' },
];
/** The number of a step as the page shows it, from 1. @param {string} id */
export const numberOf = (id) => STEPS.findIndex((s) => s.id === id) + 1;

/** Before 0.25 the open groups were stored as numbers. */
const OLD_STEPS = ['', 'card', 'text', 'subject', 'colors', 'lines', 'result', 'numbers'];
/** The open groups of the last visit. @param {any} list @returns {string[]} */
export const storedGroups = (list) => (Array.isArray(list) ? list : []).map((g) => (typeof g === 'number' ? OLD_STEPS[g] : g)).filter((g) => numberOf(g) > 0);

/**
 * @typedef {import('../ui/components.js').SettingField & {step: string, study?: string, last?: {value: any, text: string}, model?: string, values?: Record<string, any>, pens?: boolean}} Field
 *   step: its group, the id of a step, 'quick' for the sliders at the top, or 'analysis' with the picture of that mode in `study`;
 *   last: what the last position of a slider means instead of its number; model: without it the setting has no effect;
 *   values: of a select, the setting's value by key, if it is not the key itself; pens: only with a palette of pens
 */

/** The settings of the tones, which both modes have. @param {string} prefix @param {string} step @param {string} [study] @returns {Field[]} */
const toneFields = (prefix, step, study) => [
  { name: `${prefix}tones`, step, study, kind: 'range', label: 'Tones', min: 2, max: 9, by: 1, last: { value: 0, text: 'smooth' }, title: 'How many greys. They show which parts are darker or lighter than others, not how light exactly. All the way to the right: no steps, a black-and-white picture' },
  { name: `${prefix}tone_area`, step, study, kind: 'range', label: 'Smallest area of a tone', min: 0, max: 4000, by: 100, unit: 'px', title: 'Smaller areas join a neighbour' },
  { name: `${prefix}tone_from`, step, study, kind: 'select', label: 'Greys from', title: 'What makes a colour a light or a dark grey. Lightness: how light the eye sees it. Strong colours brighter: the eye also takes a strong colour for brighter than a grey. A filter lets only that colour through, as in black-and-white photography: with red, red things turn light and blue ones dark.',
    options: [['lightness', 'lightness'], ['strong', 'strong colours brighter'], ['red', 'red filter'], ['green', 'green filter'], ['blue', 'blue filter']] },
];

/** @type {Field[]} */
export const FIELDS = [
  { name: 'detail_subject', step: 'quick', kind: 'range', label: 'Subject detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the subject gets: 0 only the clearest, 100 nearly all' },
  { name: 'detail_background', step: 'quick', kind: 'range', label: 'Background detail', min: 0, max: 100, by: 5, unit: '%', title: 'How many lines the background gets: 0 only the clearest, 100 nearly all' },
  { name: 'width', step: 'quick', kind: 'range', label: 'Line width', min: 40, max: 250, by: 5, unit: '%', title: 'All lines thinner or thicker; the single widths are under Result' },

  { name: 'overflow', step: 'card', kind: 'check', label: 'Subject may leave the frame', title: 'For cards whose subject reaches over the art window. The background still ends at the frame. Without effect on the full card.', model: 'subject' },
  { name: 'upscale', step: 'card', kind: 'select', label: 'Enlarge smoothly', title: 'Enlarge the picture with a model, so its lines do not follow the pixels. It adds no detail.', model: 'upscale',
    options: [['auto', 'small pictures'], ['on', 'always'], ['off', 'never']], values: { auto: null, on: true, off: false } },

  { name: 'text_fill', step: 'text', kind: 'range', label: 'Remove printed text', min: 0, max: 100, by: 10, unit: '%', title: '100: the text gives way to the colours around it, 0: it is drawn like the rest', model: 'ocr' },
  { name: 'artwork_text', step: 'text', kind: 'check', label: 'Also lettering in the art', title: 'Large lettering that belongs to the art, e.g. attack names of Mega Attack Rares', model: 'ocr' },
  { name: 'remove_stamps', step: 'text', kind: 'check', label: 'Remove known stamps', title: 'Set logos on promo cards, the anniversary Pikachu, Pokémon League, Prerelease, Winner, snowflakes, shops and a few more. Others: choose Click: Remove and click on them.' },
  { name: 'remove_icons', step: 'text', kind: 'check', label: 'Remove icons and labels', title: 'For full art cards: stage, energy types and costs, the row with weakness, the rule box and the set' },

  { name: 'find_subject', step: 'subject', kind: 'check', label: 'Find the subject', title: 'The subject gets the outline and its own detail. Off: the whole picture is drawn alike.', model: 'subject' },

  { name: 'colors', step: 'colors', kind: 'range', label: 'Colours', min: 2, max: 40, by: 1, title: 'How many colours at most' },
  { name: 'smoothing', step: 'colors', kind: 'range', label: 'Smoothing', min: 0, max: 10, by: 1, title: 'More rounds remove texture and shading' },
  { name: 'min_area', step: 'colors', kind: 'range', label: 'Smallest area', min: 0, max: 4000, by: 100, unit: 'px', title: 'Smaller areas join a neighbour' },
  { name: 'small_details', step: 'colors', kind: 'range', label: 'Keep small details', min: 0, max: 100, by: 5, unit: '%', title: 'Small areas that stand out from everything around them stay: eyes, mouths' },

  { name: 'edges', step: 'lines', kind: 'range', label: 'Edges', min: 0, max: 200, by: 10, unit: '%', title: 'Lines where a learned detector sees an edge', model: 'edges' },
  { name: 'drawing', step: 'lines', kind: 'range', label: 'Drawn style', min: 0, max: 200, by: 10, unit: '%', title: 'Lines as an illustrator would draw them, joined with the others', model: 'drawing' },
  { name: 'ink', step: 'lines', kind: 'range', label: 'Dark strokes', min: 0, max: 200, by: 10, unit: '%', title: 'Dark lines that the artist drew. Automatic: only without the edge and the drawn style models' },
  { name: 'borders', step: 'lines', kind: 'range', label: 'Colour borders', min: 0, max: 200, by: 10, unit: '%', title: 'Borders between the flat colours. Automatic: only without the edge and the drawn style models' },
  { name: 'shortest', step: 'lines', kind: 'range', label: 'Shortest line', min: 0, max: 400, by: 25, unit: '%', title: 'Drop more or fewer of the short lines' },
  { name: 'gap', step: 'lines', kind: 'range', label: 'Close gaps', min: 0, max: 20, by: 1, unit: 'px', title: 'Join line ends that are closer than this to another line' },

  ...toneFields('', 'shading'),
  { name: 'tones_as_colors', step: 'shading', kind: 'check', label: 'Use the tones as colours', title: 'Colours and lines and Colour by numbers in these greys instead of the flat colours' },
  { name: 'light', step: 'shading', kind: 'range', label: 'Light and shadow', min: 0, max: 100, by: 5, unit: '%', title: 'How easily something counts as lighter or darker than its own colour. A pattern, such as dark stripes, can count as shadow.' },
  { name: 'light_base', step: 'shading', kind: 'select', label: 'On the colours', title: 'What lies below light and shadow. Calm: the shading within what the lines enclose is joined into one colour first. As drawn: the flat colours of step 4, which already hold part of the shading. With the tones as colours, the greys lie below instead.',
    options: [['lines', 'calm, from the lines'], ['colors', 'as drawn']] },
  { name: 'light_look', step: 'shading', kind: 'select', label: 'Show them as', title: 'Lighter and darker areas, or hints for paper: where a white pen or a second layer goes',
    options: [['areas', 'light and dark areas'], ['hints', 'hints: dots light, hatched shadow']] },
  { name: 'light_on_colors', step: 'shading', kind: 'check', label: 'Show on Colours and lines', title: 'Light and shadow also in the view Colours and lines and in its files' },
  { name: 'light_on_numbers', step: 'shading', kind: 'check', label: 'Show on Colour by numbers', title: 'Always as hints, below the numbers: dots where a white pen can go, hatching for a second layer' },
  { name: 'study_names', step: 'analysis', study: 'layout', kind: 'check', label: 'Names', title: 'What the areas are, written on them. Areas that are too small for it have no name.' },
  ...toneFields('study_', 'analysis', 'tones'),
  { name: 'study_planes', step: 'analysis', study: 'planes', kind: 'range', label: 'Planes', min: 2, max: 6, by: 1, title: 'How many planes from far to near, with the subject. Basic shapes and Main lines are made from them, too.' },
  { name: 'study_plane_depth', step: 'analysis', study: 'planes', kind: 'range', label: 'Depth', min: 0, max: 100, by: 10, unit: '%', title: 'What sorts the areas. 100: only the estimated distance. 0: only how dark they are, as dark areas often seem near. In between: both', model: 'depth' },
  { name: 'study_plane_simplify', step: 'analysis', study: 'planes', kind: 'range', label: 'Simplify', min: 0, max: 100, by: 5, unit: '%', title: 'How calm the borders are. The subject keeps its outline.' },
  { name: 'study_plane_area', step: 'analysis', study: 'planes', kind: 'range', label: 'Smallest area', min: 0, max: 10, by: 0.5, unit: '%', title: 'Smaller areas join a neighbour. In per cent of the picture' },
  { name: 'study_plane_subject', step: 'analysis', study: 'planes', kind: 'check', label: 'Subject on its own', title: 'The subject is the nearest plane. Off: it is sorted like the rest and can fall into several planes.' },
  { name: 'study_shape_from', step: 'analysis', study: 'shapes', kind: 'select', label: 'Shapes from', title: 'The planes give few shapes: the subject and the large areas. The lines give more parts, such as head and body, but also some that mean nothing.',
    options: [['planes', 'the planes: few'], ['lines', 'the lines: more parts']] },
  { name: 'study_shape_area', step: 'analysis', study: 'shapes', kind: 'range', label: 'Smallest shape', min: 0.5, max: 10, by: 0.5, unit: '%', title: 'Smaller areas get no shape. In per cent of the picture' },
  { name: 'study_shape_polygons', step: 'analysis', study: 'shapes', kind: 'check', label: 'Also polygons', title: 'Shapes with up to 7 corners where they fit clearly better: tails, ears. They can look like splinters.' },
  { name: 'study_lines', step: 'analysis', study: 'mainlines', kind: 'range', label: 'Lines', min: 1, max: 30, by: 1, title: 'How many at most, the longest first' },
  { name: 'study_line_smooth', step: 'analysis', study: 'mainlines', kind: 'range', label: 'Smoothness', min: 0, max: 100, by: 5, unit: '%', title: 'More: calmer lines that follow the picture less closely' },
  { name: 'study_line_length', step: 'analysis', study: 'mainlines', kind: 'range', label: 'Shortest line', min: 2, max: 40, by: 1, unit: '%', title: 'Shorter lines are left out. In per cent of the long side of the picture' },

  { name: 'subject_only', step: 'result', kind: 'check', label: 'Only the subject', title: 'Leave the background out', model: 'subject' },
  { name: 'width_outline', step: 'result', kind: 'range', label: 'Outline', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the line around the subject' },
  { name: 'width_inner', step: 'result', kind: 'range', label: 'Inner lines', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the lines inside the subject' },
  { name: 'width_background', step: 'result', kind: 'range', label: 'Background', min: 1, max: 12, by: 0.5, unit: 'px', title: 'Width of the lines in the background' },
  { name: 'join_colors', step: 'result', kind: 'range', label: 'Join colours within the lines', min: 0, max: 100, by: 5, unit: '%', title: 'For Colours and lines and for Colour by numbers: similar colours within what the lines and the subject’s edge enclose become one. The lines stay as they are. 0: the colours as they are in Colours' },

  { name: 'numbers', step: 'numbers', kind: 'check', label: 'Colour by numbers', title: 'Also make a page with a number in every area and a legend. Takes a few seconds more per change.' },
  { name: 'painted', step: 'numbers', kind: 'check', label: 'Colour it in', title: 'The areas in the colours that the legend gives for them, to see how the finished page will look. With a palette these are its pens.' },
  { name: 'numbered', step: 'numbers', kind: 'check', label: 'Show the numbers', title: 'Off: no numbers in the areas and in the legend, which still lists the colours, every pen once' },
  { name: 'pens_only', step: 'numbers', kind: 'select', label: 'Use the pens', title: 'To name them: the areas and colours of the card stay, the legend names the closest pen. To paint: only their colours are used, and neighbouring areas with the same pen become one.', pens: true,
    options: [['name', 'to name the colours'], ['paint', 'to paint only with them']], values: { name: false, paint: true } },
  { name: 'compare_pens', step: 'numbers', kind: 'check', label: 'Card’s colour beside the pen’s', title: 'Two colours per entry of the legend: left what the card shows, right the pen', pens: true },
  { name: 'poor_match', step: 'numbers', kind: 'range', label: 'Poor match from', min: 2, max: 30, by: 1, title: 'Colour difference from which a pen is no good match: 1 is just visible, from about 10 on two colours no longer look alike. The legend marks it with a ?', pens: true },
  { name: 'mark_poor', step: 'numbers', kind: 'check', label: 'Mark poor matches in the picture', title: 'Stripes over the areas without a good match. Only here, not in the saved page.', pens: true },
];

/** The key of a select's option with this value. @param {Field} f @param {any} v */
export const optionOf = (f, v) => (f.values ? Object.keys(f.values).find((k) => f.values?.[k] === v) || '' : v);
/** Where a slider stands for a value, and back. @param {Field} f @param {any} v */
export const toSlider = (f, v) => (f.last && v === f.last.value ? Number(f.max) : v);
/** @param {Field} f @param {number} at */
export const fromSlider = (f, at) => (f.last && at === f.max ? f.last.value : at);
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
  if (Array.isArray(data?.study_hidden)) out.study_hidden = LAYOUT_KINDS.map(([kind]) => kind).filter((kind) => data.study_hidden.includes(kind));
  for (const f of FIELDS) {
    const v = data && typeof data === 'object' ? data[f.name] : undefined;
    if (v === undefined || PER_VISIT.includes(f.name)) continue; // versions before 0.9 stored them
    if (f.kind === 'range' ? typeof v === 'number' && ((v >= Number(f.min) && v <= Number(f.max) && fromSlider(f, v) === v) || v === f.last?.value)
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

/** The settings that a preset of the panel sets. @param {string} name @returns {Settings} */
export const presetSettings = (name) => Object.fromEntries(PRESET_KEYS.map((k) => [k, PRESETS[name][k] ?? DEFAULTS[k]]));

/** @param {Settings} s @param {string} name */
export const withPreset = (s, name) => ({ ...s, ...presetSettings(name) });

/** The preset these settings match, null for none. @param {Settings} s */
export const presetOf = (s) => Object.keys(PRESETS).find((p) => PRESET_KEYS.every((k) => s[k] === (PRESETS[p][k] ?? DEFAULTS[k]))) || null;

/**
 * The step to show after a change of a setting of step `step`: the shown one if it depends on the
 * setting, else the setting's own. Opening a group never changes the picture. Colour by numbers
 * is made from the flat colours, so the subject and the lines show there only if colours join within them,
 * and the widths of the lines never.
 * The tones follow only from the card and its text, light and shadow from everything before them.
 * @param {string} step 'quick': a quick slider @param {string} shown @param {boolean} colorsShow the lines, the shown result or the shown light and shadow use the flat colours
 * @param {boolean} [joins] colours join within the lines @param {boolean} [toned] the tones take the place of the flat colours
 */
export function stepAfterChange(step, shown, colorsShow, joins = false, toned = false) {
  const before = (/** @type {string} */ a, /** @type {string} */ b) => numberOf(a) < numberOf(b);
  if (shown === 'numbers' && toned && step === 'colors') return step;
  if (shown === 'shading' && !colorsShow && !['card', 'text', 'shading'].includes(step)) return step === 'quick' ? 'result' : step;
  if (shown === 'numbers') return !(joins ? ['result'] : ['quick', 'subject', 'lines', 'result']).includes(step) ? 'numbers' : step === 'quick' ? 'result' : step;
  if (step === 'quick') return before(shown, 'lines') ? 'result' : shown;
  if (before(shown, step)) return step;
  return step === 'colors' && before('colors', shown) && !colorsShow ? 'colors' : shown;
}

/** The tones can be seen in the shown picture of the step Shading: below light and dark areas only as colours, and hints lie on white paper there.
 * @param {Settings} s @param {string} shade 'tones' or 'light' */
export const tonesShow = (s, shade) => shade === 'tones' || (s.tones_as_colors && s.light_look === 'areas');

/**
 * What to show after a change in the step Shading: the shown picture if the setting changes it, else the setting's own.
 * @param {string} name of the setting @param {Settings} s after the change
 * @param {{shown: string, view: string, shade: string}} now shade: which picture of the step, 'tones' or 'light'
 */
export function shadingAfterChange(name, s, now) {
  const inLight = now.shown === 'shading' && now.shade === 'light';
  if (inLight && (name === 'tones_as_colors' ? s.light_look === 'areas' : name.startsWith('tone') && tonesShow(s, 'light'))) return now;
  const onNumbers = now.shown === 'numbers' && s.numbers, onColors = now.shown === 'result' && now.view === 'colors';
  if (name === 'light_on_colors' || (name === 'tones_as_colors' && !onNumbers)) return { ...now, shown: 'result', view: 'colors' };
  if (name === 'light_on_numbers' || name === 'tones_as_colors') return { ...now, shown: 'numbers' };
  const light = name.startsWith('light');
  if (light ? (onColors && s.light_on_colors) || (onNumbers && s.light_on_numbers && name === 'light') : s.tones_as_colors && (onColors || onNumbers)) return now;
  return { ...now, shown: 'shading', shade: light ? 'light' : 'tones' };
}

/** The tones of Analysis as those of the step Shading, only what differs. @param {Settings} s @returns {Settings} */
export function otherTones(s) {
  const pairs = [['tones', 'study_tones'], ['tone_area', 'study_tone_area'], ['tone_from', 'study_tone_from']].filter(([a, b]) => s[a] !== s[b]);
  return Object.fromEntries(pairs.map(([a, b]) => [a, s[b]]));
}

/** The picture of Analysis whose own settings differ, '' if none do. @param {Settings} a @param {Settings} b */
export const studyOfChange = (a, b) => (!same(a.study_hidden, b.study_hidden) ? 'layout' : FIELDS.find((f) => f.study && !same(a[f.name], b[f.name]))?.study || '');

/** The mode in which an undone change can be seen; null: in both, or nothing changed. @param {Settings} a @param {Settings} b */
export function modeOfChange(a, b) {
  const names = Object.keys(DEFAULTS).filter((k) => !same(a[k], b[k])), studies = names.filter((n) => n.startsWith('study_'));
  if (names.length && studies.length === names.length) return 'analysis';
  const shared = new Set(['window', 'marks', ...FIELDS.filter((f) => ['card', 'text', 'subject'].includes(f.step)).map((f) => f.name)]);
  return !studies.length && names.length && !names.some((n) => shared.has(n)) ? 'lineart' : null;
}

/** Settings that say what is on the card; the pictures of the composition depend on them, but not on how the drawing looks. */
const OF_THE_CARD = ['size', 'window', 'upscale', 'overflow', 'text_fill', 'artwork_text', 'find_subject', 'remove_stamps', 'remove_icons', 'marks'];

/**
 * The options that a picture depends on, to tell its versions apart: trying something in the step Shading or in
 * Analysis does not make another drawing. @param {string} kind of the picture @param {Settings} options as sent
 */
export function optionsOf(kind, options) {
  if (kind === 'layout') return Object.fromEntries(Object.entries(options).filter(([k]) => ['window', 'study_names', 'study_hidden'].includes(k)));
  const own = /** @type {Record<string, string[]>} */ ({ study_planes: ['study_plane'], study_shapes: ['study_plane', 'study_shape_'], study_lines: ['study_plane', 'study_line'] })[kind];
  if (own) return Object.fromEntries(Object.entries(options).filter(([k]) => OF_THE_CARD.includes(k) || own.some((start) => k.startsWith(start))));
  const s = { ...DEFAULTS, ...options }, colored = ['colors', 'light', 'numbers'].includes(kind);
  const lit = kind === 'light' || (kind === 'colors' && s.light_on_colors) || (kind === 'numbers' && s.light_on_numbers), toned = colored && s.tones_as_colors;
  /** @type {Record<string, boolean>} */ const used = {
    study_tones: kind === 'study_tones', study_tone_area: kind === 'study_tones', study_tone_from: kind === 'study_tones', tones: kind === 'tones' || toned, tone_area: kind === 'tones' || toned, tone_from: kind === 'tones' || toned, tones_as_colors: colored,
    light: lit, light_base: lit && kind !== 'numbers', light_look: lit && kind !== 'numbers', light_on_colors: kind === 'colors', light_on_numbers: kind === 'numbers',
  };
  return Object.fromEntries(Object.entries(options).filter(([k]) => used[k] ?? !k.startsWith('study_')));
}

/** A value as the undo list shows it. @param {Field} f @param {any} v */
export function valueText(f, v) {
  if (f.kind === 'check') return v ? 'on' : 'off';
  if (f.kind === 'select') return (f.options || []).find(([o]) => o === optionOf(f, v))?.[1] || String(v);
  if (f.last && v === f.last.value) return f.last.text;
  return v === null ? 'automatic' : `${v}${f.unit ? ` ${f.unit}` : ''}`;
}
