// What each app can do, for the panel that opens below its tile: possible results with a drawing, use cases, and what else
// there is. To add a result, add a line to `results` with a name, a few words and a drawing; the layout wraps by itself.
// What is true for every app stands once below the tiles (index.html). The drawings reuse those of index.html (#home-card …).

/** @typedef {{results: [name: string, note: string, drawing: string][], goodFor: string[], also: string[]}} Features */

const CARD = '0 0 63 88', WIDE = '0 0 96 88'; // the height is always the same, so that the cards are alike
const BODY = 'M31 25C36 30 42 35 42 41C42 46 37.5 48 31 48S20 46 20 41C20 35 26 30 31 25z';
const LEAF = 'M31 25C31 20 34.5 17.5 40 18C39.5 23 36 25.5 31 25z';
const HILLS = 'M6 48V38L20 24L31 33L38 29L57 44V48z';
/** @param {string} box viewBox @param {string} body */
const svg = (box, body) => `<svg viewBox="${box}" aria-hidden="true">${body}</svg>`;
/** The example card in other colours, without texts. @param {Record<string, string>} c */
const card = (c) => `<rect width="63" height="88" fill="${c.border}"/><rect x="3.4" y="3.4" width="56.2" height="81.2" fill="${c.paper}"/>
  <rect x="6" y="14" width="51" height="34" fill="${c.sky}"/><path d="${HILLS}" fill="${c.hills}"/><circle cx="49" cy="21" r="4" fill="${c.sun}"/>
  <path d="${BODY}" fill="${c.body}"/><path d="${LEAF}" fill="${c.leaf}"/>`;
const FLAT = { border: '#f2c84b', paper: '#f7efd8', sky: '#6cb6e8', hills: '#5fae62', sun: '#ffd54f', body: '#7b5bb5', leaf: '#a6d65c' };
const LINES = `<g fill="none" stroke="#111"><rect x=".5" y=".5" width="62" height="87"/><rect x="3.4" y="3.4" width="56.2" height="81.2"/><rect x="6" y="14" width="51" height="34"/><path d="M6 38L20 24L27 29M39 30L57 44"/><circle cx="49" cy="21" r="4"/>
  <path d="${BODY}" stroke-width="1.6"/><path d="${LEAF}" stroke-width="1.2"/></g><circle cx="27" cy="39" r="1.5" fill="#111"/><circle cx="35" cy="39" r="1.5" fill="#111"/>`;
/** @param {number} x @param {number} y @param {number} t */
const n = (x, y, t) => `<text x="${x}" y="${y}">${t}</text>`;
const NUMBERS = `<g font-family="sans-serif" font-size="5" fill="#333" text-anchor="middle">${n(13, 21, 1)}${n(13, 44, 2)}${n(49, 22.8, 3)}${n(31, 37, 4)}${n(36, 23.5, 5)}${n(49, 46, 2)}${n(31, 64, 6)}</g>
  ${['#6cb6e8', '#5fae62', '#ffd54f', '#7b5bb5', '#a6d65c', '#f7efd8'].map((c, i) => `<rect x="${7 + i * 8.4}" y="74" width="6.6" height="6.6" fill="${c}" stroke="#111" stroke-width=".5"/>`).join('')}`;
