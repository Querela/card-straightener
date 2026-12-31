// @ts-check
/* Lines of composition that are laid over the picture, without DOM (tested in Node). They do not look at the picture: each is a fixed figure
 * in a frame, the art of the card. Points are shares of the frame, x to the right and y down.
 */

/** @typedef {[number, number]} Point */

export const GUIDES = [
  { group: 'Dividing lines', value: 'thirds', label: 'Thirds', title: 'A subject often lies where two lines cross' },
  { group: 'Dividing lines', value: 'section', label: 'Golden section', title: 'Like the thirds, but closer to the middle' },
  { group: 'Dividing lines', value: 'pieces', label: 'Spiral section', title: 'The pieces that the golden spiral runs through' },
  { group: 'Dividing lines', value: 'cross', label: 'Centre cross', title: 'The middle of the picture' },
  { group: 'Leading lines', value: 'diagonal', label: 'Diagonal', title: 'One slope through the picture' },
  { group: 'Leading lines', value: 'diagonals', label: 'Both diagonals', title: 'From all corners to the middle' },
  { group: 'Leading lines', value: 'golden', label: 'Golden triangles', title: 'A diagonal and lines at a right angle to it; mirrored: harmonious triangles' },
  { group: 'Leading lines', value: 'crossing', label: 'Crossing lines', title: 'Two ways that meet beside the middle' },
  { group: 'Leading lines', value: 'radial', label: 'Radial', title: 'Everything points to the middle' },
  { group: 'Leading lines', value: 'spiral', label: 'Golden spiral', title: 'Leads to a point beside the middle' },
  { group: 'Leading lines', value: 'curve', label: 'S-curve', title: 'A winding way into the picture' },
  { group: 'Arrangements', value: 'triangle', label: 'Triangle', title: 'Calm, with a broad base; upside down a V' },
  { group: 'Arrangements', value: 'corner', label: 'L-shape', title: 'Something tall on a broad ground' },
  { group: 'Arrangements', value: 'open', label: 'C-shape', title: 'Surrounds the subject, open to one side' },
  { group: 'Arrangements', value: 'circle', label: 'Circle', title: 'All stands around the middle' },
  { group: 'Arrangements', value: 'tunnel', label: 'Tunnel', title: 'A frame in the picture leads into the depth' },
  { group: 'Arrangements', value: 'unequal', label: 'Large and small', title: 'A small thing far out balances a large one' },
  { group: 'Arrangements', value: 'pair', label: 'Two alike', title: 'The same weight on both sides' },
];
export const MIRRORS = [
  { value: 'off', label: 'Off', title: 'The guide as it is' },
  { value: 'x', label: 'Left–right', title: 'Left and right are swapped' },
  { value: 'y', label: 'Top–bottom', title: 'Top and bottom are swapped' },
  { value: 'both', label: 'Both', title: 'Both are swapped: half a turn' },
];
const GOLDEN = (Math.sqrt(5) - 1) / 2;
const TURNS = 8; // quarters of the spiral; further ones are too small to see
const STEPS = 16; // pieces of a quarter

/** A part of an ellipse. @param {number} cx @param {number} cy @param {number} rx @param {number} ry @param {number} from degrees, clockwise from the right @param {number} to @param {number} steps @returns {Point[]} */
const arc = (cx, cy, rx, ry, from, to, steps) => Array.from({ length: steps + 1 }, (_, k) => {
  const t = (from + (to - from) * k / steps) * Math.PI / 180;
  return [cx + rx * Math.cos(t), cy + ry * Math.sin(t)];
});

/** Quarters of ellipses, each in 61.8 % of what is left of the frame, first on the left, and the lines that cut these pieces off. @returns {{line: Point[], cuts: Point[][]}} */
function spiral() {
  /** @type {Point[]} */ const line = [];
  /** @type {Point[][]} */ const cuts = [];
  let x = 0, y = 0, w = 1, h = 1; // what is left
  for (let i = 0; i < TURNS; i++) {
    const side = i % 4, wide = side % 2 ? w : w * GOLDEN, high = side % 2 ? h * GOLDEN : h;
    // the middle of the ellipse is the corner of the piece that points to the rest
    const cx = side === 0 ? x + wide : side === 1 ? x : side === 2 ? x + w - wide : x + w, cy = side === 0 || side === 1 ? y + high : side === 2 ? y : y + h - high;
    line.push(...arc(cx, cy, wide, high, 180 + 90 * i, 270 + 90 * i, STEPS).slice(line.length ? 1 : 0));
    cuts.push(side % 2 ? [[x, cy], [x + w, cy]] : [[cx, y], [cx, y + h]]);
    if (side === 0) x += wide;
    if (side === 1) y += high;
    if (side % 2) h -= high; else w -= wide;
  }
  return { line, cuts };
}

/** Two lines each way. @param {number} t @returns {Point[][]} */
const grid = (t) => [t, 1 - t].flatMap((v) => /** @type {Point[][]} */ ([[[v, 0], [v, 1]], [[0, v], [1, v]]]));

/** A diagonal and the lines at a right angle to it from the other corners, on to the edge of the frame. @param {number} ratio @returns {Point[][]} */
function goldenTriangles(ratio) {
  const [u, v] = ratio > 1 ? [1 / ratio ** 2, 1] : [1, ratio ** 2]; // where the line from the upper left corner ends
  return [[[0, 1], [1, 0]], [[0, 0], [u, v]], [[1, 1], [1 - u, 1 - v]]];
}

