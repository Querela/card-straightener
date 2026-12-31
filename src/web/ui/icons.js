// @ts-check
/* Preview icons of the dropdown menus (also in the help): small drawings of what an entry does, in the
 * canvas's drawing language. Solid = the user's or the result, dashed = a reference; hollow = secondary
 * points (guides); yellow = measuring. 30 × 20 units, shown at 21 × 14 px (block: menu-icon).
 * No text inside: it would be unreadable, and part of the entry's text. A menu whose entries look alike gets
 * none. Here: the shapes and the icons that several apps use; each app adds its own with `registerIcons`
 * (<app>/icons.js). Mockups and reasons: docs/plans/28-menu-icons.md, docs/plans/32-webapp-cleanup.md.
 */

const T = 'var(--edge-top)', R = 'var(--edge-right)', B = 'var(--edge-bottom)', L = 'var(--edge-left)';
const WHITE = '#fff', INK = '#c9ced8', GREY = 'var(--color-off)', DARK = '#0d0e11', YELLOW = '#ffe066';
const ACCENT = 'var(--color-accent)', OK = 'var(--color-ok)';
const PHOTO = '#737b89', CARD = '#e4e8f0', FADED = '#15161a';

// ==========================================================================
// Section: shapes
// ==========================================================================

/** @param {string} d @param {string} color @param {number} [width] @param {string} [more] further attributes */
const path = (d, color, width = 1.5, more = '') => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round"${more && ` ${more}`}/>`;
/** @param {number} x @param {number} y @param {number} w @param {number} h @param {number} r corner radius @param {string} stroke @param {string} [fill] @param {number} [width] */
const rect = (x, y, w, h, r, stroke, fill = 'none', width = 1.4) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`;
/** A point of an edge line. @param {number} x @param {number} y @param {string} color @param {number} [r] */
const dot = (x, y, color, r = 2.4) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}" stroke="#000" stroke-width=".7"/>`;
/** A bend guide. @param {number} x @param {number} y @param {string} color @param {number} [r] */
const ring = (x, y, color, r = 2.1) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${DARK}" stroke="${color}" stroke-width="1.3"/>`;
/** An arc guide. @param {number} x @param {number} y @param {number} [h] half its side */
const square = (x, y, h = 2.2) => rect(x - h, y - h, 2 * h, 2 * h, 0, WHITE, DARK, 1.3);
/** A plain dot, e.g. a lamp. @param {number} x @param {number} y @param {number} r @param {string} fill */
const disc = (x, y, r, fill) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"/>`;
/** A measure point. @param {number} x @param {number} y @param {number} [h] half its size @param {number} [width] */
const cross = (x, y, h = 3.2, width = 1.5) => path(`M${x - h} ${y}h${2 * h}M${x} ${y - h}v${2 * h}`, YELLOW, width);
// What a file holds, for every menu that saves or copies: the frame or the ends in grey, the content in the accent colour.
/** A picture as a PNG file. */
const PNG_FILE = rect(3, 2, 24, 16, 2, INK) + disc(9, 7, 2, B) + path('M4 16L12 9.5L17 14L20.5 11L26 16', ACCENT, 1.6);
/** A drawing as an SVG file: a curve with its handles. */
const SVG_FILE = path('M4 15L9.5 5M26 5L20.5 15', INK, 1.1) + path('M4 15C8 2 20 18 26 5', ACCENT, 1.7)
  + rect(2.2, 13.2, 3.6, 3.6, 0, INK, DARK, 1.2) + rect(24.2, 3.2, 3.6, 3.6, 0, INK, DARK, 1.2) + disc(9.5, 5, 1.6, INK) + disc(20.5, 15, 1.6, INK);
/** Data as a JSON file. */
const JSON_FILE = path('M9 5.5q-2 0-2 2v1q0 1.5-1.5 1.5q1.5 0 1.5 1.5v1q0 2 2 2M21 5.5q2 0 2 2v1q0 1.5 1.5 1.5q-1.5 0-1.5 1.5v1q0 2-2 2', ACCENT)
  + [11.5, 15, 18.5].map((x) => disc(x, 13, 1.1, INK)).join('');

// ==========================================================================
// Section: icons — by menu (its data-combo) and entry value
// ==========================================================================

