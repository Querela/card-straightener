// @ts-check
/* Files from the share sheet (block: arrival). One picture: which app opens it, without keeping it; several: add them to the
 * library or not. JSON that came along is named, and the app that it fits is the default. Alone it goes to the pictures that it fits.
 */
import { APPS, esc } from '../ui/components.js';
import { idOf } from '../ui/handover.js';
import { isCardShaped, readPicture } from '../lib/library.js';
import { attachRecords, readRecords } from '../lib/records.js';
import { forgetShare, isImageFile, sharedFiles, sharedHere } from '../lib/share.js';
import { attachedText, count, icons, size } from './texts.js';

/** @typedef {import('../lib/records.js').Attached} Attached */
/** @typedef {{file: File, id: string, width: number, height: number, thumb: string, attached: Attached[]}} Picture */

const SHOWN = 12; // previews of several pictures

/** What the dialog for one picture shows. @param {Picture} picture @param {boolean} known it is in the library already */
function oneHTML({ file, width, height, thumb, attached }, known) {
  const fits = new Set(attached.map((a) => a.app)), shaped = isCardShaped(width, height) && !fits.has('picker');
  const apps = shaped ? [...APPS.filter((a) => a.id !== 'picker'), ...APPS.filter((a) => a.id === 'picker')] : APPS;
  const first = apps.find((a) => fits.has(/** @type {Attached['app']} */ (a.id))) || apps[0];
  const from = [...new Set(attached.map((a) => a.file))].join(', ');
  return `<div class="arrival"><div class="arrival__top"><img src="${thumb}" alt=""><div class="arrival__facts"><p>${width} × ${height} px · ${size(file.size)}</p>
    ${attached.length ? `<p class="arrival__fits">With ${esc(from)}: ${[...fits].map((app) => esc(attachedText(attached.filter((a) => a.app === app)))).join(', ')}</p>` : ''}
    ${shaped ? '<p class="arrival__hint">Already has the shape of a card, so it probably needs no straightening.</p>' : ''}
    ${known ? '<p>Already in the library.</p>' : ''}</div></div>
    <div class="open-in">${apps.map((a) => { const fit = fits.has(/** @type {Attached['app']} */ (a.id));
    return `<button class="open-in__app${fit ? ' open-in__app--fits' : ''}" value="${a.page}"${a === first ? ' data-primary' : ''} title="${esc(a.text)}"><img src="${a.icon}" width="26" height="26" alt=""><span>${a.name}${fit ? '<small>fits the JSON file</small>' : ''}</span></button>`; }).join('')}</div></div>`;
}

/** The same for several. @param {Picture[]} pictures */
function severalHTML(pictures) {
  const fitting = pictures.filter((p) => p.attached.length), files = new Set(pictures.flatMap((p) => p.attached.map((a) => a.file)));
  return `<div class="arrival"><div class="arrival__pictures">${pictures.slice(0, SHOWN).map((p) => `<span class="picture__frame"><img class="arrival__image" src="${p.thumb}" alt="${esc(p.file.name)}" title="${esc(p.file.name)}">${icons({}, p.attached)}</span>`).join('')}
    ${pictures.length > SHOWN ? `<span class="arrival__more">and ${pictures.length - SHOWN} more</span>` : ''}</div>
    <div class="arrival__facts"><p>${size(pictures.reduce((n, p) => n + p.file.size, 0))} together</p>
    ${fitting.length ? `<p class="arrival__fits">${count(files.size, 'JSON file')} with annotations for ${fitting.length === pictures.length ? 'all' : fitting.length} of them</p>` : ''}</div></div>`;
}

/**
 * Flow:
 * 1. Look into the inbox; it stays full until the user has decided, so a reload asks again.
 * 2. JSON alone needs no question.
 * 3. Read the pictures one after the other, so that many large ones do not fill the memory.
 * 4. Ask.
 * 5. An app takes the files out itself; everything else ends with an empty inbox.
 * @param {{dialog: ReturnType<typeof import('../ui/components.js').createDialog>, toasts: ReturnType<typeof import('../ui/components.js').createToasts>,
 *   add: (files: File[]) => Promise<void>, known: (id: string) => boolean, usable: () => boolean, busy: (text: string) => void}} deps
 *   add: into the library, with the JSON; usable: there is a library; busy: what is done now, '' at the end
 */
async function receiveShared({ dialog, toasts, add, known, usable, busy }) {
  const shared = sharedHere();
  if (!shared) return;
  const finish = async () => { forgetShare(); await sharedFiles({ take: true }); };

  // 1. the inbox
  /** @type {File[]} */ let files = [];
  try { if (shared === 'files') files = await sharedFiles(); } catch { /* said below */ }
  if (!files.length) {
    forgetShare();
    // Chrome on Android opens the app without the files in some cases, e.g. for "Share image" (todo.md)
    toasts.show(shared === 'error' ? 'The shared files could not be received.' : 'The other app or the browser passed on no file. Save the picture first, then share it from there or open it here.', 'error', 9000);
    return;
  }

  // 2. no picture
  const images = files.filter(isImageFile), others = files.filter((f) => !isImageFile(f));
  if (!images.length) {
    if (usable()) await add(others);
    await finish();
    return;
  }

  // 3. the pictures
  /** @type {Picture[]} */ const pictures = [];
  /** @type {string[]} */ const unreadable = [];
  for (const [i, file] of images.entries()) {
    busy(images.length > 1 ? `Reading ${i + 1} of ${images.length}: ${file.name}` : `Reading ${file.name}`);
    try {
      const { width, height, thumb } = await readPicture(file);
      pictures.push({ file, id: await idOf(file), width, height, thumb: URL.createObjectURL(thumb), attached: [] });
    } catch { unreadable.push(file.name); }
  }
  const { records, names, unusable } = await readRecords(others);
  const { attached, left } = attachRecords(records, pictures.map((p) => ({ name: p.file.name, sha256: p.id })), names);
  for (const p of pictures) p.attached = attached.get(p.id) || [];
  busy('');
  const warnings = [...unreadable.map((n) => `This browser cannot read ${n}.`), ...unusable.map((n) => `${n} holds nothing that the apps can use.`),
    ...(left.length ? [`${count(left.length, 'annotation')} fit${left.length === 1 ? 's' : ''} none of the pictures.`] : [])];
  if (!pictures.length) {
    await finish();
    toasts.show(`Not a picture that this browser can read: ${unreadable.join(', ')}`, 'error', 9000);
    return;
  }

  // 4. the question
  const one = pictures.length === 1 ? pictures[0] : null;
  const answer = await dialog.ask({
    title: one ? `Open ${one.file.name}` : `Add ${pictures.length} pictures to the library?`,
    html: one ? oneHTML(one, known(one.id)) : severalHTML(pictures),
    warnings: usable() ? warnings : [...warnings, 'This browser does not let the page keep pictures, so there is no library. Share one picture to open it.'],
    buttons: [...(usable() ? [{ label: 'Add to library', value: 'add', primary: !one }] : []), { label: 'Cancel', value: '' }],
  });
  for (const p of pictures) URL.revokeObjectURL(p.thumb);

  // 5. what was chosen
  if (answer && answer !== 'add') {
    forgetShare(); // Back leads to the library, not to the question
    location.href = `${answer}?share-target`;
    return;
  }
  if (answer) await add(files);
  await finish();
}

export { receiveShared };
