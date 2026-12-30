// @ts-check
/* Which copy this is and what it is made of (plan 17): the status bar's right end shows the version and
 * the commit (from about.json: written by the build, served live by the bridge; a plain static server of
 * src/web/ has none, and the bar stays empty there) and a GitHub link when a repository is set. The
 * version opens the About dialog: the build, whose the cards are, and the third-party parts with their licenses
 * (third-party.json, licenses/*.txt). Shared by both pages, so it brings its own <dialog>.
 */
import { setBuild } from './maker.js';

/** @typedef {{version: string | null, commit: string | null, date: string | null, repository: string | null, homepage?: string | null}} About */

/** @param {unknown} s */
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] || c);

/** The GitHub mark (Octicons mark-github, MIT). */
const GITHUB = '<svg class="about-meta__icon" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path fill="currentColor" d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"/></svg>';

/** @param {string} url */
async function getJSON(url) {
  try {
    const r = await fetch(url, { cache: 'no-cache' });
    return r.ok ? await r.json() : null;
  } catch {
    return null; // offline and not cached, or not served
  }
}

/** @param {string | null} repo @param {string} commit */
const commitURL = (repo, commit) => (repo && /github\.com|gitlab|codeberg/.test(repo) ? `${repo.replace(/\/$/, '')}/commit/${commit}` : null);

/** @param {string} href @param {string} text @param {string} [cls] */
const link = (href, text, cls = '') => `<a${cls ? ` class="${cls}"` : ''} href="${esc(href)}" target="_blank" rel="noopener noreferrer">${text}</a>`;

/** The right end of a status bar: `v0.2.0 · 1a2b3c4` and the GitHub mark. @param {About} a */
function metaHTML(a) {
  const parts = [];
  if (a.version) parts.push(`<button type="button" class="about-meta__version" data-about title="About this site: version, third-party parts and licenses">v${esc(a.version)}</button>`);
  if (a.commit) {
    const short = esc(a.commit.slice(0, 7));
    const url = commitURL(a.repository, a.commit);
    parts.push(url ? link(url, short, 'about-meta__commit') : `<span class="about-meta__commit" title="${esc(a.commit)}">${short}</span>`);
  }
  let html = parts.join('<span class="status-bar__sep"> · </span>');
  if (a.repository) {
    const host = /github\.com/.test(a.repository) ? 'GitHub' : 'the repository';
    html += `<a class="about-meta__repo" href="${esc(a.repository)}" target="_blank" rel="noopener noreferrer" title="Source code on ${host}" aria-label="Source code on ${host}">${/github\.com/.test(a.repository) ? GITHUB : 'Source'}</a>`;
  }
  return html;
}

/** Who owns what the site is about; in the code, so that it is there also without third-party.json. */
const NOTICE = `<h3 class="about-dialog__heading">Unofficial fan project</h3>
    <p class="about-dialog__text about-dialog__notice">This is an unofficial, non-commercial fan project. It is not produced, endorsed or supported by, or affiliated with, The Pokémon Company, Nintendo, Creatures Inc., GAME FREAK inc. or Wizards of the Coast. Pokémon, the Pokémon Trading Card Game and its cards, including their text, pictures, symbols and logos, are trademarks and copyright of their respective owners.</p>
    <p class="about-dialog__text">This site contains no card pictures. What it recognises on a card is an estimate, without any guarantee.</p>`;

