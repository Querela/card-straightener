// @ts-check
/* The boxes that the user corrected on the card info page (plan 35). No DOM. Only the corrections are kept, by
 * the key of an entry; what the page shows and saves is the record with them laid over it. Places are shares of the card.
 */
import { borderBox, entries, groupOf, GROUPS, ICONS, PLACES } from './values.js';

/** @typedef {import('./values.js').Box} Box */
/** @typedef {import('./values.js').Entry} Entry */
/** @typedef {Record<string, Box | null>} Edits by `Entry.key`; null: removed, nothing is printed there */
/** @typedef {{x: -1 | 0 | 1, y: -1 | 0 | 1}} Part what is dragged: -1 left or top side, 1 right or bottom side; both 0: the whole box */

const MIN = 0.005; // smallest width and height of a box
const BORDER = { min: 0.002, max: 0.2 }; // width
const SAME = 1e-5; // boxes are rounded to this
const KEPT = 500; // pictures whose corrections the browser keeps

/** @param {number} v @param {number} low @param {number} high */
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
/** @param {Box} b @returns {Box} */
const rounded = (b) => /** @type {Box} */ (b.map((v) => Math.round(v / SAME) / Math.round(1 / SAME)));
/** @param {Box | null | undefined} a @param {Box | null | undefined} b */
export const sameBox = (a, b) => a === b || (!!a && !!b && a.every((v, i) => Math.abs(v - b[i]) < SAME));

// ==========================================================================
// Section: the corrections
// ==========================================================================

/** The recognised places. @param {any} record @param {number} ratio width by height of the picture @returns {Record<string, Box | null>} */
export const originals = (record, ratio) => Object.fromEntries(entries(record, ratio).map((e) => [e.key, e.box]));

/**
 * The corrections with one more. What equals the recognised box is no correction, nor is an added box that is removed again.
 * @param {Edits} edits @param {Record<string, Box | null>} from `originals` @param {string} key @param {Box | null} box @returns {Edits}
 */
export function withEdit(edits, from, key, box) {
  const next = { ...edits };
  delete next[key];
  if (!sameBox(box, from[key] ?? null)) next[key] = box && rounded(box);
  return next;
}

/** @param {Edits} edits @param {string} key @returns {Edits} */
export function without(edits, key) {
  const { [key]: _, ...rest } = edits;
  return rest;
}

/**
 * The record with the corrected places.
 * @param {any} record is not changed @param {Edits} edits
 * @param {boolean} [forList] for the entries of the page: removed boxes stay, and the stamps carry their keys, as the
 *   second one must not become the first when that is removed
 */
export function applyEdits(record, edits, forList = false) {
  const out = { ...record, icons: { ...record.icons }, fields: { ...record.fields } };
  /** @type {Map<string, any>} */
  const stamps = new Map(record.stamps.map((/** @type {any} */ s, /** @type {number} */ i) => [stampKey(i), s]));
  for (const [key, box] of Object.entries(edits)) {
    if (!box && forList) continue;
    const text = key.startsWith('text:') ? key.slice(5) : null;
    if (key === 'layout') out.layout = record.layout ? { ...record.layout, window: box } : box && { kind: 'art window', similarity: null, window: box };
    else if (key === 'border') out.border = box && { ...(record.border || { kind: null, similarity: null, closed: null, color: null }), width: box[0] };
    else if (key.startsWith('stamp')) {
      if (box) stamps.set(key, { name: null, similarity: null, ...stamps.get(key), box }); else stamps.delete(key);
    } else if (text !== null || (!record.icons[key] && record.fields[key])) { // a type or stage that was not recognised has its place among the texts
      if (box) out.fields[text ?? key] = box; else delete out.fields[text ?? key];
    } else out.icons[key] = box && { name: null, similarity: null, ...record.icons[key], box };
  }
  out.stamps = [...stamps].map(([key, s]) => (forList ? { ...s, key } : s));
  return out;
}

/** @param {number} i of the record's stamps */
const stampKey = (i) => (i ? `stamp:${i + 1}` : 'stamp');

/**
 * What the page lists, with the corrections: a removed entry has no box, but its original one.
 * @param {any} record @param {Edits} edits @param {number} ratio @returns {Entry[]}
 */
export function editedEntries(record, edits, ratio) {
  const from = originals(record, ratio);
  return entries(applyEdits(record, edits, true), ratio).map((e) => {
    if (!(e.key in edits)) return e;
    const removed = edits[e.key] === null;
    return { ...e, box: removed ? null : e.box, edited: true, removed, original: from[e.key] ?? null };
  });
}

/** For the saved JSON: `from` null: added by hand, `to` null: removed. @param {Edits} edits @param {Record<string, Box | null>} from */
export const editedOf = (edits, from) => Object.fromEntries(Object.entries(edits).map(([key, to]) => [key, { from: from[key] ?? null, to }]));

// ==========================================================================
// Section: adding a box
// ==========================================================================

/** What the card has no box for, one entry of the menu each. @param {Entry[]} list @returns {{key: string, group: string, label: string}[]} */
export function missing(list) {
  const there = new Set(list.filter((e) => e.box || e.removed).map((e) => e.key));
  const stamps = list.filter((e) => e.id === 'stamp').map((e) => Number(e.key.split(':')[1] || 1));
  const all = [
    { key: 'layout', group: 'card', label: 'Art window' }, { key: 'border', group: 'card', label: 'Border' },
    ...Object.entries(ICONS).map(([key, label]) => ({ key, group: groupOf(key, 'icons'), label })),
    { key: stampKey(Math.max(0, ...stamps)), group: 'icons', label: stamps.length ? 'Another stamp' : 'Stamp' },
    ...Object.entries(PLACES).map(([name, label]) => ({ key: `text:${name}`, group: groupOf(name, 'texts'), label })),
  ];
  return GROUPS.flatMap((g) => all.filter((a) => a.group === g.value && !there.has(a.key)));
}

