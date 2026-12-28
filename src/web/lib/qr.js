// @ts-check
/* A QR code encoder (ISO/IEC 18004), for the address on the home screen (plan 38). Own code, because the pages run
 * without a build and have no runtime dependencies. Only what an address needs: byte mode (UTF-8), versions 1 to 10.
 * Drawing is up to the caller.
 */

/** @typedef {'L' | 'M' | 'Q' | 'H'} Level error correction: about 7, 15, 25, 30 % of the code may be damaged */
/** @typedef {{size: number, version: number, level: Level, mask: number, modules: boolean[][]}} QR `modules[y][x]`, true = dark, without the quiet zone */

/** Per version 1 to 10: error correction bytes of each block, and the number of blocks. @type {Record<Level, {ecc: number[], blocks: number[]}>} */
const TABLE = {
  L: { ecc: [7, 10, 15, 20, 26, 18, 20, 24, 30, 18], blocks: [1, 1, 1, 1, 1, 2, 2, 2, 2, 4] },
  M: { ecc: [10, 16, 26, 18, 24, 16, 18, 22, 22, 26], blocks: [1, 1, 1, 2, 2, 4, 4, 4, 5, 5] },
  Q: { ecc: [13, 22, 18, 26, 18, 24, 18, 22, 20, 24], blocks: [1, 1, 2, 2, 4, 4, 6, 6, 8, 8] },
  H: { ecc: [17, 28, 22, 16, 22, 28, 26, 26, 24, 28], blocks: [1, 1, 2, 4, 4, 4, 5, 6, 8, 8] },
};
/** The two bits of each level in the format information. */
const LEVEL_BITS = { L: 1, M: 0, Q: 3, H: 2 };
const MAX_VERSION = 10;

/** Centres of the alignment patterns, in both directions. @param {number} version @returns {number[]} */
function alignmentCentres(version) {
  if (version === 1) return [];
  const last = version * 4 + 10;
  return version < 7 ? [6, last] : [6, last / 2 + 3, last];
}

/** Bytes of a version that hold data or error correction. @param {number} version */
function totalBytes(version) {
  let bits = (16 * version + 128) * version + 64; // all modules without the finder, timing and format ones
  if (version > 1) {
    const n = alignmentCentres(version).length;
    bits -= (25 * n - 10) * n - 55;
    if (version > 6) bits -= 36; // version information
  }
  return bits >> 3;
}

/** @param {number} version @param {Level} level */
const dataBytes = (version, level) => totalBytes(version) - TABLE[level].ecc[version - 1] * TABLE[level].blocks[version - 1];

/** The longest text in bytes: 4 bits for the mode, 8 or (from version 10) 16 for the length. @param {number} version @param {Level} level */
const capacity = (version, level) => dataBytes(version, level) - (version < 10 ? 2 : 3);

/** Product in the field GF(2^8) of the standard. @param {number} a @param {number} b */
function multiply(a, b) {
  let r = 0;
  for (let i = 7; i >= 0; i--) {
    r = (r << 1) ^ ((r >> 7) * 0x11d);
    if ((b >> i) & 1) r ^= a;
  }
  return r;
}

/** Reed-Solomon error correction bytes. @param {number[]} data @param {number} count @returns {number[]} */
function errorCorrection(data, count) {
  // the generator polynomial (x - 1)(x - 2)(x - 4)…, without its leading 1
  const generator = new Array(count).fill(0);
  generator[count - 1] = 1;
  for (let i = 0, root = 1; i < count; i++, root = multiply(root, 2)) {
    for (let j = 0; j < count; j++) generator[j] = multiply(generator[j], root) ^ (generator[j + 1] || 0);
  }
  // the remainder of the division
  const rest = new Array(count).fill(0);
  for (const byte of data) {
    const factor = byte ^ /** @type {number} */ (rest.shift());
    rest.push(0);
    for (let j = 0; j < count; j++) rest[j] ^= multiply(generator[j], factor);
  }
  return rest;
}

