// @ts-check
/* ZIP files without a library: written uncompressed, as pictures are compressed already; read also deflated, as somebody may
 * have packed the folder again. The simple format only: up to 4 GB and 65,535 files, no encryption. No DOM.
 */
import { crc32 } from './warp.js';

const LOCAL = 0x04034b50, CENTRAL = 0x02014b50, END = 0x06054b50; // signatures
const LARGEST = 0xfffffffe, MOST = 0xfffe; // the next values mean "see the 64 bit fields"
const UTF8 = 0x0800; // flag: the names are UTF-8

class ZipTooLarge extends Error {
  constructor() { super('more than 4 GB'); this.name = 'ZipTooLarge'; }
}

/** Date and time as DOS had them. @param {Date} d */
const dosTime = (d) => (((Math.max(1980, d.getFullYear()) - 1980) << 25 | (d.getMonth() + 1) << 21 | d.getDate() << 16 | d.getHours() << 11 | d.getMinutes() << 5 | d.getSeconds() >> 1) >>> 0);

/** Little-endian fields. @param {[number, 2 | 4][]} fields value, bytes */
function header(fields) {
  const out = new DataView(new ArrayBuffer(fields.reduce((n, [, size]) => n + size, 0)));
  let at = 0;
  for (const [value, size] of fields) { if (size === 2) out.setUint16(at, value, true); else out.setUint32(at, value, true); at += size; }
  return out;
}

/**
 * Collects files for a ZIP. Each is read once for its checksum, one after the other; the ZIP refers to them, so they are
 * not all in the memory. @param {Date} [now]
 */
function createZip(now = new Date()) {
  /** @type {BlobPart[]} */ const parts = [], /** @type {BlobPart[]} */ central = [];
  let at = 0, listed = 0, count = 0;
  const time = dosTime(now);
  return {
    /** @param {string} path with / @param {Blob} blob */
    async add(path, blob) {
      const name = new TextEncoder().encode(path), sum = crc32(new Uint8Array(await blob.arrayBuffer()));
      const next = at + 30 + name.length + blob.size;
      if (next + listed + 46 + name.length + 22 > LARGEST || count >= MOST) throw new ZipTooLarge();
      /** @type {[number, 2 | 4][]} */ const both = [[20, 2], [UTF8, 2], [0, 2], [time, 4], [sum, 4], [blob.size, 4], [blob.size, 4], [name.length, 2], [0, 2]];
      parts.push(header([[LOCAL, 4], ...both]), name, blob);
      central.push(header([[CENTRAL, 4], [20, 2], ...both, [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]]), name);
      at = next;
      listed += 46 + name.length;
      count++;
    },
    finish: () => new Blob([...parts, ...central, header([[END, 4], [0, 2], [0, 2], [count, 2], [count, 2], [listed, 4], [at, 4], [0, 2]])], { type: 'application/zip' }),
  };
}

/** @param {Blob} blob @param {number} start @param {number} size */
const view = async (blob, start, size) => new DataView(await blob.slice(start, start + size).arrayBuffer());

/** @param {Blob} packed @param {number} size what it has to be: a damaged or malicious file must not fill the memory */
async function inflate(packed, size) {
  const reader = packed.stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
  /** @type {BlobPart[]} */ const parts = [];
  let n = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    n += value.length;
    if (n > size) { await reader.cancel(); break; }
    parts.push(value);
  }
  if (n !== size) throw new Error('a file in the ZIP is damaged');
  return new Blob(parts);
}

/**
 * The files of a ZIP, by path; each is read when it is asked for. Checksums are not looked at: the pictures of a backup have
 * their hash. @param {Blob} zip @returns {Promise<Map<string, {size: number, read: () => Promise<Blob>}>>} rejects what is no ZIP
 */
async function readZip(zip) {
  // The list is at the end, before a comment of any length
  const tail = Math.min(zip.size, 22 + 0xffff), last = await view(zip, zip.size - tail, tail);
  let end = tail - 22;
  while (end >= 0 && last.getUint32(end, true) !== END) end--;
  if (end < 0) throw new Error('not a ZIP file');
  const count = last.getUint16(end + 10, true), size = last.getUint32(end + 12, true), start = last.getUint32(end + 16, true);
  if (count > MOST || start > LARGEST) throw new ZipTooLarge();

  /** @type {Map<string, {size: number, read: () => Promise<Blob>}>} */ const files = new Map();
  const list = await view(zip, start, size);
  let at = 0;
  for (let i = 0; i < count; i++) {
    if (at + 46 > list.byteLength || list.getUint32(at, true) !== CENTRAL) throw new Error('the ZIP file is damaged');
    const flags = list.getUint16(at + 8, true), method = list.getUint16(at + 10, true), packed = list.getUint32(at + 20, true), full = list.getUint32(at + 24, true);
    const long = list.getUint16(at + 28, true), offset = list.getUint32(at + 42, true);
    const path = new TextDecoder().decode(new Uint8Array(list.buffer, at + 46, long));
    at += 46 + long + list.getUint16(at + 30, true) + list.getUint16(at + 32, true);
    if (path.endsWith('/')) continue; // a folder
    files.set(path, { size: full, async read() {
      if (flags & 1 || (method !== 0 && method !== 8)) throw new Error('a file in the ZIP is encrypted or packed in an unknown way');
      const own = await view(zip, offset, 30), data = offset + 30 + own.getUint16(26, true) + own.getUint16(28, true);
      const blob = zip.slice(data, data + packed);
      return method ? inflate(blob, full) : blob;
    } });
  }
  return files;
}

export { createZip, readZip, ZipTooLarge };
