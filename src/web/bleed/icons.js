// @ts-check
/* The icons of the print bleed page's menus. How they are drawn: ../ui/icons.js. */
import { ACCENT, CARD, DARK, INK, JSON_FILE, path, PHOTO, PNG_FILE, rect, registerIcons, WHITE } from '../ui/icons.js';

const YELLOW = '#ffd54f', RED = '#ff6b6b', BLUE = '#4fc3f7', GREEN = '#81c784'; // of an invented card
const CUT = 'var(--guide-cut)', SAFE = 'var(--guide-safe)';
/** @param {string} d @param {string} color */
const fill = (d, color) => `<path d="${d}" fill="${color}"/>`;
/** @param {number} x @param {number} y @param {number} w @param {number} h @param {string} color */
const area = (x, y, w, h, color) => rect(x, y, w, h, 0, 'none', color);

// Fill: the right edge of a card with three bands, up to the cut line at x = 14; the bleed is right of it.
/** @type {[number, number, string][]} */
const BANDS = [[2, 5.3, YELLOW], [7.3, 5.4, RED], [12.7, 5.3, BLUE]];
const bands = (/** @type {number} */ x, /** @type {number} */ w) => BANDS.map(([y, h, c]) => area(x, y, w, h, c)).join('');
const EDGE = bands(1, 13);
const CUT_LINE = path('M14 .5V19.5', WHITE, 1.3, 'stroke-dasharray="2.2 1.6"');

registerIcons({
  fill: {
    auto: area(1, 2, 28, 16, YELLOW) + fill('M1 18V15L14 10L29 16V18z', RED) + CUT_LINE,
    replicate: EDGE + bands(14, 15) + path('M18 10H26M23.5 7.5L26 10L23.5 12.5', DARK) + CUT_LINE,
    mirror: area(1, 2, 28, 16, YELLOW) + fill('M1 18L14 5L27 18L20 18L14 12L8 18z', RED) + CUT_LINE,
    color: EDGE + area(14, 2, 15, 16, YELLOW) + CUT_LINE,
    // the bands fade out in steps: a gradient would need an id, and the icon is on the page several times
    smear: EDGE + area(14, 2, 15, 16, '#d9a07a') + [[14, 1], [17, 0.75], [20, 0.5], [23, 0.25]].map(([x, o]) => `<g opacity="${o}">${bands(x, 3)}</g>`).join('') + CUT_LINE,
    inpaint: EDGE + area(14, 2, 15, 16, YELLOW) + fill('M14 7.3C18 7.3 18 3.5 22 4S25 9 29 8V15C25 17 24 11 20.5 11.5S17 12.7 14 12.7z', RED)
      + fill('M14 12.7C17 12.7 17 11.3 20.5 11.5S25 17 29 15V18H14z', BLUE) + CUT_LINE,
  },
  view: {
    single: `<rect x="8" y=".8" width="14" height="18.4" rx="1" fill="rgb(122 162 255 / .45)" stroke="${ACCENT}" stroke-width="1.2" stroke-dasharray="2 1.4"/>` + rect(10.5, 3.4, 9, 13.2, 1, 'none', CARD),
    compare: /** @type {[number, number, string][]} */ ([[2, 1.6, YELLOW], [11.5, 1.6, RED], [21, 1.6, BLUE], [2, 10.8, GREEN], [11.5, 10.8, PHOTO], [21, 10.8, CARD]])
      .map(([x, y, c]) => rect(x, y, 7, 7.6, 0.8, INK, c, 1.1)).join(''),
  },
  save: { png: PNG_FILE, settings: JSON_FILE },
  guides: {
    cut: area(3, 1.5, 24, 17, '#59626e') + rect(6.5, 4, 17, 12, 3.5, CUT, 'none', 1.7),
    safe: area(3, 1.5, 24, 17, '#59626e') + `<rect x="7.5" y="5" width="15" height="10" fill="none" stroke="${SAFE}" stroke-width="1.6" stroke-dasharray="2.6 1.8"/>`,
  },
});
