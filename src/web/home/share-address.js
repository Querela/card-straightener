// @ts-check
/* The QR code of the home screen (plan 38): the address these apps are opened at, to open them on another device.
 * The address comes from the browser, because the server may not know its own one (reverse proxies, LAN).
 */
import { esc } from '../ui/components.js';
import { encodeQR } from '../lib/qr.js';

/** @typedef {ReturnType<typeof import('../ui/components.js').createDialog>} Dialog */

const QUIET = 4; // light modules around the code, as the standard asks for
const DARK = '#16171b';
const PICTURE_AREA = 0.08; // of the code; the levels H and Q can lose far more, but a photo of it has other faults too

/** Hosts that mean "this computer", so another device cannot use them. @param {string} host */
const isLocal = (host) => /^(localhost|.+\.localhost|127(\.\d+){3}|0\.0\.0\.0|\[::1?\])$/.test(host);

/**
 * The address to share: the folder of the page, or the public address if only this computer can open the page.
 * @param {string} href address of the page @param {string | null} [homepage] the public address (about.json)
 * @returns {{url: string, note: string}} the note is empty if there is nothing to explain
 */
function shareAddress(href, homepage) {
  const url = new URL('./', href);
  url.username = url.password = '';
  const web = /^https?:$/;
  if (web.test(url.protocol) && !isLocal(url.hostname)) return { url: url.href, note: '' };
  const home = URL.canParse(homepage || '') ? new URL(homepage || '') : null;
  if (home && web.test(home.protocol)) return { url: home.href, note: 'This copy can only be opened on this computer, so the code leads to the public site.' };
  return { url: url.href, note: 'This address only works on this computer.' };
}

/**
 * A code as SVG: round dots, rounded finders, and the example card of the page (`#home-card`) in the middle if the
 * error correction makes up for the modules below it.
 * @param {import('../lib/qr.js').QR} qr
 */
function qrSVG(qr) {
  const n = qr.size, full = n + 2 * QUIET;
  // the place of the card: an odd number of modules, as the size of a code is odd, so that it is centred
  const withCard = 'HQ'.includes(qr.level) && qr.version > 1; // in version 1 it would touch the format information
  const odd = (/** @type {number} */ v) => Math.floor((v - 1) / 2) * 2 + 1;
  const h = withCard ? odd(Math.sqrt(PICTURE_AREA * n * n * (88 / 63))) : 0;
  const w = withCard ? odd(h * (63 / 88) + 1) : 0;
  const x0 = (n - w) / 2, y0 = (n - h) / 2;

  const inFinder = (/** @type {number} */ x, /** @type {number} */ y) => (x < 7 && y < 7) || (x >= n - 7 && y < 7) || (x < 7 && y >= n - 7);
  const inCard = (/** @type {number} */ x, /** @type {number} */ y) => withCard && x >= x0 && x < x0 + w && y >= y0 && y < y0 + h;
  let dots = '';
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    if (qr.modules[y][x] && !inFinder(x, y) && !inCard(x, y)) dots += `M${x + 0.5} ${y + 0.5}h.01`; // a dot: the round ends of a line without length
  }
  const finders = [[0, 0], [n - 7, 0], [0, n - 7]].map(([x, y]) =>
    `<rect x="${x + 0.5}" y="${y + 0.5}" width="6" height="6" rx="1.8" fill="none" stroke="${DARK}"/><rect x="${x + 2}" y="${y + 2}" width="3" height="3" rx=".9" fill="${DARK}"/>`).join('');
  const scale = (h - 0.8) / 88;
  const card = withCard ? `<use href="#home-card" transform="translate(${(n - 63 * scale) / 2} ${(n - 88 * scale) / 2}) scale(${scale})"/>` : '';
  return `<svg class="share-dialog__code" viewBox="${-QUIET} ${-QUIET} ${full} ${full}" width="${full * 8}" height="${full * 8}" role="img" aria-label="QR code with the address below">
    <rect x="${-QUIET}" y="${-QUIET}" width="${full}" height="${full}" fill="#fff"/>
    <path d="${dots}" fill="none" stroke="${DARK}" stroke-width=".94" stroke-linecap="round"/>${finders}${card}</svg>`;
}

/** Keep the screen from dimming until `done`. Only on https or localhost, and the browser may refuse: then it dims as usual.
 * @param {Promise<unknown>} done */
function keepAwake(done) {
  if (!('wakeLock' in navigator)) return;
  let open = true;
  /** @type {WakeLockSentinel | null} */ let lock = null;
  const release = (/** @type {WakeLockSentinel | null} */ l) => { if (l) l.release().catch(() => { /* already gone */ }); };
  const request = async () => {
    if (!open || document.hidden) return;
    try {
      const got = await navigator.wakeLock.request('screen');
      if (open) lock = got;
      else release(got); // closed meanwhile
    } catch { /* refused, e.g. to save the battery */ }
  };
  document.addEventListener('visibilitychange', request); // the browser drops the lock when the page is hidden
  done.then(() => { open = false; document.removeEventListener('visibilitychange', request); release(lock); });
  request();
}

/** @param {Dialog} dialog @param {string} href address of the page @param {string | null} [homepage] @returns {Promise<string>} settled when it closes */
function openShareAddress(dialog, href, homepage) {
  const { url, note } = shareAddress(href, homepage);
  const qr = encodeQR(url);
  const closed = dialog.info('Open on another device', `<div class="share-dialog__sheet">${qr ? qrSVG(qr) : ''}
      <a class="share-dialog__address" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a></div>
    ${qr ? '' : '<p class="share-dialog__note">The address is too long for a QR code.</p>'}
    ${note ? `<p class="share-dialog__note">${esc(note)}</p>` : ''}`);
  keepAwake(closed);
  return closed;
}

export { openShareAddress, qrSVG, shareAddress };
