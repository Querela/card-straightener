// @ts-check
/* The icons of the line art page: its menus and the steps in the undo list. How they are drawn: ../ui/icons.js. */
import { ACCENT, CARD, DARK, disc, INK, JSON_FILE, OK, path, PHOTO, PNG_FILE, rect, registerIcons, SVG_FILE } from '../ui/icons.js';

const BLACK = '#111', PAPER = '#fff', BAD = 'var(--color-bad)';
const YELLOW = '#ffd54f', RED = '#ff6b6b', BLUE = '#4fc3f7', GREEN = '#81c784'; // areas of a drawing
/** @param {string} d @param {string} color @param {string} [more] */
const fill = (d, color, more = '') => `<path d="${d}" fill="${color}"${more && ` ${more}`}/>`;
/** @param {number} x @param {number} y @param {number} r @param {string} color @param {number} [width] @param {string} [more] */
const circle = (x, y, r, color, width = 1.2, more = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${color}" stroke-width="${width}"${more && ` ${more}`}/>`;

const LINE = '#ff5c5c'; // of the guides, as on the picture
const HILLS = 'M10 14.5L14 8.5L16.5 12L18 10.3L20.3 14.5z';
const SHEET = rect(8, 1, 14, 18, 1, 'none', PAPER);
const BODY = 'M9 18.5C9 12 12 11 15 11S21 12 21 18.5';
const GROUND = rect(1.5, 1.5, 27, 17, 1.5, 'none', '#3c414b');
const NUMBERS = rect(3, 2, 24, 16, 1, 'none', PAPER) + path('M3 11L12 7L17 18M12 7L15 2M12 7L27 11', BLACK, 1.2)
  + disc(8, 5, 1.6, RED) + disc(8.5, 13.5, 1.6, YELLOW) + disc(21, 14.5, 1.6, BLUE) + disc(21, 5.5, 1.6, GREEN);
const TONES = SHEET + fill('M8.5 14.5C11 11 14 13 21.5 9.5V18.5H8.5z', '#3a3a3a') + fill('M8.5 9.5C12 6 15 9 21.5 5.5V9.5C14 13 11 11 8.5 14.5z', '#9a9a9a');
const SWATCHES = SHEET + [[3, RED], [8, YELLOW], [13, BLUE]].map(([y, c]) => rect(10, Number(y), 4, 3.6, 0, 'none', String(c)) + path(`M15.5 ${Number(y) + 1.8}H20`, BLACK, 1.1)).join('');
const LAYOUT = rect(8, 1, 14, 18, 1, 'none', '#8d929b') + rect(9.2, 2.2, 11.6, 15.6, 0, 'none', '#e4dfd3') + rect(10.2, 5, 9.6, 6, 0, 'none', '#2a8049') + rect(10.2, 3, 5.5, 1.4, 0, 'none', '#3b74d4') + rect(10.2, 12, 9.6, 3.4, 0, 'none', '#3b74d4') + rect(17.8, 2.9, 2, 1.6, 0, 'none', '#eda22e'); // colours of `KINDS` in skeleton.py
const PLANES = SHEET + fill('M8.5 1.5H21.5V18.5H8.5z', '#e2e2e2') + fill('M8.5 10L13 6.5L17 9.5L21.5 7V18.5H8.5z', '#a6a6a6') + fill('M8.5 15L21.5 13V18.5H8.5z', '#6b6b6b') + fill('M12.5 18.5V13A2.5 2.5 0 0 1 17.5 13V18.5z', '#2d2d2d');
const SHAPES = SHEET + rect(10, 11, 6, 5.5, 0, '#2d2d2d', '#a6a6a6', 1.1) + fill('M17 16.5L20.5 9L21 16.5z', '#6b6b6b') + `<ellipse cx="14" cy="6.8" rx="4" ry="3" fill="#e2e2e2" stroke="#2d2d2d" stroke-width="1.1"/>`;
const LONG_LINES = SHEET + path('M9.5 15.5C12 8 15 13 20.5 4M9.5 6C12 4 13.5 6.5 15 5M14 17C16 15 18 15.5 20.5 13.5', '#c82828', 1.5);
const LIT = SHEET + disc(15, 10, 5.6, ACCENT) + fill('M20 7.5A5.6 5.6 0 1 1 11 13.9C16 14.5 19 12 20 7.5z', '#33518f') + disc(13, 7.6, 1.6, PAPER);

registerIcons({
  view: {
    result: SHEET + path(HILLS, BLACK, 1.3) + circle(17.5, 5.8, 1.7, BLACK),
    side: rect(1.5, 2, 12, 16, 1, 'none', PAPER) + fill('M3 14L6.5 8.5L8.7 11.5L10 10L12 14z', ACCENT) + disc(10, 6, 1.5, YELLOW)
      + rect(16.5, 2, 12, 16, 1, 'none', PAPER) + path('M18 14L21.5 8.5L23.7 11.5L25 10L27 14z', BLACK, 1.2) + circle(25, 6, 1.4, BLACK, 1.1),
    colors: SHEET + fill(HILLS, ACCENT) + disc(17.5, 5.8, 1.8, YELLOW) + path(HILLS, BLACK, 1.2) + circle(17.5, 5.8, 1.8, BLACK, 1.1),
    tones: TONES,
    light: LIT,
  },
  click: {
    subject: GROUND + fill(`${BODY}z`, CARD) + disc(15, 7, 3.6, CARD) + path('M21.5 6H27.5M24.5 3V9', OK, 2),
    background: rect(1.5, 1.5, 27, 17, 1.5, 'none', PHOTO) + `<g opacity=".45">${fill(`${BODY}z`, DARK)}${disc(15, 7, 3.6, DARK)}</g>` + path('M21.5 6H27.5', CARD, 2),
    remove: GROUND + path(BODY, INK, 1.3, 'stroke-dasharray="2 1.5"') + circle(15, 7, 3.6, INK, 1.3, 'stroke-dasharray="2 1.5"') + path('M21.8 3.3L27.2 8.7M27.2 3.3L21.8 8.7', BAD, 2),
    off: fill('M10.5 2L19.5 11H15.4L17.6 16L15.4 17L13.2 12L10.5 14.6z', INK) + path('M4 17.5L26 2.5', DARK, 4) + path('M4 17.5L26 2.5', BAD, 1.8),
  },
  pick: {
    pick: path('M4 17.5L5 13.5L13 5.5L16 8.5L8 16.5z', INK, 1.4) + path('M12 4.5L17 9.5', INK, 2.4) + path('M15 7L18.5 3.5', INK, 3.4) + disc(24.5, 13, 4, RED),
    off: fill('M10.5 2L19.5 11H15.4L17.6 16L15.4 17L13.2 12L10.5 14.6z', INK) + path('M4 17.5L26 2.5', DARK, 4) + path('M4 17.5L26 2.5', BAD, 1.8),
  },
  overlay: {
    tags: circle(9, 10, 4.4, INK, 1.6) + disc(9, 10, 1.4, INK) + circle(21.5, 10, 4.4, ACCENT, 1.6),
    thirds: GROUND + path('M10.2 2V18M19.8 2V18M2 7.2H28M2 12.8H28', LINE, 1.3),
    spiral: GROUND + path('M2 18C2 9 9 2 18 2C24 2 28 5 28 9C28 12.4 25.4 14 22.6 14C20.4 14 19 12.8 19 11C19 9.6 20 8.8 21.2 8.8', LINE, 1.4),
    diagonals: GROUND + path('M2 18L28 2M2 2L28 18', LINE, 1.3),
    triangle: GROUND + path('M2.6 17.8L15 2.4L27.4 17.8z', LINE, 1.4),
    cross: GROUND + path('M15 2V18M2 10H28', LINE, 1.4),
    section: GROUND + path('M11.9 2V18M18.1 2V18M2 8.1H28M2 11.9H28', LINE, 1.3),
    pieces: GROUND + path('M18 2V18M18 11.9H28M21.8 11.9V18M18 14.2H21.8', LINE, 1.3),
    golden: GROUND + path('M2 18L28 2M2 2L11.8 18M28 18L18.2 2', LINE, 1.3),
    curve: GROUND + path('M20 5C18 3 10 3 10 6.6C10 10 20 10 20 13.4C20 17 12 17 10 15', LINE, 1.5),
    corner: GROUND + path('M8 4V15H25', LINE, 1.6),
    circle: GROUND + circle(15, 10, 6.2, LINE, 1.5),
    open: GROUND + path('M19.4 5.6A6.2 6.2 0 1 0 19.4 14.4', LINE, 1.5),
    diagonal: GROUND + path('M2 2L28 18', LINE, 1.4),
    crossing: GROUND + path('M2 11.6L28 2.6M2 2L23.7 18', LINE, 1.3),
    radial: GROUND + path('M2 10H28M15 2V18M7 2L23 18M7 18L23 2M2 4.6L28 15.4M2 15.4L28 4.6', LINE, 1),
    tunnel: GROUND + path('M5 4H25V16H5zM12 8H18V12H12zM5 4L12 8M25 4L18 8M5 16L12 12M25 16L18 12', LINE, 1.1),
    unequal: GROUND + path('M5 4.5H13V15.5H5zM21 11.5H25V15.5H21z', LINE, 1.4),
    pair: GROUND + path('M5 6H12.5V15H5zM17.5 6H25V15H17.5z', LINE, 1.4),
  },
  mirror: {
    off: path('M8 17V3L22 17z', LINE, 1.5),
    x: path('M15 2V18', INK, 1.1, 'stroke-dasharray="2.4 1.6"') + path('M12 17V4L2.5 17z', INK, 1.4) + path('M18 17V4L27.5 17z', LINE, 1.6),
    y: path('M2 10H28', INK, 1.1, 'stroke-dasharray="2.4 1.6"') + path('M7 8V1.5L23 8z', INK, 1.4) + path('M7 12V18.5L23 12z', LINE, 1.6),
    both: path('M15 2V18M2 10H28', INK, 1.1, 'stroke-dasharray="2.4 1.6"') + path('M12 8V2L3 8z', INK, 1.4) + path('M18 12V18L27 12z', LINE, 1.6),
  },
  save: {
    'result.png': PNG_FILE,
    'result.svg': SVG_FILE,
    // the same two files, filled
    'colors.png': fill('M4 16L12 9.5L17 14L20.5 11L26 16V17.5H4z', GREEN) + PNG_FILE + disc(9, 7, 2.4, YELLOW),
    'colors.svg': fill('M4 15C8 2 20 18 26 5V18H4z', GREEN) + SVG_FILE,
    'shown.png': rect(8, 1.5, 19, 12, 1.5, INK) + rect(3, 6, 19, 12, 1.5, INK, DARK) + disc(8, 10, 1.6, YELLOW) + path('M4 16.5L10 12L13.5 15L16.5 13L21 16.5', ACCENT, 1.6), // layers
    settings: JSON_FILE,
    'picks.png': SWATCHES,
    'picks.json': JSON_FILE,
    'stats.json': JSON_FILE,
    'tones.png': TONES,
    'light.png': LIT,
    'layout.png': LAYOUT,
    'layout.svg': LAYOUT,
    'study_planes.png': PLANES,
    'study_shapes.png': SHAPES,
    'study_lines.png': LONG_LINES,
    'numbers.png': NUMBERS,
    'numbers.svg': NUMBERS + path('M3 11L12 7L17 18', ACCENT, 1.6) + rect(10.4, 5.4, 3.2, 3.2, 0, ACCENT, PAPER, 1.2),
  },
  // what a step of the undo list changed, besides those of all apps
  steps: {
    frame: rect(8, 1, 14, 18, 1, PHOTO, 'none', 1.2) + rect(9.8, 4, 10.4, 7, 0, ACCENT, 'none', 1.8),
    mark: circle(12, 10, 4.6, ACCENT, 1.8) + disc(12, 10, 1.4, ACCENT) + path('M20 10h7M23.5 6.5v7', OK, 2),
    unmark: circle(12, 10, 4.6, ACCENT, 1.8) + disc(12, 10, 1.4, ACCENT) + path('M20 10h7', BAD, 2),
    copy: rect(3, 2.5, 11, 11, 1, PHOTO, 'none', 1.5) + rect(8, 6.5, 11, 11, 1, ACCENT, DARK, 1.6) + path('M21 12H28M25.5 9.5L28 12L25.5 14.5', INK, 1.6), // tones for the other mode
    legend: [[2, RED], [8, YELLOW], [14, BLUE]].map(([y, c]) => rect(4, Number(y), 5, 4, 0, 'none', String(c)) + path(`M12 ${Number(y) + 2}H25`, INK, 1.4)).join(''),
  },
});