/** @param {About | null} a @param {any} tp third-party.json; undefined: still loading, null: it could not be loaded */
function dialogHTML(a, tp) {
  const rows = [];
  if (a) {
    if (a.version) rows.push(['Version', esc(a.version)]);
    if (a.commit) {
      const url = commitURL(a.repository, a.commit);
      rows.push(['Commit', url ? link(url, esc(a.commit.slice(0, 12))) : esc(a.commit.slice(0, 12))]);
    }
    if (a.date) rows.push(['Built', esc(new Date(a.date).toLocaleString())]);
    if (a.repository) rows.push(['Source code', link(a.repository, esc(a.repository.replace(/^https?:\/\//, '')))]);
  }
  const build = rows.length ? `<table class="about-dialog__table"><tbody>${rows.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join('')}</tbody></table>`
    : '<p class="about-dialog__text">No build information (this copy is served from the source without the backend).</p>';
  /** @param {any} x */
  const license = (x) => `${link(x.license_url, esc(x.license))} · ${link(x.license_file, 'text')}${x.notice_file ? ` · ${link(x.notice_file, 'notice')}` : ''}`;
  const parts = tp ? `<h3 class="about-dialog__heading">Third-party parts</h3>
    <p class="about-dialog__text">${esc(tp.note)}</p>
    <table class="about-dialog__table about-dialog__table--parts"><thead><tr><th>Part</th><th>Used for</th><th>License</th></tr></thead><tbody>
    ${tp.components.map((/** @type {any} */ x) => `<tr><td>${link(x.homepage, esc(x.name))}</td><td>${esc(x.role)}</td><td>${license(x)}</td></tr>`).join('')}
    </tbody></table>
    <h3 class="about-dialog__heading">Optional models (detection in the browser)</h3>
    <table class="about-dialog__table about-dialog__table--parts"><thead><tr><th>Model</th><th>Used for</th><th>License</th></tr></thead><tbody>
    ${tp.models.map((/** @type {any} */ x) => `<tr><td>${link(x.homepage, esc(x.name))}<br><span class="about-dialog__links">${link(x.project, 'project')} ${x.paper ? `· ${link(x.paper, 'paper')}` : ''}</span></td>
      <td>${esc(x.role)}</td><td>${license(x)}</td></tr>`).join('')}
    </tbody></table>
    <h3 class="about-dialog__heading">Data sources (recognising cards)</h3>
    <table class="about-dialog__table about-dialog__table--parts"><thead><tr><th>Source</th><th>Used for</th></tr></thead><tbody>
    ${(tp.sources || []).map((/** @type {any} */ x) => `<tr><td>${link(x.homepage, esc(x.name))}</td><td>${esc(x.role)}${x.license_file ? ` (${link(x.license_file, `${esc(x.license)} license`)})` : ''}</td></tr>`).join('')}
    </tbody></table>` : `<p class="about-dialog__text">${tp === undefined ? 'Loading the list of third-party parts…' : 'The list of third-party parts could not be loaded.'}</p>`;
  return build + NOTICE + parts;
}

/** @type {any} */ let parts; // third-party.json, once it is there
const loadParts = async () => (parts = parts || await getJSON('third-party.json'));

/** Open the About dialog, at once: a dialog that waits for the network could open on top of another one that was
 * opened meanwhile. The list is loaded with the page, so it is complete also after the backend was stopped;
 * if it is missing, it is asked for again and filled in.
 * @param {About | null} a */
export function openAbout(a) {
  const el = document.createElement('dialog');
  el.className = 'dialog dialog--wide about-dialog';
  el.innerHTML = `<form method="dialog" class="dialog__form">
      <header class="dialog__header"><h2 class="dialog__title">About Card straightener</h2>
        <button class="dialog__close" value="close" title="Close (Esc)" aria-label="Close">✕</button></header>
      <div class="dialog__content">${dialogHTML(a, parts)}</div>
    </form>`;
  document.body.append(el);
  el.addEventListener('click', (e) => { if (e.target === el) el.close(); });
  el.addEventListener('close', () => el.remove(), { once: true });
  el.showModal();
  /** @type {HTMLElement} */ (el.querySelector('.dialog__close')).focus({ preventScroll: true });
  if (!parts) loadParts().then((tp) => { /** @type {HTMLElement} */ (el.querySelector('.dialog__content')).innerHTML = dialogHTML(a, tp); });
}

/**
 * Fill a status bar's right end (nothing without about.json) and return the info (null without).
 * @param {HTMLElement | null} el the .about-meta element
 * @returns {Promise<About | null>}
 */
export async function mountAbout(el) {
  const a = /** @type {About | null} */ (await getJSON('about.json'));
  setBuild(a);
  loadParts(); // for the dialog
  if (el && a) {
    el.innerHTML = metaHTML(a);
    el.addEventListener('click', (e) => {
      if (/** @type {HTMLElement} */ (e.target).closest('[data-about]')) openAbout(a);
    });
  }
  return a;
}
