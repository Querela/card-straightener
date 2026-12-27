// @ts-check
/* The icons of the card info page's menus. How they are drawn: ../ui/icons.js. */
import { DARK, disc, INK, JSON_FILE, path, PHOTO, PNG_FILE, rect, registerIcons } from '../ui/icons.js';

const [CARDS, ICONS, TEXTS] = ['var(--info-card)', 'var(--info-icons)', 'var(--info-texts)'];
const SHEET = rect(8, 1, 14, 18, 1.5, 'none', PHOTO);
const WINDOW = rect(5, 1, 10, 18, 1.5, 'none', PHOTO) + rect(7, 4, 6, 5, 0, CARDS, 'none', 1.3);
/** A label with its line. @param {number} y @param {number} to */
const label = (y, to) => path(`M12 ${to}L18 ${y}`, INK, 1) + rect(18, y - 2.2, 10, 4.4, 1, INK, DARK, 1.1);

registerIcons({
  places: {
    card: SHEET + rect(10.5, 4, 9, 7, 0, CARDS, 'none', 1.8),
    icons: SHEET + disc(18.3, 4.8, 2.4, ICONS) + rect(10, 3.2, 4.5, 3, 0.5, ICONS, 'none', 1.4),
    texts: SHEET + path('M10.5 11H19.5M10.5 13.8H19.5M10.5 16.5H16', TEXTS, 1.6),
  },
  labels: {
    auto: WINDOW + label(5, 6) + path('M20 14H27M24 11L27 14L24 17', INK, 1.5),
    on: WINDOW + label(5, 6) + label(13, 14),
    off: WINDOW,
  },
  save: {
    art: PNG_FILE,
    values: JSON_FILE,
  },
});
