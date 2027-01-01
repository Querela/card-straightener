// @ts-check
/* Icons of the library's menus. The groups have the colours that their headings have (library.css). */
import { ACCENT, B, disc, INK, OK, path, rect, registerIcons } from '../ui/icons.js';

const WARN = 'var(--color-warn)';
// the orders: what they go by, and an arrow
const CLOCK = `<circle cx="10" cy="10" r="7" fill="none" stroke="${INK}" stroke-width="1.6"/>` + path('M10 6V10L13 12', INK, 1.6);
const DOWN = path('M25 3V17M21.5 13.5L25 17L28.5 13.5', ACCENT, 1.6), UP = path('M25 17V3M21.5 6.5L25 3L28.5 6.5', ACCENT, 1.6);
/** A and Z. @param {number} a left side of each @param {number} z */
const letters = (a, z) => path(`M${a} 15L${a + 3.5} 5L${a + 7} 15M${a + 1.2} 12H${a + 5.8}`, INK) + path(`M${z} 5H${z + 6}L${z} 15H${z + 6}`, INK);

// a box, and an arrow out of the library or into it
const BOX = path('M5 9V17H21V9', INK, 1.6);

// a tag, as on the button of the toolbar
const tag = (/** @type {number} */ x, /** @type {string} */ color, more = '') => path(`M${x} 3h6.5L${x + 14} 10.5L${x + 7.5} 17L${x} 9.5z`, color, 1.6, more) + disc(x + 3.6, 6.4, 1.3, color);

registerIcons({
  backup: {
    all: BOX + path('M13 2V13M9 9L13 13L17 9', ACCENT, 1.6),
    project: BOX + path('M13 2V13M9 9L13 13L17 9', ACCENT, 1.6) + disc(26, 5, 2.6, OK),
    presets: path('M3 4H27M3 9H27', INK, 1.4) + disc(20, 4, 2.4, ACCENT) + disc(9, 9, 2.4, ACCENT) + path('M15 11V18M11.5 15L15 18.5L18.5 15', ACCENT, 1.6),
    load: BOX + path('M13 13V2M9 6L13 2L17 6', ACCENT, 1.6),
  },
  groups: {
    all: rect(3, 2, 10, 7, 1.5, INK) + rect(17, 2, 10, 7, 1.5, INK) + rect(3, 11, 10, 7, 1.5, INK) + rect(17, 11, 10, 7, 1.5, INK),
    new: disc(15, 10, 5, ACCENT),
    progress: disc(15, 10, 5, WARN),
    finished: disc(15, 10, 5, OK),
    starred: `<path d="M15 2L17.4 7.3L23.2 8L18.9 11.9L20 17.6L15 14.8L10 17.6L11.1 11.9L6.8 8L12.6 7.3z" fill="${B}"/>`,
    untagged: tag(8, INK, 'stroke-dasharray="2.5 2"'),
  },
  layout: {
    steps: rect(2, 6, 7, 9, 1.5, INK) + path('M11.5 10.5H18M15.5 8L18 10.5L15.5 13', ACCENT, 1.6) + rect(20.5, 6, 7, 9, 1.5, INK),
    originals: path('M13 4.5V2.5H22V14.5H20', INK, 1.6) + rect(9, 5, 9, 12, 1.5, INK),
  },
  order: {
    newest: CLOCK + DOWN,
    oldest: CLOCK + UP,
    name: letters(2, 12) + DOWN,
    'name-reversed': letters(12, 2) + DOWN,
    tags: tag(3, INK) + DOWN,
  },
});