const GREYS = { border: '#d2d2d2', paper: '#f1f1f1', sky: '#a9a9a9', hills: '#7d7d7d', sun: '#f1f1f1', body: '#484848', leaf: '#d2d2d2' };
const PALE = { border: '#f8e6ac', paper: '#fbf7ec', sky: '#bddcf2', hills: '#b6d9b7', sun: '#ffecb0', body: '#c3b4dd', leaf: '#d5ecb4' };
/** A drawing of index.html. @param {string} id */
const use = (id) => `<use href="#home-${id}"/>`;
/** A card with its middle at x, y. @param {number} x @param {number} y @param {number} scale @param {number} turned degrees @param {string} body @param {string} [cls] */
const at = (x, y, scale, turned, body, cls = '') => `<g transform="translate(${x} ${y}) rotate(${turned}) scale(${scale}) translate(-31.5 -44)"${cls && ` class="${cls}"`}>${body}</g>`;
/** Art up to the edge: with a plain border, the mirrored margin would look like one in the colour of the border. */
const FULL = `<rect width="63" height="88" fill="#6cb6e8"/><path d="M0 88V52L16 32L32 52L44 42L63 62V88z" fill="#5fae62"/><circle cx="52" cy="14" r="8" fill="#ffd54f"/><path d="M6 8H26" stroke="#2c5f86" stroke-width="5"/><g transform="translate(-16 2) scale(1.5)"><path d="${BODY}" fill="#7b5bb5"/><path d="${LEAF}" fill="#a6d65c"/></g>`;
const MIRROR = `<defs><g id="features-art">${FULL}</g></defs>` + [-1, 1, 2].flatMap((x) => [-1, 1, 2].map((y) => `<g transform="translate(${x === 2 ? 126 : 0} ${y === 2 ? 176 : 0}) scale(${x === 1 ? 1 : -1} ${y === 1 ? 1 : -1})"><use href="#features-art"/></g>`)).join('');
const CUT = '<rect width="63" height="88" rx="2.6" fill="none" stroke="var(--guide-cut)" stroke-width=".8"/>';
const WITH_BLEED = '-6 -6 75 100';