/** Where a new box starts: in the middle of what is seen. @param {string} key @param {Box} seen part of the card @param {number} ratio @returns {Box} */
export function startBox(key, seen, ratio) {
  if (key === 'border') return borderBox(0.04, ratio);
  if (key === 'bar') return [0.03, 0.025, 0.97, 0.075]; // always at the top
  if (key === 'kind') return [0.7, 0.17, 0.93, 0.205]; // right of the name
  const wide = ['layout', 'rule', 'text:rule', 'text:attacks', 'text:text', 'text:lore'].includes(key);
  const small = key === 'rarity', w = wide ? 0.8 : key.startsWith('text:') ? 0.3 : small ? 0.05 : 0.12, h = key === 'layout' ? 0.4 : wide ? 0.15 : small ? 0.035 : 0.05;
  const x = clamp((seen[0] + seen[2] - w) / 2, 0, 1 - w), y = clamp((seen[1] + seen[3] - h) / 2, 0, 1 - h);
  return rounded([x, y, x + w, y + h]);
}

// ==========================================================================
// Section: dragging
// ==========================================================================

/**
 * One direction of a box after a drag, inside the card.
 * @param {number} low @param {number} high @param {-1 | 0 | 1} side @param {number} d @param {boolean} mirror @returns {[number, number]}
 */
function axis(low, high, side, d, mirror) {
  const least = Math.min(MIN, high - low), start = Math.min(0, low), end = Math.max(1, high); // never moves by itself
  if (!side) {
    const by = clamp(d, start - low, end - high);
    return [low + by, high + by];
  }
  if (mirror) { // both sides stop together, so that the middle stays
    const by = clamp(side * d, (least - (high - low)) / 2, Math.min(low - start, end - high));
    return [low - by, high + by];
  }
  return side < 0 ? [clamp(low + d, start, high - least), high] : [low, clamp(high + d, low + least, end)];
}

/**
 * A box after a drag.
 * @param {Box} box at the start of the drag @param {Part} part @param {number} dx @param {number} dy the whole distance, as shares of the card
 * @param {number} ratio width by height of the picture @param {{lock?: boolean, mirror?: boolean, border?: boolean}} how
 *   lock (Shift): only in the direction that is further; mirror (Ctrl): the opposite side moves as well; border: one width all around
 * @returns {Box}
 */
export function dragBox(box, part, dx, dy, ratio, { lock = false, mirror = false, border = false } = {}) {
  const sideways = Math.abs(dx) >= Math.abs(dy) / ratio; // further in px
  if (border) {
    const inX = -part.x * dx, inY = -part.y * dy / ratio; // how much wider each side makes it
    const by = part.x && part.y ? (sideways ? inX : inY) : part.x ? inX : inY;
    return rounded(borderBox(clamp(box[0] + by, BORDER.min, BORDER.max), ratio));
  }
  if (lock && !part.x === !part.y) { if (sideways) dy = 0; else dx = 0; } // a side has only one direction anyway
  const [x0, x1] = part.x || !part.y ? axis(box[0], box[2], part.x, dx, mirror) : [box[0], box[2]];
  const [y0, y1] = part.y || !part.x ? axis(box[1], box[3], part.y, dy, mirror) : [box[1], box[3]];
  return rounded([x0, y0, x1, y1]);
}

// ==========================================================================
// Section: kept for the next visit
// ==========================================================================

/** The corrections of all pictures, by hash, the newest last. @param {any} store @param {string} sha @param {Edits} edits */
export function keepEdits(store, sha, edits) {
  const { [sha]: _, ...others } = store && typeof store === 'object' ? store : {};
  return Object.fromEntries([...Object.entries(others), ...(Object.keys(edits).length ? [[sha, edits]] : [])].slice(-KEPT));
}

/** Stored corrections, as far as they are usable and still differ from what is recognised. @param {any} stored @param {Record<string, Box | null>} from @returns {Edits} */
export function usableEdits(stored, from) {
  /** @type {Edits} */ let out = {};
  if (!stored || typeof stored !== 'object') return out;
  for (const [key, box] of Object.entries(stored)) {
    const known = key in from || key in ICONS || /^stamp:\d+$|^text:/.test(key) || key === 'stamp';
    const fine = box === null || (Array.isArray(box) && box.length === 4 && box.every(Number.isFinite) && box[2] > box[0] && box[3] > box[1]);
    if (known && fine) out = withEdit(out, from, key, /** @type {Box | null} */ (box));
  }
  return out;
}

/** The corrections of a saved JSON: those of *Save: Values*, or a record of the test data. @param {any} record @param {Record<string, Box | null>} from @returns {Edits} */
export function savedEdits(record, from) {
  if (!record?.edited || typeof record.edited !== 'object') return record?.boxes ? keptEdits(record, from) : {};
  return usableEdits(Object.fromEntries(Object.entries(record.edited).map(([key, e]) => [key, e?.to])), from);
}

/**
 * The corrections that lead to boxes which were kept as test data: all of them are right. What is recognised now but was not
 * then (`recognised`) is left as it is, as nobody has judged it.
 * @param {any} kept a record of `data/info-boxes.jsonl`, or null @param {Record<string, Box | null>} from @returns {Edits}
 */
export function keptEdits(kept, from) {
  const boxes = kept?.boxes || {}, removed = Object.keys(kept?.recognised || {}).filter((key) => !(key in boxes) && key in from);
  return usableEdits({ ...boxes, ...Object.fromEntries(removed.map((key) => [key, null])) }, from);
}
