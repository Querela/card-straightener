// @ts-check
/* Preview icons of the dropdown menus (also in the help): small drawings of what an entry does, in the
 * canvas's drawing language. Edge colours; solid = the user's or the result, dashed = a reference; hollow =
 * secondary points (guides); yellow = measuring. 30 × 20 units, shown at 21 × 14 px (block: menu-icon).
 * No text inside: it would be unreadable, and part of the entry's text. A menu without icons (the grid, whose
 * steps look alike) has no entry here. Mockups and reasons: docs/plans/28-menu-icons.md.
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

/** The card's four edge lines, crossing in the corners, and 2 points on each. */
const EDGE_LINES = path('M1.5 3.5H28.5', T) + path('M25.5 .8V19.2', R) + path('M1.5 16.5H28.5', B) + path('M4.5 .8V19.2', L);
const EDGE_POINTS = [10.5, 19.5].map((x) => dot(x, 3.5, T, 2.2) + dot(x, 16.5, B, 2.2)).join('')
  + [7.8, 12.2].map((y) => dot(25.5, y, R, 2) + dot(4.5, y, L, 2)).join('');
const OUTLINE = `<rect x="4" y="2.5" width="22" height="15" rx="4" fill="none" stroke="${WHITE}" stroke-width="1.3" stroke-dasharray="2.6 1.8"/>`;
/** A card on the left, with room for a sign on the right. */
const CARD_LEFT = rect(5, 2, 12, 16, 1.5, INK);
const JSON_FILE = path('M9 5.5q-2 0-2 2v1q0 1.5-1.5 1.5q1.5 0 1.5 1.5v1q0 2 2 2M21 5.5q2 0 2 2v1q0 1.5 1.5 1.5q-1.5 0-1.5 1.5v1q0 2-2 2', ACCENT)
  + [11.5, 15, 18.5].map((x) => disc(x, 13, 1.1, INK)).join('');

/** A card on a photo. @param {'off' | 'outside' | 'inside'} faded the darkened part @param {boolean} preview with the live preview in the corner */
function aid(faded, preview) {
  const x = preview ? 5 : 10;
  return rect(0.5, 0.5, 29, 19, 2, PHOTO, faded === 'outside' ? FADED : PHOTO, 1)
    + `<rect x="${x}" y="3" width="10" height="14" rx="1.5" fill="${faded === 'inside' ? FADED : CARD}" transform="rotate(8 ${x + 5} 10)"/>`
    + (preview ? rect(19.5, 6.5, 8, 11, 1, ACCENT, CARD, 1.6) : '');
}

// ==========================================================================
// Section: icons — by menu (its data-combo) and entry value
// ==========================================================================

/** @type {Record<string, Record<string, string>>} */
const ICONS = {
  'line-mode': {
    fitted: path('M1 12.5L29 7.5', L) + dot(5, 9, L) + dot(15, 13, L) + dot(25, 6, L),
    segments: path('M1 7.4L20 15M10 15.6L29 3.2', L) + dot(5, 9, L) + dot(15, 13, L) + dot(25, 6, L),
  },
  aid: {
    off: aid('off', false),
    outside: aid('outside', false),
    inside: aid('inside', false),
    preview: aid('off', true),
    'outside+preview': aid('outside', true),
    'inside+preview': aid('inside', true),
  },
  show: {
    points: EDGE_POINTS,
    lines: EDGE_LINES,
    guides: ring(16, 5, T) + ring(25, 4, T) + square(8.5, 7) + ring(6, 15, L),
    curves: path('M5 19V10Q5 4 11 4', WHITE) + path('M11 4Q20 1.5 29 5', T, 1.8),
    outline: OUTLINE,
    saved: rect(2.5, 4, 10, 13, 1.5, 'var(--color-hint)', 'none', 1) + rect(17.5, 3, 10, 13, 1.5, 'var(--color-hint)', 'none', 1),
  },
  adopt: {
    corners: EDGE_LINES + EDGE_POINTS,
    outline: OUTLINE + square(5.2, 3.7, 1.8) + square(24.8, 3.7, 1.8) + square(24.8, 16.3, 1.8) + square(5.2, 16.3, 1.8) + ring(15, 2.5, T, 1.9),
  },
  place: {
    point: path('M1 10H29', T) + dot(15, 10, T, 3.4),
    guide: path('M1 14Q15 2 29 14', T) + ring(15, 8, T, 3),
    corner: path('M10 20V1M5 6H29', GREY, 1.2) + `<path d="M10 1l5 5-5 5-5-5z" fill="#5a5d64" stroke="${WHITE}" stroke-width="1.4"/>`,
    arc: path('M5 20V16A13 13 0 0 1 18 3H29', GREY) + square(8.8, 6.8, 2.6),
  },
  measure: {
    point: cross(15, 10, 6, 1.8),
    distance: path('M5 15L25 5', YELLOW, 1.4) + cross(5, 15) + cross(25, 5),
    polygon: `<path d="M5 15L10 3.5L25 6L21 17z" fill="rgb(255 224 102 / 0.2)" stroke="${YELLOW}" stroke-width="1.4" stroke-linejoin="round"/>`
      + dot(5, 15, YELLOW, 1.8) + dot(10, 3.5, YELLOW, 1.8) + dot(25, 6, YELLOW, 1.8) + dot(21, 17, YELLOW, 1.8),
  },
  export: {
    png: rect(3, 2, 24, 16, 2, INK) + disc(9, 7, 2, B) + path('M4 16L12 9.5L17 14L20.5 11L26 16', ACCENT, 1.6),
    json: JSON_FILE,
  },
  copy: {
    text: path('M8.5 1.5H18L22.5 6V18.5H8.5zM18 1.5V6h4.5', INK, 1.4) + path('M11.5 9.5h8M11.5 12.5h8M11.5 15.5h5', ACCENT, 1.3),
    json: JSON_FILE,
  },
  annotate: {
    note: CARD_LEFT + `<path d="M13 15.5L23 5.5l2.5 2.5L15.5 18L12.5 18.5z" fill="${DARK}" stroke="${ACCENT}" stroke-width="1.5" stroke-linejoin="round"/>`,
    new: CARD_LEFT + path('M20 10h7M23.5 6.5v7', OK, 2),
  },
  // the headings of the image list
  images: {
    photo: rect(1.5, 1.5, 27, 17, 2, PHOTO, '#59626e') + `<rect x="10" y="3.5" width="9.5" height="13" rx="1.2" fill="${B}" transform="rotate(12 15 10)"/>`,
    official: rect(8.8, 1, 12.8, 18, 1.6, 'none', B) + rect(10.5, 2.8, 9.4, 14.4, 0, 'none', CARD) + rect(11.5, 4.5, 7.4, 5.5, 0, 'none', '#7fa9bd'),
  },
  // both ends of the undo and redo lists; their steps: stepIcon
  history: {
    start: path('M9 6.5L4.5 10.5L9 14.5M5 10.5H19Q25.5 10.5 25.5 4', INK, 1.8),
    end: path('M21 6.5L25.5 10.5L21 14.5M25 10.5H11Q4.5 10.5 4.5 4', INK, 1.8),
  },
  detect: {
    check: path('M21.5 7A7.5 7.5 0 1 0 22.5 11.5M22.5 2.5V7.5H17.5', INK, 1.7),
    'source:auto': rect(6, 2, 18, 7, 1.5, INK) + rect(6, 11, 18, 7, 1.5, INK) + disc(10, 5.5, 1.3, OK) + disc(10, 14.5, 1.3, OK),
    'source:browser': rect(3, 2, 24, 16, 2, INK) + path('M3 6.5H27', INK, 1.3) + disc(6, 4.3, 0.9, ACCENT) + disc(9, 4.3, 0.9, ACCENT),
    load: path('M15 2V12M10.5 8L15 12.5L19.5 8M5 13V17.5H25V13', INK, 1.7),
    models: path('M15 2L25 7L15 12L5 7zM5 11L15 16L25 11', INK),
  },
};