/** The text as data bytes with padding, split into blocks, each with its error correction, interleaved.
 * @param {Uint8Array} text @param {number} version @param {Level} level @returns {number[]} */
function codewords(text, version, level) {
  /** @type {number[]} */ const bits = [];
  const put = (/** @type {number} */ value, /** @type {number} */ n) => { for (let i = n - 1; i >= 0; i--) bits.push((value >> i) & 1); };
  put(4, 4); // byte mode
  put(text.length, version < 10 ? 8 : 16);
  for (const b of text) put(b, 8);
  put(0, 4); // end; with it the length is always a whole number of bytes
  /** @type {number[]} */ const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0xec; data.length < dataBytes(version, level); pad ^= 0xec ^ 0x11) data.push(pad);

  // the first blocks are one byte shorter if it does not come out even
  const count = TABLE[level].blocks[version - 1], ecc = TABLE[level].ecc[version - 1];
  const short = Math.floor(data.length / count), longer = data.length % count;
  const blocks = [];
  for (let i = 0, at = 0; i < count; i++) {
    const n = short + (i >= count - longer ? 1 : 0);
    blocks.push(data.slice(at, at += n));
  }
  const checks = blocks.map((b) => errorCorrection(b, ecc));
  /** @type {number[]} */ const out = [];
  for (let i = 0; i <= short; i++) for (const b of blocks) if (i < b.length) out.push(b[i]);
  for (let i = 0; i < ecc; i++) for (const c of checks) out.push(c[i]);
  return out;
}

/** `value` followed by its BCH check bits. @param {number} value @param {number} generator @param {number} n number of check bits */
function withCheck(value, generator, n) {
  let rest = value;
  for (let i = 0; i < n; i++) rest = (rest << 1) ^ ((rest >> (n - 1)) * generator);
  return (value << n) | rest;
}

/** The 15 bits of the format information. @param {Level} level @param {number} mask */
const formatBits = (level, mask) => withCheck((LEVEL_BITS[level] << 3) | mask, 0x537, 10) ^ 0x5412;

/** Which modules each mask inverts. @type {((x: number, y: number) => boolean)[]} */
const MASKS = [
  (x, y) => (x + y) % 2 === 0,
  (x, y) => y % 2 === 0,
  (x) => x % 3 === 0,
  (x, y) => (x + y) % 3 === 0,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0,
  (x, y) => (x * y) % 2 + (x * y) % 3 === 0,
  (x, y) => ((x * y) % 2 + (x * y) % 3) % 2 === 0,
  (x, y) => ((x + y) % 2 + (x * y) % 3) % 2 === 0,
];

/** How hard a pattern is to read: long runs, 2 × 2 areas, shapes like a finder, too dark or too light. @param {boolean[][]} m */
function penalty(m) {
  const n = m.length;
  let sum = 0, dark = 0;
  for (let y = 0; y < n; y++) {
    let row = '', column = '';
    for (let x = 0; x < n; x++) {
      row += m[y][x] ? '1' : '0';
      column += m[x][y] ? '1' : '0';
      if (m[y][x]) dark++;
      if (x && y && m[y][x] === m[y - 1][x] && m[y][x] === m[y][x - 1] && m[y][x] === m[y - 1][x - 1]) sum += 3;
    }
    for (const line of [row, column]) {
      for (const run of line.match(/0{5,}|1{5,}/g) || []) sum += run.length - 2;
      sum += 40 * [...line.matchAll(/(?=10111010000|00001011101)/g)].length;
    }
  }
  return sum + 10 * Math.floor(Math.abs(dark * 20 - n * n * 10) / (n * n));
}

/**
 * Encode a text with the given level, in the smallest version that holds it.
 * Flow: version, fixed patterns, data in zigzag, the mask with the least penalty, format information.
 * @param {string} text @param {Level} level @returns {QR | null} null: too long
 */
