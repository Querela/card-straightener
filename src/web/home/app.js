// The home screen: a card for each app. The cards are plain links in index.html; only About, the update message and what waits in the library need a script.
import { $ } from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { libraryWaiting } from '../lib/library.js';
import { offerUpdates } from '../lib/update.js';

/** @type {any} */ let about = null;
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

offerUpdates($(document, '[data-role="toasts"]'));
mountAbout($(document, '[data-role="about"]')).then((a) => { about = a; });
