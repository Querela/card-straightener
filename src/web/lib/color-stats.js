// @ts-check
/* Colours of a picture: conversions, how different two colours are, the average of a circle, histograms and main
 * colours, and which pixels have a colour, without fringes and specks. No DOM: pictures come as RGBA pixels.
 * How it works, with the reasons for the numbers: docs/lineart-methods.md.
 */
import { COLOR_NAMES } from './color-names.js';

/** @typedef {[number, number, number]} Triple */
/** @typedef {{data: Uint8ClampedArray, width: number, height: number}} Pixels RGBA, as ImageData */
/** @typedef {[number, number, number, number]} Box x0, y0, x1, y1 as shares of the picture */

// ==========================================================================
// Section: colours
// ==========================================================================

/** Amount of light, 0 to 1, of a value 0 to 255. */
const LINEAR = Float64Array.from({ length: 256 }, (_, v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
/** Back from light to 0 to 255. @param {number} v */
const toByte = (v) => Math.round(255 * Math.min(1, v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055));

const root = (/** @type {number} */ t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
/** L 0 to 100, a, b; the same numbers as OpenCV's. @param {number} r @param {number} g @param {number} b @returns {Triple} */
export function lab(r, g, b) {
  const R = LINEAR[r], G = LINEAR[g], B = LINEAR[b];
  const x = root((0.412453 * R + 0.35758 * G + 0.180423 * B) / 0.950456), y = root(0.212671 * R + 0.71516 * G + 0.072169 * B), z = root((0.019334 * R + 0.119193 * G + 0.950227 * B) / 1.088754);
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)];
}

/** @param {Triple} rgb "#rrggbb" */
export const hexOf = (rgb) => `#${rgb.map((v) => v.toString(16).padStart(2, '0')).join('')}`;
/** @param {string} hex with or without # @returns {Triple} */
export const rgbOf = (hex) => { const n = parseInt(hex.replace('#', ''), 16); return [n >> 16, (n >> 8) & 255, n & 255]; };

/** Hue 0 to 359, saturation and lightness 0 to 100. @param {Triple} rgb @returns {Triple} */
export function hslOf([r, g, b]) {
  const most = Math.max(r, g, b) / 255, least = Math.min(r, g, b) / 255, d = most - least, l = (most + least) / 2;
  const h = !d ? 0 : most === r / 255 ? ((g - b) / 255 / d + 6) % 6 : most === g / 255 ? (b - r) / 255 / d + 2 : (r - g) / 255 / d + 4;
  return [Math.round(h * 60) % 360, Math.round(100 * (d ? d / (1 - Math.abs(2 * l - 1)) : 0)), Math.round(100 * l)];
}

/** Plain distance in Lab: quick, good enough to sort pixels. @param {ArrayLike<number>} p @param {ArrayLike<number>} q */
const apart = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);

const DEGREE = Math.PI / 180;
const greyness = (/** @type {number} */ c) => Math.sqrt(c ** 7 / (c ** 7 + 25 ** 7));
/**
 * How different two Lab colours look (CIEDE2000): about 1 is just visible, from about 10 on they no longer pass for the
 * same. The same steps as `difference` in lineart/pens.py, which explains them. @param {Triple} p @param {Triple} q
 */
