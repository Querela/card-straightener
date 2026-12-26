// The home screen: a card for each app. The cards are plain links in index.html; only About and the update message need a script.
import { $ } from '../ui/components.js';
import { mountAbout, openAbout } from '../lib/about.js';
import { offerUpdates } from '../lib/update.js';

/** @type {any} */ let about = null;
$(document, '[data-action="about"]').addEventListener('click', () => openAbout(about));
offerUpdates($(document, '[data-role="toasts"]'));
mountAbout($(document, '[data-role="about"]')).then((a) => { about = a; });
