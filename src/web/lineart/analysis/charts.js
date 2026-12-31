// @ts-check
/* The diagrams of the tab Statistics as SVG text, without DOM (tested in Node). Every value has a `data-tip`, which colors.js shows under the pointer. */
import { hslOf, lab, STEPS } from '../../lib/color-stats.js';

/** @typedef {import('../../lib/color-stats.js').Triple} Triple */
/** @typedef {{chosen: Triple | null, others: Triple[]}} Marks the chosen colour is marked strongly, the other picked ones faintly */

const W = 300, H = 84; // of a diagram, in units of the SVG
/** Red and green differ in lightness and in the line, too, not only in the hue, which not everybody can tell apart. */
export const CHANNELS = [{ name: 'red', color: '#e04545', dash: '' }, { name: 'green', color: '#9be893', dash: '6 2.5' }, { name: 'blue', color: '#4a86f0', dash: '1.5 2.5' }];

/** "8.2 %" below ten, "23 %" above; the same everywhere, so that numbers can be compared. @param {number} v a share */
export const percent = (v) => `${v < 0.0995 ? (100 * v).toFixed(1) : Math.round(100 * v)} %`;
const f = (/** @type {number} */ v) => Number(v.toFixed(2));

/** The highest bar that sets the scale: without the few that stand far out, such as the black of a border; those are cut off. @param {number[]} values @param {number} skip */
const scaleOf = (values, skip) => [...values].sort((a, b) => b - a)[skip] || Math.max(...values) || 1;

/** Pixels per lightness, with the shares of dark, middle and light. @param {import('../../lib/color-stats.js').Histograms} h @param {Marks} marks */
export function brightnessChart(h, { chosen, others }) {
  const n = STEPS.lightness, wide = W / n, top = scaleOf(h.lightness, 1), x = (/** @type {Triple} */ c) => f(lab(...c)[0] * W / 100);
  const bars = h.lightness.map((v, i) => `<g data-tip="Lightness ${i * 100 / n} to ${(i + 1) * 100 / n}: ${percent(v)}"><rect class="chart__hit" x="${f(i * wide)}" y="0" width="${f(wide)}" height="${H}"/>`
    + `<rect class="chart__bar" x="${f(i * wide + 0.5)}" y="${f(H - Math.min(H, H * v / top))}" width="${f(wide - 1)}" height="${f(Math.min(H, H * v / top))}"/></g>`).join('');
  return `<svg class="chart" viewBox="0 0 ${W} ${H + 28}" role="img" aria-label="Brightness: dark ${percent(h.dark)}, middle ${percent(h.middle)}, light ${percent(h.light)}">${bars}
    ${[1, 2].map((t) => `<path class="chart__border" d="M${W * t / 3} 0V${H}"/>`).join('')}
    ${others.map((c) => `<path class="chart__mark chart__mark--other" d="M${x(c)} ${H - 14}V${H}"/>`).join('')}${chosen ? `<path class="chart__mark" d="M${x(chosen)} 0V${H}"/>` : ''}
    <defs><linearGradient id="chart-greys"><stop stop-color="#000"/><stop offset="1" stop-color="#fff"/></linearGradient></defs><rect y="${H + 3}" width="${W}" height="6" rx="2" fill="url(#chart-greys)"/>
    ${[['dark', h.dark], ['middle', h.middle], ['light', h.light]].map(([name, v], i) => `<text x="${W * (2 * i + 1) / 6}" y="${H + 24}">${name} <tspan class="chart__value">${percent(Number(v))}</tspan></text>`).join('')}</svg>`;
}