/** Rays from the middle to the edge of the frame, with the same angle between them. @param {number} ratio @returns {Point[][]} */
const rays = (ratio) => Array.from({ length: 8 }, (_, k) => {
  const x = Math.cos(k * Math.PI / 8) / ratio, y = Math.sin(k * Math.PI / 8), t = 0.5 / Math.max(Math.abs(x), Math.abs(y));
  return [[0.5 - t * x, 0.5 - t * y], [0.5 + t * x, 0.5 + t * y]];
});

/** @param {number} x0 @param {number} y0 @param {number} x1 @param {number} y1 @returns {Point[]} */
const box = (x0, y0, x1, y1) => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]];

/** A round arc about the middle, 80 % of the shorter side wide. @param {number} ratio @param {number} from @param {number} to @returns {Point[]} */
const round = (ratio, from, to) => arc(0.5, 0.5, 0.4 * Math.min(1, 1 / ratio), 0.4 * Math.min(1, ratio), from, to, 4 * STEPS);

const SPIRAL = spiral();
/** The lines of each guide in a frame of a certain width / height. */
const FIGURES = /** @type {Record<string, (ratio: number) => Point[][]>} */ ({
  thirds: (ratio) => [...grid(1 / 3), ...[[1, 1], [2, 1], [1, 2], [2, 2]].map(([u, v]) => arc(u / 3, v / 3, 0.02 * Math.min(1, 1 / ratio), 0.02 * Math.min(1, ratio), 0, 360, STEPS))],
  section: () => grid(GOLDEN),
  spiral: () => [SPIRAL.line],
  pieces: () => SPIRAL.cuts,
  diagonals: () => [[[0, 0], [1, 1]], [[1, 0], [0, 1]]],
  golden: goldenTriangles,
  triangle: () => [[[0, 1], [0.5, 0], [1, 1], [0, 1]]],
  cross: () => [[[0.5, 0], [0.5, 1]], [[0, 0.5], [1, 0.5]]],
  curve: () => [[...arc(0.5, 0.3, 0.28, 0.2, -30, -270, 3 * STEPS), ...arc(0.5, 0.7, 0.28, 0.2, -90, 150, 3 * STEPS).slice(1)]],
  corner: () => [[[0.2, 0.1], [0.2, 0.8], [0.9, 0.8]]],
  circle: (ratio) => [round(ratio, 0, 360)],
  open: (ratio) => [round(ratio, 45, 315)],
  diagonal: () => [[[0, 0], [1, 1]]],
  crossing: () => [[[0, 0.58], [1, 0.04]], [[0, 0], [5 / 6, 1]]],
  radial: rays,
  tunnel: () => [box(0.12, 0.12, 0.88, 0.88), box(0.37, 0.37, 0.63, 0.63), ...[[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => /** @type {Point[]} */ ([[0.12 + 0.76 * x, 0.12 + 0.76 * y], [0.37 + 0.26 * x, 0.37 + 0.26 * y]]))],
  unequal: () => [box(0.12, 0.14, 0.42, 0.86), box(0.76, 0.66, 0.88, 0.86)],
  pair: () => [box(0.12, 0.3, 0.38, 0.86), box(0.62, 0.3, 0.88, 0.86)],
});
/** What a guide looks like when it is mirrored, as the simplest way with the same result; the guides that are not here always look the same. */
const LOOKS = /** @type {Record<string, Record<string, string>>} */ ({
  spiral: { off: 'off', x: 'x', y: 'y', both: 'both' },
  pieces: { off: 'off', x: 'x', y: 'y', both: 'both' },
  corner: { off: 'off', x: 'x', y: 'y', both: 'both' },
  crossing: { off: 'off', x: 'x', y: 'y', both: 'both' },
  unequal: { off: 'off', x: 'x', y: 'y', both: 'both' },
  triangle: { off: 'off', x: 'off', y: 'y', both: 'y' },
  pair: { off: 'off', x: 'off', y: 'y', both: 'y' },
  open: { off: 'off', x: 'x', y: 'off', both: 'x' },
  diagonal: { off: 'off', x: 'x', y: 'x', both: 'off' },
  golden: { off: 'off', x: 'x', y: 'x', both: 'off' },
  curve: { off: 'off', x: 'x', y: 'x', both: 'off' },
});

/** The lines of the chosen guides. @param {string[]} guides @param {Record<string, string>} mirrors one of `MIRRORS` for each guide that is mirrored @param {number} ratio width / height of the frame @returns {Point[][]} */
export const guideLines = (guides, mirrors, ratio) => guides.flatMap((g) => {
  const x = mirrors[g] === 'x' || mirrors[g] === 'both', y = mirrors[g] === 'y' || mirrors[g] === 'both';
  return FIGURES[g](ratio).map((line) => line.map(([u, v]) => /** @type {Point} */ ([x ? 1 - u : u, y ? 1 - v : v])));
});

/** The ways of mirroring that look different with this guide. @param {string | undefined} guide */
export const mirrorsFor = (guide) => MIRRORS.filter((m) => m.value === 'off' || LOOKS[guide || '']?.[m.value] === m.value);

/** Guides of a saved record or the last visit, in the order in which they were switched on, and how they are mirrored; what is unknown is dropped.
 * @param {any} data @returns {{guides: string[], mirrors: Record<string, string>}} */
export function readGuides(data) {
  /** @type {Record<string, string>} */ const mirrors = {};
  for (const { value } of GUIDES) {
    const m = data?.mirrors?.[value];
    if (m !== 'off' && mirrorsFor(value).some((o) => o.value === m)) mirrors[value] = m;
  }
  const guides = Array.isArray(data?.guides) ? data.guides.filter((/** @type {any} */ g, /** @type {number} */ i) => GUIDES.some((o) => o.value === g) && data.guides.indexOf(g) === i) : [];
  return { guides, mirrors };
}