export function difference(p, q) {
  const stretch = 1.5 - 0.5 * greyness((Math.hypot(p[1], p[2]) + Math.hypot(q[1], q[2])) / 2);
  const c1 = Math.hypot(p[1] * stretch, p[2]), c2 = Math.hypot(q[1] * stretch, q[2]), grey = c1 * c2 === 0;
  const hue = (/** @type {Triple} */ c) => (Math.atan2(c[2], c[1] * stretch) / DEGREE + 360) % 360, h1 = hue(p), h2 = hue(q);
  const turn = grey ? 0 : h2 - h1 > 180 ? h2 - h1 - 360 : h2 - h1 < -180 ? h2 - h1 + 360 : h2 - h1;
  const l = (p[0] + q[0]) / 2, c = (c1 + c2) / 2, h = grey ? h1 + h2 : Math.abs(h1 - h2) <= 180 ? (h1 + h2) / 2 : ((h1 + h2 + 360) / 2) % 360;
  const cos = (/** @type {number} */ d) => Math.cos(d * DEGREE);
  const t = 1 - 0.17 * cos(h - 30) + 0.24 * cos(2 * h) + 0.32 * cos(3 * h + 6) - 0.2 * cos(4 * h - 63);
  const dl = (q[0] - p[0]) / (1 + 0.015 * (l - 50) ** 2 / Math.sqrt(20 + (l - 50) ** 2)), dc = (c2 - c1) / (1 + 0.045 * c);
  const dh = 2 * Math.sqrt(c1 * c2) * Math.sin(turn / 2 * DEGREE) / (1 + 0.015 * c * t);
  const blue = -2 * greyness(c) * Math.sin(60 * Math.exp(-(((h - 275) / 25) ** 2)) * DEGREE);
  return Math.sqrt(Math.max(0, dl * dl + dc * dc + dh * dh + blue * dc * dh));
}

/** In per cent: 100 the same, 55 the limit from which the legend calls a pen a poor match, 0 a difference of 20 and more. @param {number} d */
export const alike = (d) => Math.max(0, Math.round(100 - 5 * d));
/** From this difference on a colour does not pass for the other one; as POOR in lineart/numbers.py. */
export const POOR = 9;

/** @typedef {{code: string, hex: string, name?: string}} Pen */
/** @type {WeakMap<Pen[], Triple[]>} */ const labs = new WeakMap();
/** The n colours of a list that look most alike. @param {Pen[]} list @param {Triple} rgb @param {number} n @returns {(Pen & {difference: number})[]} */
export function closest(list, rgb, n) {
  const known = labs.get(list) || list.map((p) => lab(...rgbOf(p.hex))), at = lab(...rgb);
  labs.set(list, known);
  return list.map((p, i) => ({ ...p, difference: difference(at, known[i]) })).sort((a, b) => a.difference - b.difference).slice(0, n);
}

/** The colour names as a list of pens. @type {Pen[]} */
export const NAMED = Object.entries(COLOR_NAMES).map(([code, hex]) => ({ code, hex }));
const NAMED_LAB = NAMED.map((p) => lab(...rgbOf(p.hex)));
/** An everyday name, chosen as for the legend of colour by numbers. @param {Triple} rgb */
export function nameOf(rgb) {
  const at = lab(...rgb), d = NAMED_LAB.map((c) => apart(c, at));
  return NAMED[d.indexOf(Math.min(...d))].code;
}

// ==========================================================================
// Section: sample — the colour of a circle
// ==========================================================================

const MIXED = 28; // Lab distance between the two halves of a circle from which their average misleads
const PART = 0.15; // smallest share of the smaller half for that

/** @typedef {{rgb: Triple, parts: {rgb: Triple, share: number}[] | null}} Sample parts: its two colours, if they are clearly different */

/**
 * The average of a circle, mixed as light; null if everything in it is clear.
 * Flow:
 *   1. Collect the pixels of the circle; partly clear ones count by their share.
 *   2. Mix them as amounts of light: the numbers of the file are not proportional to it, and would make print dots too dark.
 *   3. Divide them into two groups by colour (k-means in Lab), to see whether the average is a colour that is there.
 * @param {Pixels} px @param {number} x @param {number} y the middle, in px @param {number} d diameter in px; 1: one pixel @returns {Sample | null}
 */