/** @type {Record<string, Record<string, string>>} */
const ICONS = {
  // both ends of the undo and redo lists
  history: {
    start: path('M9 6.5L4.5 10.5L9 14.5M5 10.5H19Q25.5 10.5 25.5 4', INK, 1.8),
    end: path('M21 6.5L25.5 10.5L21 14.5M25 10.5H11Q4.5 10.5 4.5 4', INK, 1.8),
  },
  // what a step of the undo list changed; settings by their kind of control (`settingIcon`), the text says which one
  steps: {
    setting: path('M3 10H27', PHOTO, 2) + path('M3 10H17', ACCENT, 2) + disc(17, 10, 3.6, CARD),
    on: rect(5, 4.5, 20, 11, 5.5, ACCENT, ACCENT) + disc(19.5, 10, 3.6, WHITE),
    off: rect(5, 4.5, 20, 11, 5.5, PHOTO, 'none', 1.6) + disc(10.5, 10, 3.3, PHOTO),
    choice: rect(3, 4, 24, 12, 2, INK, 'none', 1.5) + path('M6.5 10H15', ACCENT, 2) + path('M18.5 8.5L21.2 11.5L24 8.5', INK, 1.7),
    restore: rect(3, 4, 14, 12, 0, CARD, 'none', 1.6) + path('M24 3V12M20.5 8.5L24 12L27.5 8.5M19 16H29', INK, 1.6), // brought back from a file or an earlier visit
    preset: rect(2, 6, 8, 8, 1.5, INK) + rect(11, 6, 8, 8, 1.5, ACCENT, 'rgb(122 162 255 / .4)') + rect(20, 6, 8, 8, 1.5, INK),
  },
  // where the work is done, and the optional models
  detect: {
    check: path('M21.5 7A7.5 7.5 0 1 0 22.5 11.5M22.5 2.5V7.5H17.5', INK, 1.7),
    'source:auto': rect(6, 2, 18, 7, 1.5, INK) + rect(6, 11, 18, 7, 1.5, INK) + disc(10, 5.5, 1.3, OK) + disc(10, 14.5, 1.3, OK),
    'source:browser': rect(3, 2, 24, 16, 2, INK) + path('M3 6.5H27', INK, 1.3) + disc(6, 4.3, 0.9, ACCENT) + disc(9, 4.3, 0.9, ACCENT),
    load: path('M15 2V12M10.5 8L15 12.5L19.5 8M5 13V17.5H25V13', INK, 1.7),
    models: path('M15 2L25 7L15 12L5 7zM5 11L15 16L25 11', INK),
  },
  // the measuring panel
  measure: {
    point: cross(15, 10, 6, 1.8),
    distance: path('M5 15L25 5', YELLOW, 1.4) + cross(5, 15) + cross(25, 5),
    polygon: `<path d="M5 15L10 3.5L25 6L21 17z" fill="rgb(255 224 102 / 0.2)" stroke="${YELLOW}" stroke-width="1.4" stroke-linejoin="round"/>`
      + dot(5, 15, YELLOW, 1.8) + dot(10, 3.5, YELLOW, 1.8) + dot(25, 6, YELLOW, 1.8) + dot(21, 17, YELLOW, 1.8),
  },
  copy: {
    text: path('M8.5 1.5H18L22.5 6V18.5H8.5zM18 1.5V6h4.5', INK, 1.4) + path('M11.5 9.5h8M11.5 12.5h8M11.5 15.5h5', ACCENT, 1.3),
    json: JSON_FILE,
  },
};

/** The icons of an app's own menus, or more entries of a shared one. @param {Record<string, Record<string, string>>} icons */
function registerIcons(icons) {
  for (const [menu, entries] of Object.entries(icons)) ICONS[menu] = { ...ICONS[menu], ...entries };
}

/** Menus and entries that have an icon, for the gallery. @returns {[string, string[]][]} */
const iconNames = () => Object.entries(ICONS).map(([menu, icons]) => [menu, Object.keys(icons)]);

/** The eye of a button that shows and hides: open, struck through while hidden, dashed strike while some groups are hidden (CSS picks). */
const EYE_ICONS = '<svg class="toolbar__icon toolbar__icon--shown" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/></svg><svg class="toolbar__icon toolbar__icon--hidden" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 3l18 18" stroke="currentColor" stroke-width="2"/></svg><svg class="toolbar__icon toolbar__icon--partial" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M3 3l18 18" stroke="currentColor" stroke-width="2" stroke-dasharray="3 3"/></svg>';

/** @param {string} body */
const svg = (body) => `<svg class="menu-icon" viewBox="0 0 30 20" aria-hidden="true">${body}</svg>`;

/** The icon (HTML) of a menu's entry, or '' for menus and entries without one. @param {string} menu @param {string} value */
function menuIcon(menu, value) {
  const body = (ICONS[menu] || {})[value];
  return body ? svg(body) : '';
}

/** The entry of `steps` for a changed setting. @param {string | undefined} kind of its control @param {any} [value] of a switch */
const settingIcon = (kind, value) => (kind === 'check' ? (value ? 'on' : 'off') : kind === 'select' ? 'choice' : 'setting');

export {
  T, R, B, L, WHITE, INK, GREY, DARK, YELLOW, ACCENT, OK, PHOTO, CARD, FADED,
  PNG_FILE, SVG_FILE, JSON_FILE, path, rect, dot, ring, square, disc, cross, svg, EYE_ICONS, iconNames, menuIcon, registerIcons, settingIcon,
};
