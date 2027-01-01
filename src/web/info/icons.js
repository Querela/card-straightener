// @ts-check
/* The icons of the card info page's menus. How they are drawn: ../ui/icons.js. */
import { DARK, disc, INK, JSON_FILE, path, PHOTO, PNG_FILE, rect, registerIcons } from '../ui/icons.js';

const [CARDS, FRAME, ICONS, TEXTS] = ['var(--info-card)', 'var(--info-structure)', 'var(--info-icons)', 'var(--info-texts)'];
const SHEET = rect(8, 1, 14, 18, 1.5, 'none', PHOTO);
const WINDOW = rect(5, 1, 10, 18, 1.5, 'none', PHOTO) + rect(7, 4, 6, 5, 0, CARDS, 'none', 1.3);
/** A label with its line. @param {number} y @param {number} to */
const label = (y, to) => path(`M12 ${to}L18 ${y}`, INK, 1) + rect(18, y - 2.2, 10, 4.4, 1, INK, DARK, 1.1);

registerIcons({
  places: {
    card: SHEET + rect(10.5, 4, 9, 7, 0, CARDS, 'none', 1.8),
    structure: SHEET + rect(10, 3, 10, 3.2, 0.5, FRAME, 'none', 1.5) + rect(13, 14, 7, 3, 0.5, FRAME, 'none', 1.3),
    icons: SHEET + disc(18.3, 4.8, 2.4, ICONS) + rect(10, 3.2, 4.5, 3, 0.5, ICONS, 'none', 1.4),
    texts: SHEET + path('M10.5 11H19.5M10.5 13.8H19.5M10.5 16.5H16', TEXTS, 1.6),
  },
  labels: {
    auto: WINDOW + label(5, 6) + path('M20 14H27M24 11L27 14L24 17', INK, 1.5),
    on: WINDOW + label(5, 6) + label(13, 14),
    off: WINDOW,
  },
  steps: { // of the undo list
    move: rect(9, 5, 12, 10, 0, CARDS, 'none', 1.6) + path('M7 10H1M4 7L1 10L4 13M23 10H29M26 7L29 10L26 13', INK),
    resize: `<rect x="4" y="5" width="14" height="10" fill="none" stroke="${PHOTO}" stroke-width="1.3" stroke-dasharray="2.4 1.8"/>` + rect(4, 2, 22, 15, 0, CARDS, 'none', 1.6) + rect(24, 15, 4, 4, 0, INK, DARK, 1.2),
    add: rect(3, 4, 14, 12, 0, CARDS, 'none', 1.6) + path('M24 5V15M19 10H29', INK, 1.8),
    remove: rect(3, 4, 14, 12, 0, PHOTO, 'none', 1.4) + path('M20.5 6.5L27.5 13.5M27.5 6.5L20.5 13.5', INK, 1.8),
    reset: rect(3, 4, 14, 12, 0, PHOTO, 'none', 1.4) + path('M22 6L19.5 8.5L22 11M20 8.5H24Q28 8.5 28 12T24 15.5', INK, 1.6),
  },
  save: {
    art: PNG_FILE,
    values: JSON_FILE,
  },
});
