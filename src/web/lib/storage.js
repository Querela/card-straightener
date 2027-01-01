// @ts-check
/* Persistence and the optional Python bridge.
 * The top level touches no browser API (node tests load this file); localStorage,
 * fetch, crypto and timers are only used inside functions called at runtime.
 */
/** Which card of a photo the detection gives (plan 20): rank (1 = primary), single card mode, outlines compared with the known designs (plan 59), official cards only (plan 43). @typedef {{card?: number, single?: boolean, check?: boolean, official?: boolean}} Choice */

// ==========================================================================
// Section: hashing — SHA-256 of the image file bytes
// ==========================================================================

/* Plain JS fallback: crypto.subtle only exists in secure contexts (https, localhost),
 * not on a phone that opens the picker via http://<lan-ip>. */
const K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

/** @param {Uint8Array} bytes @returns {string} hex digest */
function sha256Fallback(bytes) {
  const n = bytes.length;
  const total = Math.ceil((n + 9) / 64) * 64;
  const buf = new Uint8Array(total);
  buf.set(bytes);
  buf[n] = 0x80;
  const view = new DataView(buf.buffer);
  view.setUint32(total - 8, Math.floor(n / 0x20000000)); // bit length, high word
  view.setUint32(total - 4, (n << 3) >>> 0); // bit length, low word
  const h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
  const w = new Uint32Array(64);
  const rotr = (/** @type {number} */ x, /** @type {number} */ r) => (x >>> r) | (x << (32 - r));
  for (let off = 0; off < total; off += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getUint32(off + 4 * i);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (hh + S1 + ch + K[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
  }
  return Array.from(h, (v) => v.toString(16).padStart(8, '0')).join('');
}

/** @param {ArrayBuffer} buffer @returns {Promise<string>} */
async function sha256(buffer) {
  const subtle = globalThis.crypto && globalThis.crypto.subtle;
  if (subtle) {
    const digest = await subtle.digest('SHA-256', buffer);
    return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
  }
  return sha256Fallback(new Uint8Array(buffer));
}

// ==========================================================================
// Section: local store — autosave of picks per image hash (localStorage)
// ==========================================================================

const PREFIX = 'cs-picker:';

/**
 * The autosave key of the picks of one card (plan 22): card 1 under the image hash (as before,
 * so older autosaves still load), another saved card under hash#N, a new card under hash#new.
 * @param {string} sha @param {number | null} card the saved card being edited, null: a new card
 */
function localKey(sha, card) {
  return card === 1 ? sha : `${sha}#${card === null ? 'new' : card}`;
}

/** @param {string} sha the image hash, or a `localKey` @returns {{points: any, pinned: any, savedAt: string, name: string, card?: number | null} | null} */
function loadLocal(sha) {
  try {
    const raw = globalThis.localStorage && localStorage.getItem(PREFIX + sha);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

/** @param {string} sha the image hash, or a `localKey` @param {string} name @param {{points: any, pinned: any, card?: number | null, quad?: number[][]}} picks quad: the outline they give, if they give one @param {string} [savedAt] */
function saveLocal(sha, name, picks, savedAt) {
  try {
    localStorage.setItem(PREFIX + sha, JSON.stringify({ ...picks, name, savedAt: savedAt || new Date().toISOString() }));
  } catch {
    /* storage full or disabled: autosave is best effort */
  }
}

/** @param {string} sha */
function removeLocal(sha) {
  try { localStorage.removeItem(PREFIX + sha); } catch { /* ignore */ }
}

/** Where card info keeps the corrected boxes of all pictures, by hash (info/edits.js). */
const INFO_EDITS = 'cs.info.edits';

/** The corrections of a picture on the card info page, as stored: unchecked. @param {string} sha @returns {any} */
function loadInfoEdits(sha) {
  try { return JSON.parse(localStorage.getItem(INFO_EDITS) || '{}')?.[sha] ?? null; } catch { return null; }
}

/** Keep corrections for a picture; null: none. @param {string} sha @param {any} edits */
function saveInfoEdits(sha, edits) {
  try {
    const { [sha]: _, ...others } = JSON.parse(localStorage.getItem(INFO_EDITS) || '{}') || {};
    localStorage.setItem(INFO_EDITS, JSON.stringify(edits ? { ...others, [sha]: edits } : others));
  } catch { /* full or disabled: best effort */ }
}

/** Which card the user says a picture is, by hash (info/answer.js). */
const INFO_ANSWERS = 'cs.info.answers';
const ANSWERS_KEPT = 2000; // pictures, the newest last

/** As stored: unchecked. @param {string} sha @returns {any} */
function loadInfoAnswer(sha) {
  try { return JSON.parse(localStorage.getItem(INFO_ANSWERS) || '{}')?.[sha] ?? null; } catch { return null; }
}

/** @param {string} sha @param {any} answer null: none @returns {boolean} whether it could be kept */
function saveInfoAnswer(sha, answer) {
  try {
    const { [sha]: _, ...others } = JSON.parse(localStorage.getItem(INFO_ANSWERS) || '{}') || {};
    localStorage.setItem(INFO_ANSWERS, JSON.stringify(Object.fromEntries([...Object.entries(others), ...(answer ? [[sha, answer]] : [])].slice(-ANSWERS_KEPT))));
    return true;
  } catch { return false; }
}

/** Number of points in stored picks. @param {any} picks */
function countPoints(picks) {
  if (!picks || !picks.points) return 0;
  return Object.values(picks.points).reduce((n, pts) => n + (/** @type {any[]} */ (pts)).length, 0);
}

// ==========================================================================
// Section: back-off — reconnect schedule of the bridge client
// ==========================================================================

const FAST_RETRIES = [1000, 2000, 5000, 10000, 20000]; // ms after the 1st..5th failure
const SLOW_RETRY = 5 * 60 * 1000;
const HEARTBEAT = 30 * 1000;
const STEP_MS = 300; // between two questions for the running step; the steps take about a second

/** Delay before the next ping after `failures` consecutive failures (0 = connected).
 * @param {number} failures */
function nextDelay(failures) {
  if (failures <= 0) return HEARTBEAT;
  return failures <= FAST_RETRIES.length ? FAST_RETRIES[failures - 1] : SLOW_RETRY;
}

/** @param {number} failures @returns {'connected' | 'reconnecting' | 'offline'} */
function statusFor(failures) {
  if (failures <= 0) return 'connected';
  return failures <= FAST_RETRIES.length ? 'reconnecting' : 'offline';
}

// ==========================================================================
// Section: bridge client — API calls and connection status
// ==========================================================================

/**
 * @param {{onStatus: (s: {status: string, lastCheck: number, failures: number}) => void, base?: string}} opts
 */
function createBridge(opts) {
  const isHttp = typeof location !== 'undefined' && /^https?:$/.test(location.protocol);
  const base = opts.base ?? '';
  /* Static mode: no backend at this origin (GitHub Pages, vite preview, any static server). Set for good
   * by the first ping that gets an answer which is not the bridge's: an HTTP error (404) or a page
   * instead of its JSON. A network error is a stopped bridge instead (reconnecting / offline). A page
   * that a service worker controls is the installable build, which never runs beside the bridge (it
   * serves the unbuilt source, without a service worker): static from the start, also offline. */
  let isStatic = !isHttp || !!(typeof navigator !== 'undefined' && navigator.serviceWorker && navigator.serviceWorker.controller);
  let everConnected = false;
  let failures = isHttp ? 1 : 0; // unknown until the first ping
  /** @type {ReturnType<typeof setTimeout> | null} */
  let timer = null;
  /** @type {Promise<boolean> | null} */
  let inflight = null;
  let lastCheck = 0;

  function report() {
    opts.onStatus({ status: isStatic ? 'static' : statusFor(failures), lastCheck, failures });
  }

  function schedule() {
    if (timer) clearTimeout(timer);
    timer = null;
    if (isStatic || (typeof document !== 'undefined' && document.hidden)) return;
    timer = setTimeout(() => { check(); }, nextDelay(failures));
  }

  /** @param {boolean} ok */
  function record(ok) {
    lastCheck = Date.now();
    failures = ok ? 0 : failures + 1;
    report();
    schedule();
  }

  /** Ping now (deduplicated); resolves to whether the bridge answered. @returns {Promise<boolean>} */
  function check() {
    if (isStatic) { report(); return Promise.resolve(false); }
    if (inflight) return inflight;
    inflight = fetch(base + '/api/ping', { cache: 'no-store' })
      .then(async (r) => {
        const data = r.ok ? await r.json().catch(() => null) : null;
        if (data && data.ok === true) return true;
        if (!everConnected) isStatic = true; // a server answers, but not the bridge
        return false;
      }, () => false)
      .then((ok) => { inflight = null; if (ok) everConnected = true; record(ok); return ok; });
    return inflight;
  }

  /**
   * API request; a network failure counts as a failed ping.
   * @param {string} path @param {RequestInit} [init] @returns {Promise<Response>}
   */
  async function request(path, init) {
    if (isStatic) throw new Error('no backend: open the picker via card-straightener webapp');
    let res;
    try {
      res = await fetch(base + path, { cache: 'no-store', ...init });
    } catch (err) {
      record(false);
      throw new Error('backend not reachable');
    }
    if (failures !== 0) record(true);
    else lastCheck = Date.now();
    return res;
  }

  /** @param {string} path @returns {Promise<any>} */
  async function getJSON(path) {
    const res = await request(path);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  /** @param {string} path @returns {Promise<Blob>} */
  async function getBlob(path) {
    const res = await request(path);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return res.blob();
  }

  /** Send a picture's bytes; the bridge stores it for detection. @param {Blob} blob @param {string} name */
  async function upload(blob, name) {
    const res = await request('/api/upload', { method: 'POST', body: blob,
      headers: { 'Content-Type': 'application/octet-stream', 'X-Filename': encodeURIComponent(name || '') } });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  /** @param {string} path @param {any} body */
  const post = (path, body) => request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

  /** @param {string} path @param {any} body @returns {Promise<any>} */
  async function postJSON(path, body) {
    const res = await post(path, body);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  /** What the backend does for a picture now ('' = not known); null when that cannot be asked. Never counts as a lost connection. @param {string} path @returns {Promise<string | null>} */
  async function step(path) {
    try {
      const res = await fetch(`${base}/api/step?path=${encodeURIComponent(path)}`, { cache: 'no-store' });
      return res.ok ? String((await res.json()).step || '') : null;
    } catch { return null; /* the work itself reports the error */ }
  }

  /**
   * Ask for the step again and again while a request works on a picture, as its answer comes only at the end.
   * @param {string} path @param {() => boolean} running @param {(step: string) => void} onStep a new step
   */
  async function followSteps(path, running, onStep) {
    for (let last = '';;) {
      await new Promise((resolve) => setTimeout(resolve, STEP_MS));
      const now = running() ? await step(path) : null;
      if (now === null || !running()) return;
      if (now && now !== last) onStep(now);
      last = now;
    }
  }

  /** The line art of a flat card as a file: `picture` (PNG) or `svg`. @param {any} payload @returns {Promise<Blob>} */
  async function lineartFile(payload) {
    const res = await post('/api/lineart', payload);
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || `HTTP ${res.status}`);
    return res.blob();
  }

  function start() {
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', () => {
        if (document.hidden) schedule(); // clears the timer while hidden
        else check();
      });
    }
    report();
    return check();
  }

  const q = encodeURIComponent;
  /** The card asked for (plan 20): &card=N beyond the first, &single=1 in single card mode, &official=1 for the known designs, &check=1 or 0 to compare outlines with them or not. @param {Choice} [c] */
  const cq = (c) => `${c && c.single ? '&single=1' : ''}${c && c.official ? '&official=1' : ''}${c && typeof c.check === 'boolean' ? `&check=${c.check ? 1 : 0}` : ''}${c && c.card && c.card > 1 ? `&card=${c.card}` : ''}`;
  return {
    start,
    check,
    /** False in static mode (no backend at this origin); true while unknown (before the first ping). */
    get available() { return !isStatic; },
    get connected() { return !isStatic && failures === 0; },
    images: () => getJSON('/api/images'),
    picks: (/** @type {string} */ sha) => getJSON(`/api/picks?sha256=${q(sha)}`),
    image: (/** @type {string} */ path) => getBlob(`/api/image?path=${q(path)}`),
    detect: (/** @type {string} */ path, /** @type {Choice | undefined} */ c) => getJSON(`/api/detect?path=${q(path)}${cq(c)}`),
    followSteps,
    outline: (/** @type {string} */ path, /** @type {Choice | undefined} */ c) => getJSON(`/api/outline?path=${q(path)}${cq(c)}`),
    layerURL: (/** @type {string} */ path, /** @type {string} */ name, /** @type {Choice | undefined} */ c) => `${base}/api/layer?path=${q(path)}&name=${q(name)}${cq(c)}`,
    layer: (/** @type {string} */ path, /** @type {string} */ name, /** @type {Choice | undefined} */ c) => getBlob(`/api/layer?path=${q(path)}&name=${q(name)}${cq(c)}`),
    save: (/** @type {any} */ payload) => postJSON('/api/save', payload),
    remove: (/** @type {string} */ path, /** @type {number} */ card) => postJSON('/api/remove', { path, card }),
    upload,
    info: (/** @type {string} */ path) => postJSON('/api/info', { path }),
    keepBoxes: (/** @type {any} */ payload) => postJSON('/api/info-boxes', payload),
    keptBoxes: (/** @type {string} */ sha) => getJSON(`/api/info-boxes?sha256=${q(sha)}`),
    lineart: (/** @type {any} */ payload) => postJSON('/api/lineart', payload),
    lineartFile,
    palettes: () => getJSON('/api/palettes'),
  };
}

/** Default address of card-straightener webapp. */
const LOCAL_BRIDGE = 'http://127.0.0.1:8765/';

/**
 * Is something answering at the bridge's address? Used from static pages (another origin), which
 * cannot use the bridge (no CORS): an opaque no-cors request only tells whether a server is listening.
 * @param {string} [url] @returns {Promise<boolean>}
 */
async function probe(url = LOCAL_BRIDGE) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), 1500);
  try {
    await fetch(url + 'api/ping', { mode: 'no-cors', cache: 'no-store', signal: ctl.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(t);
  }
}

export {
  sha256, sha256Fallback, localKey, loadLocal, saveLocal, removeLocal, INFO_EDITS, loadInfoEdits, saveInfoEdits, INFO_ANSWERS, loadInfoAnswer, saveInfoAnswer, countPoints,
  FAST_RETRIES, SLOW_RETRY, HEARTBEAT, nextDelay, statusFor, createBridge, probe, LOCAL_BRIDGE,
};