/** @param {string} body */
const svg = (body) => `<svg class="menu-icon" viewBox="0 0 30 20" aria-hidden="true">${body}</svg>`;

/** The icon (HTML) of a menu's entry, or '' for menus and entries without one. @param {string} menu @param {string} value */
function menuIcon(menu, value) {
  const body = (ICONS[menu] || {})[value];
  return body ? svg(body) : '';
}

// ==========================================================================
// Section: history steps — composed from what was changed (left) and what happened to it (right)
// ==========================================================================

/** @type {Record<string, string>} */
const EDGE_COLOR = { top: T, right: R, bottom: B, left: L };
const PLUS = path('M20.5 10h7M24 6.5v7', OK, 2);
const MINUS = path('M20.5 10h7', 'var(--color-bad)', 2);
const TO = path('M10.5 10H18', INK, 1.3, 'stroke-dasharray="2 1.5"');
const TURNS = path('M10.5 10H17.5M15 7.5L17.5 10L15 12.5', INK, 1.3);

/** The changed thing at x, as the canvas draws it. @param {string} what @param {number} x @param {string} color */
function thing(what, x, color) {
  if (what === 'point') return dot(x, 10, color, 3);
  if (what === 'guide') return ring(x, 10, color, 3);
  if (what === 'arc') return square(x, 10, 2.6);
  return `<path d="M${x} 5.5l4.5 4.5-4.5 4.5-4.5-4.5z" fill="#5a5d64" stroke="${WHITE}" stroke-width="1.4"/>`; // a pinned corner
}

/** The icon (HTML) of a step in the undo and redo lists. @param {import('./picker.js').Step} step */
function stepIcon(step) {
  if ('what' in step) {
    const color = step.edge ? EDGE_COLOR[step.edge] : GREY;
    if (step.act === 'promote') return svg(ring(6, 10, color, 3) + TURNS + dot(23, 10, color, 3));
    if (step.act === 'demote') return svg(dot(6, 10, color, 3) + TURNS + ring(23, 10, color, 3));
    if (step.act === 'move') return svg(thing(step.what, 6, color) + TO + thing(step.what === 'point' ? 'guide' : step.what, 23, color)); // a hollow target
    return svg(path('M1 10H17', color) + thing(step.what, 9, color) + (step.act === 'add' ? PLUS : MINUS));
  }
  const outlineLeft = `<rect x="2.5" y="4" width="14" height="12" rx="3" fill="none" stroke="${WHITE}" stroke-width="1.3" stroke-dasharray="2.6 1.8"/>`;
  const cornersLeft = path('M1 5H18', T) + path('M15.5 2.5V17.5', R) + path('M1 15H18', B) + path('M3.5 2.5V17.5', L);
  switch (step.act) {
    case 'adopt': return menuIcon('adopt', 'corners');
    case 'guides': return menuIcon('adopt', 'outline');
    case 'unadopt': return svg(cornersLeft + MINUS);
    case 'unguide': return svg(outlineLeft + MINUS);
    case 'clear': return svg(CARD_LEFT + MINUS);
    case 'border': return svg(rect(2, 2, 26, 16, 0, 'none', '#59626e') + path('M2 2H28', T, 2) + path('M28 2V18', R, 2) + path('M2 18H28', B, 2) + path('M2 2V18', L, 2));
    case 'import': return svg(cornersLeft + PLUS);
    default: return '';
  }
}

export { menuIcon, stepIcon };