export function sample({ data, width, height }, x, y, d) {
  // 1. The pixels.
  const r = d / 2, cx = Math.max(0, Math.min(width - 1, Math.floor(x))), cy = Math.max(0, Math.min(height - 1, Math.floor(y))), reach = d <= 1 ? 0 : Math.floor(r);
  /** @type {{rgb: Triple, weight: number}[]} */ const points = [];
  for (let j = Math.max(0, cy - reach); j <= Math.min(height - 1, cy + reach); j++) {
    for (let i = Math.max(0, cx - reach); i <= Math.min(width - 1, cx + reach); i++) {
      const k = 4 * (j * width + i);
      if (data[k + 3] && (i - cx) ** 2 + (j - cy) ** 2 <= r * r) points.push({ rgb: [data[k], data[k + 1], data[k + 2]], weight: data[k + 3] / 255 });
    }
  }
  if (!points.length) return null;

  // 2. The average.
  /** @param {{rgb: Triple, weight: number}[]} list */
  const mix = (list) => {
    const sum = [0, 0, 0, 0];
    for (const p of list) { sum[3] += p.weight; for (let c = 0; c < 3; c++) sum[c] += p.weight * LINEAR[p.rgb[c]]; }
    return { rgb: /** @type {Triple} */ ([0, 1, 2].map((c) => toByte(sum[c] / sum[3]))), weight: sum[3] };
  };
  const all = mix(points);
  if (points.length <= 8) return { rgb: all.rgb, parts: null };

  // 3. Two groups.
  const colors = points.map((p) => lab(...p.rgb));
  const from = colors.reduce((m, c) => (apart(c, colors[0]) > apart(m, colors[0]) ? c : m), colors[0]);
  /** @type {Triple[]} */ let middle = [colors[0], from];
  /** @type {number[][]} */ let groups = [];
  for (let round = 0; round < 6; round++) {
    groups = [[], []];
    colors.forEach((c, i) => groups[apart(c, middle[0]) <= apart(c, middle[1]) ? 0 : 1].push(i));
    if (!groups[0].length || !groups[1].length) return { rgb: all.rgb, parts: null };
    middle = groups.map((g) => /** @type {Triple} */ ([0, 1, 2].map((e) => g.reduce((s, i) => s + colors[i][e], 0) / g.length)));
  }
  const parts = groups.map((g) => mix(g.map((i) => points[i]))).map((p) => ({ rgb: p.rgb, share: p.weight / all.weight })).sort((a, b) => b.share - a.share);
  return { rgb: all.rgb, parts: apart(middle[0], middle[1]) > MIXED && parts[1].share > PART ? parts : null };
}

// ==========================================================================
// Section: statistics
// ==========================================================================

const BITS = 7; // per channel: colours that differ by one step of 255 count as one; keeps large scans quick
const SHIFT = 8 - BITS;
/** The number of the colour of a pixel. @param {Uint8ClampedArray} data @param {number} k where it starts */
const keyAt = (data, k) => ((data[k] >> SHIFT) << (2 * BITS)) | ((data[k + 1] >> SHIFT) << BITS) | (data[k + 2] >> SHIFT);

/**
 * The different colours of a part of a picture, counted once, so that everything after it takes the same time for small and large scans.
 * @typedef {object} Palette
 * @property {Int32Array} keys their numbers @property {Uint8Array} rgb three values each: a colour that occurs, so that a flat colour keeps its exact value @property {Float64Array} counts pixels; partly clear ones count by their share
 * @property {Float32Array} lab three values each @property {number} total sum of counts
 * @property {{clear: number, partly: number}} transparency shares of the pixels
 * @property {[number, number, number, number]} area x0, y0, x1, y1 in px
 */

/** @param {Pixels} px @param {Box} [box] @returns {Palette} */
export function countColors({ data, width, height }, box = [0, 0, 1, 1]) {
  const [x0, y0, x1, y1] = [box[0] * width, box[1] * height, box[2] * width, box[3] * height].map(Math.round);
  const count = new Float64Array(1 << (3 * BITS)), first = new Int32Array(1 << (3 * BITS)); // first: where the colour was seen first
  let clear = 0, partly = 0;
  for (let j = y0; j < y1; j++) {
    for (let k = 4 * (j * width + x0), end = 4 * (j * width + x1); k < end; k += 4) {
      const alpha = data[k + 3];
      if (alpha < 255) { if (alpha) partly++; else { clear++; continue; } }
      const key = keyAt(data, k);
      if (!count[key]) first[key] = k;
      count[key] += alpha / 255;
    }
  }
  const keys = Int32Array.from((function* () { for (let i = 0; i < count.length; i++) if (count[i]) yield i; })());
  const counts = Float64Array.from(keys, (k) => count[k]), rgb = new Uint8Array(3 * keys.length), colors = new Float32Array(3 * keys.length), pixels = (x1 - x0) * (y1 - y0) || 1;
  keys.forEach((k, i) => {
    const at = first[k], [r, g, b] = [data[at], data[at + 1], data[at + 2]];
    rgb.set([r, g, b], 3 * i);
    colors.set(lab(r, g, b), 3 * i);
  });
  return { keys, rgb, counts, lab: colors, total: counts.reduce((a, b) => a + b, 0), transparency: { clear: clear / pixels, partly: partly / pixels }, area: [x0, y0, x1, y1] };
}

