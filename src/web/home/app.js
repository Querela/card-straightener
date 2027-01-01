// The home screen: a card for each app. The cards are plain links in index.html; only what an app can do, About, the QR code, the update message and what waits in the library need a script.
import { $, createDialog } from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { libraryWaiting } from '../lib/library.js';
import { offerUpdates } from '../lib/update.js';
import { mountFeatures } from './features-panel.js';
import { openShareAddress } from './share-address.js';

/** @type {any} */ let about = null;
let settled = false; // about.json is loaded, or missing
$(document, '[data-action="about"]').addEventListener('click', () => openAbout(about));
const waits = $(document, '[data-role="library"]'), otherwise = waits.textContent;
/** "2 new, 1 in progress", each with the colour that the group has in the library. */
async function showWaiting() {
  const text = await libraryWaiting();
  if (!text) { waits.textContent = otherwise; return; }
  waits.replaceChildren(...text.split(', ').map((part) => Object.assign(document.createElement('span'), { className: `home-library__group${part.endsWith('new') ? ' home-library__group--new' : ''}`, textContent: part })));
}
showWaiting();
addEventListener('pageshow', (e) => { if (e.persisted) showWaiting(); }); // back from an app

mountFeatures($(document, '.home__apps'));
offerUpdates($(document, '[data-role="toasts"]'));
const loaded = mountAbout($(document, '[data-role="about"]')).then((a) => { about = a; settled = true; });

const shareEl = /** @type {HTMLDialogElement} */ ($(document, '[data-role="share-address"]'));
const share = createDialog(shareEl);
const showAddress = () => openShareAddress(share, location.href, about && about.homepage);
$(document, '[data-action="share-address"]').addEventListener('click', () => {
  showAddress();
  if (!settled) loaded.then(() => { if (shareEl.open) showAddress(); }); // the public address was not there yet
});
