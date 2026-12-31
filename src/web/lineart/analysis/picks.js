// @ts-check
/* The picked colours as data: the sampled area, reading them from a saved record, and what is saved. No DOM (tested in Node). */
import { alike, closest, hexOf, hslOf, lab, nameOf, rgbOf, SPECK } from '../../lib/color-stats.js';
import { STUDIES } from './studies.js';

/** @typedef {import('../../lib/color-stats.js').Triple} Triple @typedef {import('../../lib/color-stats.js').Pen} Pen */
/**
 * @typedef {object} Pick
 * @property {number} x @property {number} y the place, as shares of the card
 * @property {number} d diameter of the sampled area in px of the card
 * @property {string} of '': the colour of the card; else the study whose picture it is from
 * @property {Triple} rgb @property {{rgb: Triple, share: number}[] | null} parts see `sample` in ../../lib/color-stats.js
 */

export const MOST = 99; // picked colours
export const AREAS = { max: 30, start: 16 }; // positions of the slider of the sampled area
/** The sampled area of a position: from 1 px to a quarter of the card's width, in steps that grow; always odd, so that it has a middle. @param {number} position @param {number} width of the card in px */
export const areaPx = (position, width) => 2 * Math.round((Math.max(1, width / 4) ** (position / AREAS.max) - 1) / 2) + 1;
/** The position that comes closest to an area. @param {number} d @param {number} width */
export const areaPosition = (d, width) => Math.max(0, Math.min(AREAS.max, Math.round(AREAS.max * Math.log(Math.max(1, d)) / Math.log(Math.max(2, width / 4)))));

export const SPECKS = { max: 40, start: 10 }; // positions of the slider Smallest area
/** Smallest area as a share of the card; the start is the default. @param {number} position */
export const speckShare = (position) => SPECK * (position / SPECKS.start) ** 2;

const share = (/** @type {any} */ v) => typeof v === 'number' && v >= 0 && v <= 1;
/** The picked colours in the view of a saved record; what is not valid is dropped. Colours of the card are sampled again by the page. @param {any} view @returns {Pick[]} */
export function readPicks(view) {
  if (!Array.isArray(view?.picks)) return [];
  return view.picks.filter((/** @type {any} */ p) => p && share(p.x) && share(p.y) && typeof p.d === 'number' && p.d >= 1 && p.d < 1e4 && /^#[0-9a-f]{6}$/.test(p.hex))
    .slice(0, MOST).map((/** @type {any} */ p) => ({ x: p.x, y: p.y, d: Math.round(p.d), of: STUDIES.some((s) => s.id === p.of && s.thumb) ? p.of : '', rgb: rgbOf(p.hex), parts: null }));
}
/** Them for the view of a record. @param {Pick[]} picks */
export const viewOfPicks = (picks) => picks.map((p) => ({ x: Math.round(p.x * 1e5) / 1e5, y: Math.round(p.y * 1e5) / 1e5, d: p.d, hex: hexOf(p.rgb), ...(p.of ? { of: p.of } : {}) }));

/** "R12 Scarlet", or only the name of a named colour. @param {Pen} p */
export const penText = (p) => [p.code, p.name].filter(Boolean).join(' ');

/** The picked colours in words and numbers, for people and other programs. @param {Pick[]} picks @param {{name: string, pens: Pen[]} | null} compare @param {[number, number]} size of the card */
export const colorsForFile = (picks, compare, size) => picks.map((p, i) => {
  const [best] = compare && compare.pens.length ? closest(compare.pens, p.rgb, 1) : [], [h, s, l] = hslOf(p.rgb);
  return {
    number: i + 1, hex: hexOf(p.rgb), name: nameOf(p.rgb), rgb: p.rgb, hsl: [h, s, l], lightness: Math.round(lab(...p.rgb)[0]), at: [Math.floor(p.x * size[0]), Math.floor(p.y * size[1])], area: p.d,
    ...(p.of ? { of: p.of } : {}), ...(p.parts ? { mixed: p.parts.map((q) => ({ hex: hexOf(q.rgb), share: Math.round(q.share * 1000) / 1000 })) } : {}),
    ...(best && compare ? { closest: { from: compare.name, code: best.code, ...(best.name ? { name: best.name } : {}), hex: `#${best.hex}`, match: alike(best.difference) } } : {}),
  };
});