const GREY = 10; // chroma below which a colour has no hue worth naming
export const STEPS = { lightness: 50, channel: 64, hue: 24 }; // of the diagrams

/**
 * What the diagrams show; all values are shares of the pixels.
 * @typedef {{lightness: number[], channels: number[][], hues: number[], grey: number, dark: number, middle: number, light: number}} Histograms
 *   dark, middle, light: thirds of the lightness
 */
/** @param {Palette} colors @returns {Histograms} */
export function histograms({ keys, rgb: all, counts, lab: at, total }) {
  const lightness = Array(STEPS.lightness).fill(0), channels = [0, 1, 2].map(() => Array(STEPS.channel).fill(0)), hues = Array(STEPS.hue).fill(0), thirds = [0, 0, 0];
  let grey = 0;
  keys.forEach((_, i) => {
    const share = counts[i] / total, rgb = /** @type {Triple} */ ([all[3 * i], all[3 * i + 1], all[3 * i + 2]]), L = at[3 * i];
    lightness[Math.max(0, Math.min(STEPS.lightness - 1, Math.floor(L * STEPS.lightness / 100)))] += share;
    thirds[Math.max(0, Math.min(2, Math.floor(L * 3 / 100)))] += share;
    rgb.forEach((v, c) => { channels[c][Math.floor(v * STEPS.channel / 256)] += share; });
    if (Math.hypot(at[3 * i + 1], at[3 * i + 2]) < GREY) grey += share; else hues[Math.floor(hslOf(rgb)[0] * STEPS.hue / 360)] += share;
  });
  return { lightness, channels, hues, grey, dark: thirds[0], middle: thirds[1], light: thirds[2] };
}

const RARE = 0.001; // share of the pixels that a colour needs to be a first guess
const SAME = 4; // Lab distance below which two main colours are one

/** @typedef {{list: {rgb: Triple, share: number}[], of: Uint8Array}} MainColors largest first; of: the main colour of each entry of the counted colours */

/**
 * The main colours, at most `most`; every pixel belongs to the one that is closest.
 * Flow:
 *   1. Put similar colours into groups (5 bits a channel): there are few, so the search is quick also for photos.
 *   2. First guesses as far apart as possible, so that a small striking colour has a chance, but not colours of a few pixels.
 *   3. Move each to the middle of its colours, and repeat (k-means in Lab). Join those that look the same.
 *   4. Assign every counted colour; the shares are sums of just that, so the list and the pixels on the card agree.
 * @param {Palette} colors @param {number} [most] @returns {MainColors}
 */