function encode(text, level) {
  // 1. The smallest version.
  const bytes = new TextEncoder().encode(text);
  let version = 1;
  while (version <= MAX_VERSION && capacity(version, level) < bytes.length) version++;
  if (version > MAX_VERSION) return null;
  const size = version * 4 + 17;

  // 2. The fixed patterns; `fixed` keeps the data away from them.
  const grid = () => Array.from({ length: size }, () => new Array(size).fill(false));
  /** @type {boolean[][]} */ const modules = grid();
  /** @type {boolean[][]} */ const fixed = grid();
  const set = (/** @type {number} */ x, /** @type {number} */ y, /** @type {boolean} */ on) => {
    if (x < 0 || y < 0 || x >= size || y >= size) return;
    modules[y][x] = on;
    fixed[y][x] = true;
  };
  for (let i = 0; i < size; i++) { set(i, 6, i % 2 === 0); set(6, i, i % 2 === 0); } // timing
  const square = (/** @type {number} */ cx, /** @type {number} */ cy, /** @type {number} */ r, /** @type {number[]} */ light) => {
    for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) set(cx + dx, cy + dy, !light.includes(Math.max(Math.abs(dx), Math.abs(dy))));
  };
  for (const [x, y] of [[3, 3], [size - 4, 3], [3, size - 4]]) square(x, y, 4, [2, 4]); // finders with their light border
  const centres = alignmentCentres(version), last = centres[centres.length - 1];
  for (const x of centres) for (const y of centres) {
    if ((x === 6 && y === 6) || (x === 6 && y === last) || (x === last && y === 6)) continue; // a finder is there
    square(x, y, 2, [1]);
  }
  if (version >= 7) {
    const bits = withCheck(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const a = size - 11 + (i % 3), b = Math.floor(i / 3), on = ((bits >> i) & 1) === 1;
      set(a, b, on);
      set(b, a, on);
    }
  }
  const putFormat = (/** @type {number} */ mask) => {
    const bits = formatBits(level, mask), bit = (/** @type {number} */ i) => ((bits >> i) & 1) === 1;
    for (let i = 0; i < 15; i++) {
      // around the finder at the top left, without the timing lines
      if (i < 8) set(8, i < 6 ? i : i + 1, bit(i));
      else set(i === 8 ? 7 : 14 - i, 8, bit(i));
      // the copy: below the finder at the top right, and beside the one at the bottom left
      if (i < 8) set(size - 1 - i, 8, bit(i));
      else set(8, size - 15 + i, bit(i));
    }
    set(8, size - 8, true); // always dark
  };
  putFormat(0); // reserves the place

  // 3. The data in columns of two, from the right, up and down in turn; column 6 is the timing line.
  const data = codewords(bytes, version, level);
  let at = 0, up = true;
  for (let right = size - 1; right >= 1; right -= 2, up = !up) {
    if (right === 6) right = 5;
    for (let i = 0; i < size; i++) {
      const y = up ? size - 1 - i : i;
      for (const x of [right, right - 1]) {
        if (fixed[y][x]) continue;
        modules[y][x] = (((data[at >> 3] || 0) >> (7 - (at & 7))) & 1) === 1; // a few bits may be left over: light
        at++;
      }
    }
  }

  // 4. The mask with the least penalty.
  const invert = (/** @type {number} */ mask) => {
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (!fixed[y][x] && MASKS[mask](x, y)) modules[y][x] = !modules[y][x];
  };
  let best = 0, least = Infinity;
  for (let mask = 0; mask < MASKS.length; mask++) {
    invert(mask);
    putFormat(mask);
    const p = penalty(modules);
    if (p < least) { least = p; best = mask; }
    invert(mask); // back
  }
  invert(best);
  putFormat(best);
  return { size, version, level, mask: best, modules };
}

/** Encode with the strongest error correction that fits (up to 119, 151, 213, 271 bytes). @param {string} text @returns {QR | null} null: too long */
function encodeQR(text) {
  return encode(text, 'H') || encode(text, 'Q') || encode(text, 'M') || encode(text, 'L');
}

export { capacity, encode, encodeQR, errorCorrection, formatBits };
