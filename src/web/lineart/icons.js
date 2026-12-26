// @ts-check
/* The icons of the line art page: its menus and the steps in the undo list. How they are drawn: ../ui/icons.js. */
import { ACCENT, CARD, DARK, disc, INK, OK, path, PHOTO, rect, registerIcons } from '../ui/icons.js';

const BLACK = '#111', PAPER = '#fff', BAD = 'var(--color-bad)';
const YELLOW = '#ffd54f', RED = '#ff6b6b', BLUE = '#4fc3f7', GREEN = '#81c784'; // areas of a drawing
/** @param {string} d @param {string} color @param {string} [more] */
const fill = (d, color, more = '') => `<path d="${d}" fill="${color}"${more && ` ${more}`}/>`;
/** @param {number} x @param {number} y @param {number} r @param {string} color @param {number} [width] @param {string} [more] */
const circle = (x, y, r, color, width = 1.2, more = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${color}" stroke-width="${width}"${more && ` ${more}`}/>`;

const HILLS = 'M10 14.5L14 8.5L16.5 12L18 10.3L20.3 14.5z';
const SHEET = rect(8, 1, 14, 18, 1, 'none', PAPER);
const BODY = 'M9 18.5C9 12 12 11 15 11S21 12 21 18.5';
const GROUND = rect(1.5, 1.5, 27, 17, 1.5, 'none', '#3c414b');
const MOUNTAINS = 'M4 16.5L12 9.5L17 14L20.5 11L26 16.5';
const NODES = rect(2.2, 13.2, 3.6, 3.6, 0, INK, DARK, 1.2) + rect(24.2, 3.2, 3.6, 3.6, 0, INK, DARK, 1.2);
const NUMBERS = rect(3, 2, 24, 16, 1, 'none', PAPER) + path('M3 11L12 7L17 18M12 7L15 2M12 7L27 11', BLACK, 1.2)
  + disc(8, 5, 1.6, RED) + disc(8.5, 13.5, 1.6, YELLOW) + disc(21, 14.5, 1.6, BLUE) + disc(21, 5.5, 1.6, GREEN);

registerIcons({
  view: {
    result: SHEET + path(HILLS, BLACK, 1.3) + circle(17.5, 5.8, 1.7, BLACK),
    side: rect(1.5, 2, 12, 16, 1, 'none', PAPER) + fill('M3 14L6.5 8.5L8.7 11.5L10 10L12 14z', ACCENT) + disc(10, 6, 1.5, YELLOW)
      + rect(16.5, 2, 12, 16, 1, 'none', PAPER) + path('M18 14L21.5 8.5L23.7 11.5L25 10L27 14z', BLACK, 1.2) + circle(25, 6, 1.4, BLACK, 1.1),
    colors: SHEET + fill(HILLS, ACCENT) + disc(17.5, 5.8, 1.8, YELLOW) + path(HILLS, BLACK, 1.2) + circle(17.5, 5.8, 1.8, BLACK, 1.1),
  },
  click: {
    subject: GROUND + fill(`${BODY}z`, CARD) + disc(15, 7, 3.6, CARD) + path('M21.5 6H27.5M24.5 3V9', OK, 2),
    background: rect(1.5, 1.5, 27, 17, 1.5, 'none', PHOTO) + `<g opacity=".45">${fill(`${BODY}z`, DARK)}${disc(15, 7, 3.6, DARK)}</g>` + path('M21.5 6H27.5', CARD, 2),
    remove: GROUND + path(BODY, INK, 1.3, 'stroke-dasharray="2 1.5"') + circle(15, 7, 3.6, INK, 1.3, 'stroke-dasharray="2 1.5"') + path('M21.8 3.3L27.2 8.7M27.2 3.3L21.8 8.7', BAD, 2),
    off: fill('M10.5 2L19.5 11H15.4L17.6 16L15.4 17L13.2 12L10.5 14.6z', INK) + path('M4 17.5L26 2.5', DARK, 4) + path('M4 17.5L26 2.5', BAD, 1.8),
  },
  save: {
    'result.png': rect(3, 2, 24, 16, 2, INK) + circle(9, 7, 2, INK, 1.3) + path('M4 16L12 9.5L17 14L20.5 11L26 16', INK, 1.6),
    'result.svg': path('M4 15C8 2 20 18 26 5', INK, 1.7) + path('M4 15L9.5 5M26 5L20.5 15', ACCENT, 1.1) + NODES + disc(9.5, 5, 1.6, ACCENT) + disc(20.5, 15, 1.6, ACCENT),
    'colors.png': rect(3, 2, 24, 16, 2, 'none', '#8fd0ef') + fill('M4 17.5L12 9.5L17 14L20.5 11L26.5 17.5z', GREEN) + disc(9, 7, 2, YELLOW) + rect(3, 2, 24, 16, 2, INK) + path(MOUNTAINS, DARK, 1.3),
    'colors.svg': fill('M4 15C8 2 20 18 26 5V18H4z', ACCENT, 'opacity=".55"') + path('M4 15C8 2 20 18 26 5', INK, 1.7) + NODES,
    'numbers.png': NUMBERS,
    'numbers.svg': NUMBERS + path('M3 11L12 7L17 18', ACCENT, 1.6) + rect(10.4, 5.4, 3.2, 3.2, 0, ACCENT, PAPER, 1.2),
  },
  // what a step of the undo list changed, besides those of all apps
  steps: {
    frame: rect(8, 1, 14, 18, 1, PHOTO, 'none', 1.2) + rect(9.8, 4, 10.4, 7, 0, ACCENT, 'none', 1.8),
    mark: circle(12, 10, 4.6, ACCENT, 1.8) + disc(12, 10, 1.4, ACCENT) + path('M20 10h7M23.5 6.5v7', OK, 2),
    legend: [[2, RED], [8, YELLOW], [14, BLUE]].map(([y, c]) => rect(4, Number(y), 5, 4, 0, 'none', String(c)) + path(`M12 ${Number(y) + 2}H25`, INK, 1.4)).join(''),
  },
});