export function mainColors({ keys, rgb, counts, lab: at, total }, most = 8) {
  const n = keys.length;
  if (!n) return { list: [], of: new Uint8Array(0) };

  // 1. Groups: the sums of L, a, b and of the pixels, then their middles.
  /** @type {Map<number, number[]>} */ const sums = new Map();
  for (let i = 0; i < n; i++) {
    const key = ((rgb[3 * i] >> 3) << 10) | ((rgb[3 * i + 1] >> 3) << 5) | (rgb[3 * i + 2] >> 3), s = sums.get(key) || [0, 0, 0, 0];
    for (let e = 0; e < 3; e++) s[e] += counts[i] * at[3 * i + e];
    s[3] += counts[i];
    sums.set(key, s);
  }
  const groups = [...sums.values()].sort((a, b) => b[3] - a[3]).map((s) => [s[0] / s[3], s[1] / s[3], s[2] / s[3], s[3]]);

  // 2. Guesses.
  const guesses = groups.filter((g, i) => !i || g[3] >= RARE * total), far = guesses.map((g) => apart(g, guesses[0]));
  let middles = [guesses[0]];
  while (middles.length < most) {
    const top = Math.max(...far), next = guesses[far.indexOf(top)];
    if (top < SAME) break;
    middles.push(next);
    guesses.forEach((g, i) => { far[i] = Math.min(far[i], apart(g, next)); });
  }

  // 3. k-means.
  const nearest = (/** @type {number} */ l, /** @type {number} */ a, /** @type {number} */ b) => {
    let best = Infinity, found = 0;
    for (let m = 0; m < middles.length; m++) {
      const d = (l - middles[m][0]) ** 2 + (a - middles[m][1]) ** 2 + (b - middles[m][2]) ** 2;
      if (d < best) { best = d; found = m; }
    }
    return found;
  };
  for (let round = 0; round < 10; round++) {
    const s = middles.map(() => [0, 0, 0, 0]);
    for (const g of groups) { const to = s[nearest(g[0], g[1], g[2])]; for (let e = 0; e < 3; e++) to[e] += g[3] * g[e]; to[3] += g[3]; }
    middles = s.filter((m) => m[3]).map((m) => [m[0] / m[3], m[1] / m[3], m[2] / m[3]]);
  }
  middles = middles.filter((m, i) => !middles.slice(0, i).some((o) => apart(o, m) < SAME));

  // 4. Every colour. The shown colour is mixed as light, as the pipette does it.
  const of = new Uint8Array(n), light = middles.map(() => [0, 0, 0, 0]);
  for (let i = 0; i < n; i++) {
    of[i] = nearest(at[3 * i], at[3 * i + 1], at[3 * i + 2]);
    const to = light[of[i]];
    for (let e = 0; e < 3; e++) to[e] += counts[i] * LINEAR[rgb[3 * i + e]];
    to[3] += counts[i];
  }
  const order = light.map((_, i) => i).filter((i) => light[i][3]).sort((a, b) => light[b][3] - light[a][3]), place = light.map((_, i) => order.indexOf(i));
  return { list: order.map((i) => ({ rgb: /** @type {Triple} */ ([0, 1, 2].map((e) => toByte(light[i][e] / light[i][3]))), share: light[i][3] / total })), of: of.map((i) => place[i]) };
}

/** The main colour that looks most like a colour. @param {MainColors} main @param {Triple} rgb @returns {{index: number, difference: number} | null} */
export function closestMain({ list }, rgb) {
  const d = list.map((m) => difference(lab(...m.rgb), lab(...rgb))), least = Math.min(...d);
  return d.length ? { index: d.indexOf(least), difference: least } : null;
}

// ==========================================================================
// Section: where — the pixels of a colour, without fringes and specks
// ==========================================================================

/** Which of the counted colours look like this one. @param {Palette} colors @param {Triple} rgb @returns {(tolerance: number) => Uint8Array} the differences are computed once, so the tolerance can move */
export function similar({ keys, lab: at }, rgb) {
  const to = lab(...rgb), d = Float32Array.from(keys, (_, i) => difference([at[3 * i], at[3 * i + 1], at[3 * i + 2]], to));
  return (tolerance) => Uint8Array.from(d, (v) => Number(v <= tolerance));
}

/**
 * The pixels of the chosen colours. @param {Pixels} px @param {Palette} colors of that picture @param {Uint8Array} chosen 1 for each of its colours that counts
 * @returns {Uint8Array} 1 per pixel
 */
export function pixelsOf({ data, width, height }, { keys, area: [x0, y0, x1, y1] }, chosen) {
  const table = new Uint8Array(1 << (3 * BITS)), out = new Uint8Array(width * height);
  keys.forEach((k, i) => { table[k] = chosen[i]; });
  for (let j = y0; j < y1; j++) for (let e = j * width + x0, end = j * width + x1; e < end; e++) if (data[4 * e + 3]) out[e] = table[keyAt(data, 4 * e)];
  return out;
}