/** By the id of the app in APPS, and the library. @type {Record<string, Features>} */
export const FEATURES = {
  picker: {
    results: [
      ['Straight card', 'from a photo taken at an angle', svg(CARD, use('card'))],
      ['Every card of a photo', 'found and numbered', svg(WIDE, `<rect width="96" height="88" rx="3" fill="#6b5a48"/>${at(26, 42, 0.62, -9, use('card'))}${at(70, 47, 0.62, 7, use('card'), 'home-library__second')}<g font-family="sans-serif" font-size="9" font-weight="700" text-anchor="middle"><circle cx="11" cy="12" r="7" fill="#fff"/><circle cx="85" cy="12" r="7" fill="#fff"/><text x="11" y="15.2">1</text><text x="85" y="15.2">2</text></g>`)],
      ['Bent card made flat', 'curved edges are followed', svg('-4 0 71 88', `<path d="M1 9Q31 -5 62 9L62 80Q31 66 1 80z" fill="#f2c84b"/><path d="M5 12Q31 0 58 12V74Q31 62 5 74z" fill="#f7efd8"/><path d="M8 20Q31 10 55 20V49Q31 39 8 49z" fill="#6cb6e8"/><path d="M8 49V38L20 27L31 34L38 30L55 42V49Q31 39 8 49z" fill="#5fae62"/><g transform="translate(0 -2)"><path d="${BODY}" fill="#7b5bb5"/><path d="${LEAF}" fill="#a6d65c"/><circle cx="27" cy="39" r="1.6" fill="#1c2430"/><circle cx="35" cy="39" r="1.6" fill="#1c2430"/></g><path d="M8 57Q31 46 50 54M8 63Q31 52 54 62M8 69Q31 58 42 62" fill="none" stroke="#6d6552" stroke-width="1.6"/><path d="M1 9Q31 -5 62 9M1 80Q31 66 62 80" fill="none" stroke="#4fc3f7" stroke-width="1.8" stroke-dasharray="4 2.4"/>`)],
      ['Transparent corners', 'rounded like the real card', svg('-5 -5 73 98', `<defs><pattern id="features-checks" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#fff"/><path d="M0 0H4V4H0zM4 4H8V8H4z" fill="#c9ccd3"/></pattern></defs><rect x="-5" y="-5" width="73" height="98" fill="url(#features-checks)"/>${use('card')}`)],
    ],
    goodFor: ['A scan without a scanner', 'Cards with a finger, a sleeve or a stand over an edge', 'Photos in which the card is not found by itself'],
    also: ['Finds the card by itself, and you correct it where needed', 'Aids for corners and sides that are hidden', 'Completes a card that is cut off a little at the edge of the photo', 'Shows the edges enlarged, to check them', 'Resolution, margin and rotation as you need them'],
  },
  bleed: {
    results: [
      ['Margin in the border colour', 'for plain borders', svg(WITH_BLEED, `<rect x="-6" y="-6" width="75" height="100" fill="#f2c84b"/>${use('card')}`)],
      ['Mirrored margin', 'for art up to the edge', svg(WITH_BLEED, MIRROR + CUT)],
      ['Lines to check', 'where it is cut, and what is safe', svg('-3.2 -3.2 69.4 94.4', use('bleed'))],
      ['All methods side by side', 'click the best one', svg(WIDE, [[25, 22], [71, 22], [25, 66], [71, 66]].map(([x, y], i) => `<rect x="${x - 16}" y="${y - 21}" width="32" height="42" fill="${['#f2c84b', '#e0b53d', '#f2c84b', '#f5d77c'][i]}"${i === 1 ? ' stroke="#7aa2ff" stroke-width="2"' : ''}/>${at(x, y, 0.42, 0, use('card'))}`).join(''))],
    ],
    goodFor: ['Custom cards for a print shop', 'Cards to cut out by hand, without white slivers', 'Replacing a white edge left by a scanner'],
    also: ['Inch, mm or px, also different on each side', '300, 600 or 1200 dpi'],
  },
  lineart: {
    results: [
      ['Drawing', 'to print and colour in', svg(CARD, `<rect width="63" height="88" fill="#fff"/>${LINES}`)],
      ['Colour by numbers', 'with a legend, also for your pens', svg(CARD, `<rect width="63" height="88" fill="#fff"/>${LINES}${NUMBERS}`)],
      ['Colours and lines', 'the finished look', svg(CARD, card(FLAT) + LINES)],
      ['Tones', 'the picture in a few greys', svg(CARD, card(GREYS))],
      ['Light and shadow', 'dots for light, hatching for shadow', svg(CARD, `${card(PALE)}<path d="M36 47C41 45 42 42 41 38M33 47.6C38 46 39.4 41 38 36M6 47L14 39M11 48L19 40M44 47L50 41M49 48L54 43" fill="none" stroke="#3b57c4" stroke-width="1.1"/><g fill="#d6452b"><circle cx="25" cy="35" r=".9"/><circle cx="28" cy="33" r=".9"/><circle cx="24.5" cy="38" r=".9"/><circle cx="28" cy="36" r=".9"/><circle cx="48" cy="20" r=".9"/><circle cx="50" cy="22" r=".9"/></g>`)],
      ['Composition', 'planes, basic shapes, main lines', svg(CARD, `${card({ border: '#eee', paper: '#fafafa', sky: '#d9dce4', hills: '#9aa3b8', sun: '#d9dce4', body: '#3c4663', leaf: '#3c4663' })}<g fill="none" stroke-width="1.3"><ellipse cx="31" cy="37" rx="12.5" ry="12.5" stroke="#ff8a3d"/><path d="M6 46L20 24L34 46z" stroke="#1fa39a"/><path d="M34 30L57 45" stroke="#d6336c"/></g>`)],
    ],
    goodFor: ['A page to colour in, for children or for yourself', 'A template for painting over a card', 'Studying how a picture is built before you draw it'],
    also: ['Click on what should stand out as the main subject', 'Remove stamps and printed text from the picture', 'Your own pens as the palette', 'Colour picker and colour statistics', 'Guides such as thirds and the golden spiral', 'Many variants to save, as PNG or SVG'],
  },
  info: {
    results: [
      ['Everything marked', 'structure, art, icons, stamps and texts', svg(CARD, use('info'))],
      ['List of what it shows', 'each beside its piece of the card', svg(WIDE, `<rect width="96" height="88" rx="3" fill="#2b2e36"/>${[['#6d6552', 'Era'], ['#7b5bb5', 'Type'], ['#5fae62', 'Stage'], ['#ffd54f', 'Stamp']].map(([c, t], i) => `<rect x="7" y="${8 + i * 19}" width="24" height="14" rx="1.5" fill="#f7efd8"/><rect x="11" y="${12 + i * 19}" width="16" height="6" rx="3" fill="${c}"/><text x="38" y="${18 + i * 19}" font-family="sans-serif" font-size="9" fill="#eef0f4">${t}</text><circle cx="86" cy="${15 + i * 19}" r="2.6" fill="#4caf50"/>`).join('')}`)],
      ['Which card it is', 'found among about 50,000 official ones', svg(WIDE, `${at(20, 44, 0.5, -10, use('card'), 'home-library__second')}${at(76, 44, 0.5, 10, use('card'), 'home-library__second')}${at(48, 44, 0.8, 0, use('card'))}<circle cx="70" cy="74" r="9" fill="#4caf50"/><path d="M65.5 74l3.2 3.4 6-6.6" fill="none" stroke="#fff" stroke-width="2.4"/>`)],
      ['Beside the official card', 'to compare the details', svg(WIDE, `${at(25, 44, 0.7, -3, use('card'))}${at(71, 44, 0.7, 0, use('card'))}<path d="M48 8V80" stroke="#9aa1ad" stroke-dasharray="3 2.4"/>`)],
    ],
    goodFor: ['Finding out which card, set and language you have', 'Spotting stamps, 1st editions and special prints', 'Seeing how a card is built: frame, icons, texts'],
    also: ['Looks up your card among the official ones', 'Tells if it may be a custom card', 'Extracts the art without the frame', 'What was recognised wrongly can be corrected by hand'],
  },
  library: {
    results: [
      ['Everything from one photo', 'the original with all its results', svg('0 0 132 88', `<path class="home-library__lines" d="M45 44H56M56 44V23H64M56 44V65H64M90 23H100M90 65H100"/>${at(24, 44, 0.62, 0, use('card'))}${at(78, 23, 0.4, 0, use('card'))}${at(78, 65, 0.4, 0, use('info'))}${at(114, 23, 0.4, 0, use('lines'))}${at(114, 65, 0.4, 0, use('bleed'))}`)],
      ['Versions', 'earlier ones stay, as a stack', svg('0 0 76 88', `<g opacity=".45">${at(46, 38, 0.8, 0, use('lines'))}</g><g opacity=".7">${at(40, 43, 0.8, 0, use('lines'))}</g>${at(33, 48, 0.8, 0, use('lines'))}`)],
      ['Tags', 'with colours, to sort and search', svg(WIDE, `<g font-family="sans-serif" font-size="10.5"><rect x="4" y="8" width="50" height="18" rx="9" fill="#39506b"/><text x="12" y="20.6" fill="#bfe0ff">#gift</text><rect x="18" y="35" width="70" height="18" rx="9" fill="#5b3f2c"/><text x="26" y="47.6" fill="#ffd9b8">#to print</text><rect x="4" y="62" width="62" height="18" rx="9" fill="#3a5540"/><text x="12" y="74.6" fill="#c9f0cf">#painted</text></g>`)],
      ['Backup', 'one ZIP file, also for one project', svg('0 0 76 88', `<path d="M10 8H50L66 24V80H10z" fill="#2b2e36" stroke="#9aa1ad" stroke-width="2"/><path d="M50 8V24H66" fill="none" stroke="#9aa1ad" stroke-width="2"/>${at(38, 44, 0.36, 0, use('card'))}<text x="38" y="74" font-family="sans-serif" font-size="11" font-weight="700" fill="#eef0f4" text-anchor="middle">ZIP</text>`)],
    ],
    goodFor: ['Working on many cards without losing track', 'Going on with a result in the next app', 'Taking everything to another browser or computer'],
    also: ['Stays in this browser: nothing is uploaded', 'Notes and stars', 'Shows what is new, in progress and finished', 'Takes pictures shared from a phone (installed app on Android)'],
  },
};