/** Pixels per value of each channel. @param {import('../../lib/color-stats.js').Histograms} h @param {Marks} marks */
export function channelsChart(h, { chosen }) {
  const n = STEPS.channel, wide = W / n, top = Math.max(...h.channels.map((c) => scaleOf(c, 2)));
  const curve = (/** @type {number[]} */ c) => `M${c.map((v, i) => `${f((i + 0.5) * wide)} ${f(H - Math.min(H, H * v / top))}`).join('L')}`;
  const hits = h.channels[0].map((_, i) => `<g data-tip="Value ${i * 256 / n} to ${(i + 1) * 256 / n - 1}: ${CHANNELS.map((c, k) => `${c.name} ${percent(h.channels[k][i])}`).join(', ')}"><rect class="chart__hit" x="${f(i * wide)}" y="-2" width="${f(wide)}" height="${H + 12}"/><path class="chart__slice" d="M${f((i + 0.5) * wide)} -2V${H}"/></g>`).join('');
  return `<svg class="chart" viewBox="0 -2 ${W} ${H + 12}" role="img" aria-label="How often each value of red, green and blue occurs"><path class="chart__axis" d="M0 ${H}H${W}"/>
    ${CHANNELS.map((c, k) => `<path class="chart__curve" d="${curve(h.channels[k])}" stroke="${c.color}" stroke-dasharray="${c.dash}"/>`).join('')}
    ${chosen ? CHANNELS.map((c, k) => `<path d="M${f(chosen[k] * W / 255)} ${H - 6}V${H + 8}" stroke="${c.color}" stroke-width="3"/>`).join('') : ''}${hits}</svg>
    <p class="chart-legend">${CHANNELS.map((c) => `<span><svg width="22" height="8" aria-hidden="true"><path class="chart__curve" d="M1 4H21" stroke="${c.color}" stroke-dasharray="${c.dash}"/></svg>${c.name}</span>`).join('')}<span>left: none, right: full</span></p>`;
}

/** Pixels per hue as a ring, with the grey share in the middle. @param {import('../../lib/color-stats.js').Histograms} h @param {Marks} marks */
export function hueRing(h, { chosen, others }) {
  const n = STEPS.hue, step = 2 * Math.PI / n, top = Math.max(...h.hues) || 1, at = (/** @type {number} */ r, /** @type {number} */ a) => `${f(75 + r * Math.cos(a))} ${f(75 + r * Math.sin(a))}`;
  const piece = (/** @type {number} */ i, /** @type {number} */ r, /** @type {string} */ more) => {
    const a = i * step - Math.PI / 2 + 0.02, b = (i + 1) * step - Math.PI / 2 - 0.02;
    return `<path d="M${at(28, a)}L${at(r, a)}A${f(r)} ${f(r)} 0 0 1 ${at(r, b)}L${at(28, b)}A28 28 0 0 0 ${at(28, a)}" ${more}/>`;
  };
  const dot = (/** @type {Triple} */ c, /** @type {number} */ r, /** @type {string} */ name) => {
    const [hue, colorful] = hslOf(c), a = hue * Math.PI / 180 - Math.PI / 2;
    return colorful > 8 ? `<circle class="${name}" cx="${f(75 + 71 * Math.cos(a))}" cy="${f(75 + 71 * Math.sin(a))}" r="${r}"/>` : ''; // a grey has none
  };
  return `<svg class="chart chart--ring" viewBox="0 0 150 150" role="img" aria-label="Hues; grey, black and white: ${percent(h.grey)}">
    ${h.hues.map((v, i) => `<g data-tip="Hue ${i * 360 / n} to ${(i + 1) * 360 / n}°: ${percent(v)}">${piece(i, 68, 'class="chart__hit"')}${v ? piece(i, 29 + 39 * Math.sqrt(v / top), `fill="hsl(${(i + 0.5) * 360 / n} 72% 56%)"`) : ''}</g>`).join('')}
    ${others.map((c) => dot(c, 2.5, 'chart__dot chart__dot--other')).join('')}${chosen ? dot(chosen, 4, 'chart__dot') : ''}
    <text x="75" y="73">grey</text><text class="chart__value" x="75" y="87">${percent(h.grey)}</text></svg>`;
}