/** What the limits below were chosen on: the small official scans. */
const SMALL = 245; // px wide
const THIN = 2; // px at that width
export const SPECK = 0.00014; // share of the picture: 12 px on a small scan

/**
 * The limits for fringes and specks, so that they mean the same on every scan. The area grows with the picture. The thickness grows only with the
 * square root of the width, as smoothed edges are 1 to 2 px wide at any resolution, but wider on enlarged and blurry scans.
 * @param {number} width @param {number} height of the picture in px @param {number} [speck] share of the picture @returns {{thick: number, least: number}} px, and pixels
 */
export const fringeLimits = (width, height, speck = SPECK) => ({ thick: Math.max(THIN, Math.round(THIN * Math.sqrt(width / SMALL))), least: Math.max(1, Math.round(speck * width * height)) });

/**
 * Take fringes and specks out of a mask.
 * Flow:
 *   1. Keep what fits a square of `thick` px: lines that are thinner go, also where they hang on a larger piece.
 *   2. Grow back by `thick` - 1 px, only onto what was there, so that corners and round edges return.
 *   3. Drop connected pieces of fewer than `least` pixels.
 * @param {Uint8Array} mask 1: chosen @param {number} width @param {number} height @param {{thick: number, least: number}} limits @returns {Uint8Array}
 */
export function withoutFringes(mask, width, height, { thick, least }) {
  const n = width * height;

  /** 1 where at least one (`all`: each) of the pixels from `before` in front to `after` behind is 1, in one direction. @param {Uint8Array} from @param {number} step 1: along a row; width: along a column @param {number} before @param {number} after @param {boolean} all */
  const slide = (from, step, before, after, all) => {
    const out = new Uint8Array(n), lines = step === 1 ? height : width, length = step === 1 ? width : height, next = step === 1 ? width : 1;
    for (let l = 0; l < lines; l++) {
      let sum = 0;
      const start = l * next;
      for (let i = -after; i < length; i++) { // from where the window, which ends at i + after, reaches the first pixel
        const add = i + after, drop = i - before - 1;
        if (add >= 0 && add < length) sum += from[start + add * step];
        if (drop >= 0) sum -= from[start + drop * step];
        if (i >= 0) out[start + i * step] = Number(all ? sum === before + after + 1 : sum > 0);
      }
    }
    return out;
  };

  // 1. Squares: their first corner, then all of their pixels.
  const t = thick - 1;
  const corner = slide(slide(mask, 1, 0, t, true), width, 0, t, true), core = slide(slide(corner, 1, t, 0, false), width, t, 0, false);

  // 2. Back to the edge.
  const grown = slide(slide(core, 1, t, t, false), width, t, t, false);
  for (let e = 0; e < n; e++) grown[e] &= mask[e];

  // 3. Pieces.
  const out = new Uint8Array(n), piece = new Int32Array(n);
  for (let s = 0; s < n; s++) {
    if (grown[s] !== 1) continue;
    let size = 1;
    piece[0] = s;
    grown[s] = 2;
    for (let q = 0; q < size; q++) {
      const e = piece[q], x = e % width;
      for (const to of [x ? e - 1 : -1, x < width - 1 ? e + 1 : -1, e - width, e + width]) if (to >= 0 && to < n && grown[to] === 1) { grown[to] = 2; piece[size++] = to; }
    }
    if (size >= least) for (let q = 0; q < size; q++) out[piece[q]] = 1;
  }
  return out;
}

/** The share of the counted pixels that a mask covers. @param {Pixels} px @param {Palette} colors @param {Uint8Array} mask */
export function shareOf({ data }, { total }, mask) {
  let sum = 0;
  for (let e = 0; e < mask.length; e++) if (mask[e]) sum += data[4 * e + 3];
  return total ? sum / 255 / total : 0;
}
