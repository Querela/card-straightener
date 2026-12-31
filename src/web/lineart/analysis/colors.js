// @ts-check
/* The tabs Statistics and Colours of Analysis: the picked colours, the statistics of the card, and which colour is chosen in both of
 * them and highlighted on the card. Everything is computed in the page from the opened card, so it works before anything is drawn.
 * On the picture: pipette.js; the diagrams: charts.js; the calculations: ../../lib/color-stats.js.
 */
import { alike, closest, closestMain, countColors, fringeLimits, hexOf, histograms, hslOf, lab, mainColors, NAMED, nameOf, pixelsOf, POOR, sample, shareOf, similar, withoutFringes } from '../../lib/color-stats.js';
import { createSettingHelp, esc, settingName, settingRow } from '../../ui/components.js';
import { paletteOptions } from '../palettes.js';
import { brightnessChart, channelsChart, hueRing, percent } from './charts.js';
import { AREAS, areaPosition, areaPx, colorsForFile, MOST, penText, readPicks, SPECKS, speckShare, viewOfPicks } from './picks.js';
import { createPipette, inkOn, paintArea } from './pipette.js';

/** @typedef {import('./picks.js').Pick} Pick @typedef {import('../../lib/color-stats.js').Triple} Triple @typedef {import('../stage.js').Box} Box */
/** @typedef {import('../../lib/color-stats.js').Palette} Counted @typedef {import('./pipette.js').Source} Source */

/** What is set in the two tabs; a matter of taste, so it stays for the next visit and is no part of the undo steps. */
const DEFAULTS = {
  region: 'card', // or 'drawn': of the statistics
  compare: 'names', // with the colour names; '' nothing, else the id of a palette
  area: AREAS.start, of: 'card', // or 'shown'
  marker: 'choose', // a click on a marker; or 'pick'
  same: false, tolerance: 12, calm: true, speck: SPECKS.start,
};
/** @typedef {typeof DEFAULTS} Tools */

const DARK = 32; // lightness below which a highlighted colour counts as dark
const CALM_HELP = 'Edges of shapes and letters are smoothed, and pictures are compressed, so many colours also appear as thin lines and specks. This leaves them out of what is highlighted on the card. The diagrams and shares count every pixel.';
const SPECK_HELP = 'Smaller pieces are left out of what is highlighted. It is a share of the card, so it means the same on small and large scans; the number is for the open card.';
/** The rows that both tabs have; the names say the tab. @param {string} tab */
const calmRows = (tab) => settingRow({ name: `${tab}-calm`, label: 'Leave out fringes', kind: 'check', title: CALM_HELP })
  + settingRow({ name: `${tab}-speck`, label: 'Smallest area', kind: 'range', title: SPECK_HELP, min: 0, max: SPECKS.max, by: 1 });
/** @param {string} tab */
const compareRow = (tab) => `<div class="setting setting--select" title="Show the closest colours of a palette, or their names">${settingName(`field-${tab}-compare`, 'Compare with', '')}
    <select id="field-${tab}-compare" name="${tab}-compare" class="field-select setting__select"></select><span></span></div>
  <div class="setting setting--select" data-role="show-pens" hidden><span></span><button type="button" class="setting__button" data-show-pens title="The palette and its pens; take the tick off those that you do not have">Show the palette…</button></div>`;
const TOLERANCE_HELP = 'How different a colour may look from the picked one and still count (CIEDE2000): 1 is just visible, from about 10 on two colours no longer pass for the same';
const REGION_HELP = 'The drawn part is what step 1 of Line art and the group Card here have set.';
const swatch = (/** @type {string} */ hex) => `<i class="color-swatch" style="background:${hex}"></i>`;

/**
 * @param {HTMLElement} root the .viewer @param {HTMLElement} statsRoot @param {HTMLElement} colorsRoot the two tabs @param {any} stored of the last visit
 * @param {object} on
 * @param {() => {name: string, bitmap: ImageBitmap} | null} on.card
 * @param {() => boolean} on.enabled a click may take a colour now
 * @param {() => string} on.tab the open tab of the side panel @param {(tab: string) => void} on.showTab
 * @param {() => ReturnType<typeof import('../stage.js').createStage>} on.stage
 * @param {() => {study: string, image: ImageBitmap, box: Box} | null} on.shownPicture null: it is the card
 * @param {() => Box} on.drawn the drawn part of the card
 * @param {ReturnType<typeof import('../palettes.js').createPalettes>} on.palettes
 * @param {() => void} on.onLoadPalette @param {(id: string) => void} on.onShowPalette
 * @param {() => {canvas: HTMLCanvasElement, box: Box} | null} on.cover what else to lay over the picture; it comes before the highlighted colour
 * @param {() => boolean} on.markers the markers of the picked colours are shown @param {() => void} on.onPicked a colour was added
 * @param {() => void} on.onChange something was picked, chosen or set: the page is redrawn and remembers it
 * @param {(text: string, kind?: 'info' | 'ok' | 'error', ms?: number, action?: {label: string, run: () => void}) => void} on.toast
 */
export function createColors(root, statsRoot, colorsRoot, stored, on) {
  /** @type {Tools} */ const tools = { ...DEFAULTS };
  for (const k of /** @type {(keyof Tools)[]} */ (Object.keys(DEFAULTS))) if (typeof stored?.[k] === typeof DEFAULTS[k]) /** @type {any} */ (tools)[k] = stored[k];
  tools.area = Math.max(0, Math.min(AREAS.max, tools.area));
  tools.speck = Math.max(0, Math.min(SPECKS.max, tools.speck));

  /** @type {Pick[]} */ let picks = [];
  let current = -1; // the chosen pick
  let opened = 0; // counts the cards, as an Undo can come too late
  let pinned = -1; // or the chosen main colour: only one of the two
  let peek = -1, peekMain = -1; // the same for what the pointer is on in the panel
  let lit = false; // the chosen pick is also highlighted in Statistics: it was chosen in that panel, not just picked
  let slid = tools.area; // last position of the slider for the chosen pick: on small cards several stand for the same area

  // ==========================================================================
  // Section: the pixels
  // ==========================================================================

  /** @type {{bitmap: ImageBitmap | null, px: ImageData | null, counted: Map<string, {colors: Counted, histograms: import('../../lib/color-stats.js').Histograms, main: import('../../lib/color-stats.js').MainColors}>}} */
  let cache = { bitmap: null, px: null, counted: new Map() };
  /** @param {ImageBitmap} image */
  function read(image) {
    const ctx = /** @type {CanvasRenderingContext2D} */ (Object.assign(document.createElement('canvas'), { width: image.width, height: image.height }).getContext('2d', { willReadFrequently: true }));
    ctx.drawImage(image, 0, 0);
    return ctx.getImageData(0, 0, image.width, image.height);
  }
  /** Those of the opened card, read once. */
  function pixels() {
    const bitmap = on.card()?.bitmap || null;
    if (cache.bitmap !== bitmap) cache = { bitmap, px: null, counted: new Map() };
    if (bitmap && !cache.px) cache.px = read(bitmap);
    return cache.px;
  }
  const cardWidth = () => on.card()?.bitmap.width || 1;
  /** @returns {Box} */
  const region = () => (tools.region === 'drawn' ? on.drawn() : [0, 0, 1, 1]);
  /** Statistics of a part of the card. @param {Box} box */
  function counted(box) {
    const px = pixels(), key = box.join();
    if (!px) return null;
    let found = cache.counted.get(key);
    if (!found) {
      const colors = countColors(px, box);
      found = { colors, histograms: histograms(colors), main: mainColors(colors) };
      if (cache.counted.size > 2) cache.counted.clear(); // a frame that was moved
      cache.counted.set(key, found);
    }
    return found;
  }

  /** @type {{image: ImageBitmap, px: ImageData} | null} */ let shownPixels = null;
  /** Where a click takes its colour from. @returns {(Source & {px: ImageData, study: string}) | null} */
  function source() {
    const shown = tools.of === 'shown' ? on.shownPicture() : null, px = pixels();
    if (!shown) return px && cache.bitmap ? { image: cache.bitmap, width: px.width, height: px.height, box: [0, 0, 1, 1], px, study: '' } : null;
    if (shownPixels?.image !== shown.image) shownPixels = { image: shown.image, px: read(shown.image) };
    return { image: shown.image, width: shown.image.width, height: shown.image.height, box: shown.box, px: shownPixels.px, study: shown.study };
  }
  /** The colour of a circle. @param {{x: number, y: number}} at shares of the card @param {number} d px of the card @param {NonNullable<ReturnType<typeof source>>} from */
  function colorAt({ x, y }, d, from) {
    const [x0, y0, x1, y1] = from.box, k = from.width / (x1 - x0) / cardWidth();
    return sample(from.px, (x - x0) / (x1 - x0) * from.width, (y - y0) / (y1 - y0) * from.height, d === 1 ? 1 : Math.max(1, d * k));
  }

  // ==========================================================================
  // Section: picking and choosing
  // ==========================================================================

  const area = () => areaPx(tools.area, cardWidth()); // of the next pick
  /** The position of the slider for a pick. @param {Pick} p */
  const positionOf = (p) => (areaPx(slid, cardWidth()) === p.d ? slid : areaPosition(p.d, cardWidth()));

  /** @param {{x: number, y: number}} at */
  function pick(at) {
    const from = source(), found = from && colorAt(at, area(), from);
    if (!from || !found) { on.toast('There is no colour here: the picture is clear.'); return; }
    if (picks.length >= MOST) { on.toast(`${MOST} colours are picked. Remove some first.`); return; }
    picks = [...picks, { ...at, d: area(), of: from.study, ...found }];
    current = picks.length - 1;
    pinned = peek = -1;
    lit = false;
    slid = tools.area;
    if (on.tab() !== 'stats') on.showTab('colors');
    on.onPicked();
    on.onChange();
  }

  /** Choose a pick; a second click takes the choice away. @param {number} i -1: none @param {boolean} [show] highlight it on the card, too, in Statistics */
  function choose(i, show = false) {
    current = i === current && (lit || !show) ? -1 : i;
    lit = show;
    pinned = peek = -1;
    on.onChange();
  }
  /** @param {number} by */
  function go(by) {
    if (!picks.length) return;
    current = current < 0 ? (by > 0 ? 0 : picks.length - 1) : (current + by + picks.length) % picks.length;
    pinned = peek = -1;
    on.onChange();
  }
  /** @param {number} [i] none: all */
  function remove(i) {
    const at = i ?? 0, gone = i === undefined ? picks : [picks[i]], chosen = picks[current], of = opened;
    picks = i === undefined ? [] : picks.filter((_, k) => k !== i);
    current = Math.min(current, picks.length - 1);
    peek = -1;
    on.onChange();
    on.toast(i === undefined ? `Removed ${gone.length} picked colours` : `Removed colour ${i + 1}`, 'info', 8000, { label: 'Undo', run: () => {
      if (of !== opened) { on.toast('These colours belong to the card before.'); return; }
      // only what was removed comes back: what was picked since then stays
      const now = picks[current];
      picks = [...picks.slice(0, at), ...gone, ...picks.slice(at)];
      current = picks.indexOf(now || chosen);
      on.onChange();
    } });
  }
  /** @param {string} hex */
  async function copy(hex) {
    try { await navigator.clipboard.writeText(hex); on.toast(`Copied: ${hex}`, 'ok'); } catch { on.toast(`Copy failed (clipboard not allowed). The colour: ${hex}`, 'error'); }
  }

  /** The colours to compare with, null for nothing. */
  function compared() {
    if (!tools.compare) return null;
    if (tools.compare === 'names') return { name: 'colour names', pens: NAMED };
    const p = on.palettes.get(tools.compare);
    return p && { name: p.name, pens: on.palettes.pens(p.id) };
  }

  // ==========================================================================
  // Section: highlighting — which pixels of the card stay bright
  // ==========================================================================

  /** @type {{key: string, canvas: HTMLCanvasElement, box: Box, shown: number, left: number} | null} */ let mask = null;
  /** @type {{key: string, of: (tolerance: number) => Uint8Array} | null} */ let alikeColors = null;

  /** Bring the mask up to date; it is kept until something it depends on changes. */
  function updateMask() {
    // 1. What is highlighted: a main colour or a picked one in Statistics, or the picked colour in Colours.
    const tab = on.tab(), k = tab === 'stats' ? (peekMain >= 0 ? peekMain : peek >= 0 ? -1 : pinned) : -1, act = peek >= 0 ? peek : current;
    const p = tab === 'colors' ? (tools.same ? picks[act] : undefined) : tab === 'stats' && k < 0 && (peek >= 0 || lit) ? picks[act] : undefined;
    const box = tab === 'stats' ? region() : /** @type {Box} */ ([0, 0, 1, 1]), px = k >= 0 || p ? pixels() : null, stats = px && counted(box);
    if (!px || !stats || (k >= 0 && !stats.main.list[k])) { mask = null; return; }
    const { width, height } = px, limits = tools.calm ? fringeLimits(width, height, speckShare(tools.speck)) : { thick: 1, least: 1 };
    const color = p ? hexOf(p.rgb) : '', key = JSON.stringify([k, color, p && tools.tolerance, box, limits, width]);
    if (mask?.key === key && maskOf === cache.bitmap) return;

    // 2. Its pixels, without fringes and specks.
    let chosen;
    if (p) {
      const of = `${color} ${box}`;
      if (alikeColors?.key !== of || maskOf !== cache.bitmap) alikeColors = { key: of, of: similar(stats.colors, p.rgb) };
      chosen = alikeColors.of(tools.tolerance);
    } else chosen = Uint8Array.from(stats.main.of, (m) => Number(m === k));
    const all = pixelsOf(px, stats.colors, chosen), clean = tools.calm ? withoutFringes(all, width, height, limits) : all;

    // 3. The others go dark; for a dark colour they go light, as it could not be told from them.
    const image = new ImageData(width, height), canvas = Object.assign(document.createElement('canvas'), { width, height });
    const cover = lab(...(p ? p.rgb : stats.main.list[k].rgb))[0] < DARK ? 255 : 0;
    for (let e = 0; e < clean.length; e++) if (!clean[e]) image.data.set([cover, cover, cover, 205], 4 * e);
    /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d')).putImageData(image, 0, 0);
    const shown = shareOf(px, stats.colors, clean);
    mask = { key, canvas, box: [0, 0, 1, 1], shown, left: shareOf(px, stats.colors, all) - shown };
    maskOf = cache.bitmap;
  }
  /** @type {ImageBitmap | null} the card of the mask */ let maskOf = null;
  const maskText = () => (mask ? `${percent(mask.shown)} ${on.tab() === 'stats' && tools.region === 'drawn' ? 'of the drawn part' : 'of the card'} shown${mask.left > 0.0005 ? `, ${percent(mask.left)} left out as fringes and specks` : ''}.` : '');

  // ==========================================================================
  // Section: the panels — built once, then only updated, so that a slider keeps its focus
  // ==========================================================================

  statsRoot.innerHTML = `<div class="pick-strip" data-role="strip" hidden></div>
    ${settingRow({ name: 'stats-region', label: 'Part of the card', kind: 'select', title: REGION_HELP, options: [['card', 'the full card'], ['drawn', 'the drawn part']] })}
    ${compareRow('stats')}
    <div data-role="diagrams"></div>
    <h3 class="setting-heading">Main colours</h3><div class="color-bar" data-role="bar"></div><p class="hint hint--steady" data-role="main-note"></p>
    ${calmRows('stats')}<p class="hint hint--steady" data-role="share"></p><div class="main-colors" data-role="main"></div>
    <div data-role="picked" hidden><h3 class="setting-heading">Picked colours</h3>
    ${settingRow({ name: 'stats-tolerance', label: 'Tolerance', kind: 'range', title: TOLERANCE_HELP, min: 1, max: 40, by: 1 })}<div class="main-colors" data-role="picked-list"></div></div>`;
  colorsRoot.innerHTML = `<div class="pick-strip" data-role="strip" hidden></div>
    ${settingRow({ name: 'colors-area', label: 'Sampled area', kind: 'range', title: 'The colour is the average of a circle, mixed as light. A larger one evens out print dots and noise. It is that of the chosen colour, or without one that of the colours you pick next. Shift + wheel over the picture sets it for the next ones, and over the marker of the chosen colour for that one.', min: 0, max: AREAS.max, by: 1 })}
    <p class="hint hint--steady" data-role="area-note"></p>
    ${settingRow({ name: 'colors-of', label: 'Colour of', kind: 'select', title: 'The colours come from the opened card, also while another picture is shown; or from what is shown.', options: [['card', 'the card'], ['shown', 'the shown picture']] })}
    ${compareRow('colors')}
    ${settingRow({ name: 'colors-marker', label: 'Click on a marker', kind: 'select', title: 'Picking a new colour close to another one needs the second.', options: [['choose', 'chooses it'], ['pick', 'picks a new colour']] })}
    <div data-role="pick"></div>
    <div data-role="same"><h3 class="setting-heading">Same colour on the picture</h3>
    ${settingRow({ name: 'colors-same', label: 'Highlight it', kind: 'check', title: 'Darkens everything on the card that does not look like the chosen colour. For a dark colour the rest goes light.' })}
    ${settingRow({ name: 'colors-tolerance', label: 'Tolerance', kind: 'range', title: TOLERANCE_HELP, min: 1, max: 40, by: 1 })}
    ${calmRows('colors')}<p class="hint" data-role="share"></p></div>`;
  const roots = [statsRoot, colorsRoot], tip = Object.assign(document.createElement('div'), { className: 'chart-tip', hidden: true });
  document.body.append(tip);
  /** @param {HTMLElement} el @param {string} role @returns {any} */
  const part = (el, role) => el.querySelector(`[data-role="${role}"]`);
  /** Only when it changes: a click in between must arrive. @param {HTMLElement} el @param {string} html */
  const put = (el, html) => { if (el.dataset.html === html) return false; el.dataset.html = html; el.innerHTML = html; return true; };

  // ---------------------------------------------------------------- input

  /** @param {string} name of a control, with its tab @param {any} value */
  function set(name, value) {
    const k = /** @type {keyof Tools} */ (name.split('-')[1]);
    if (k === 'compare' && value === 'load') { on.onLoadPalette(); update(); return; } // update: the list shows the old choice again
    if (k === 'area' && picks[current]) resample(value); else /** @type {any} */ (tools)[k] = value;
    if (k === 'region') pinned = -1; // the main colours of another part
    on.onChange();
  }
  /** The chosen pick can be sampled again only on the picture that it comes from. */
  const samplable = () => !picks[current] || source()?.study === picks[current].of;
  /** The chosen pick with another area; that of the next picks stays. @param {number} position */
  function resample(position) {
    const from = samplable() ? source() : null, d = areaPx(position, cardWidth()), found = from && colorAt(picks[current], d, from);
    if (!found) return;
    slid = position;
    picks = picks.map((q, i) => { if (i !== current) return q; const { parts: _, ...rest } = q; return { ...rest, d, ...found }; });
  }
  for (const el of roots) {
    createSettingHelp(el);
    for (const type of ['input', 'change']) el.addEventListener(type, (e) => {
      const t = /** @type {HTMLInputElement} */ (e.target);
      if (!t.name || (type === 'input') !== (t.type === 'range')) return;
      set(t.name, t.type === 'range' ? Number(t.value) : t.type === 'checkbox' ? t.checked : t.value);
    });
    el.addEventListener('click', (e) => {
      const d = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-pick], button'))?.dataset; // the number of a pick lies on the button of its main colour
      if (!d) return;
      if (d.reset) set(d.reset, DEFAULTS[/** @type {keyof Tools} */ (d.reset.split('-')[1])]);
      if (d.go) go(Number(d.go));
      if (d.pick) choose(Number(d.pick), el === statsRoot);
      if ('deselect' in d) choose(-1);
      if (d.main) { pinned = pinned === Number(d.main) ? -1 : Number(d.main); current = -1; on.onChange(); }
      if (d.copy) void copy(d.copy);
      if (d.remove) remove(d.remove === 'all' ? undefined : Number(d.remove));
      if ('showPens' in d) on.onShowPalette(tools.compare);
    });
    for (const type of ['pointerover', 'pointermove']) el.addEventListener(type, (e) => showTip(/** @type {PointerEvent} */ (e))); // over: before a redraw can replace the diagram
    // Pointing at a colour shows it for a moment, in the diagrams and on the card.
    el.addEventListener('pointerover', (e) => {
      if (e.pointerType === 'touch') return; // a tap chooses it
      const t = /** @type {HTMLElement} */ (e.target), p = /** @type {HTMLElement | null} */ (t.closest('[data-pick]')), m = /** @type {HTMLElement | null} */ (t.closest('[data-main]'));
      look(p ? Number(p.dataset.pick) : -1, m && !p ? Number(m.dataset.main) : -1);
    });
    el.addEventListener('pointerleave', () => look(-1, -1));
    el.addEventListener('pointerleave', () => { tip.hidden = true; });
  }
  /** The value of a diagram under the pointer. @param {PointerEvent} e */
  function showTip(e) {
    const at = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-tip]'));
    tip.hidden = !at;
    if (!at) return;
    tip.textContent = at.dataset.tip || '';
    tip.style.left = `${Math.max(4, Math.min(innerWidth - tip.offsetWidth - 4, e.clientX - tip.offsetWidth / 2))}px`;
    const flat = at.closest('.chart:not(.chart--ring)'); // only the place from left to right counts there: above the diagram the text covers nothing of it
    tip.style.top = `${Math.max(4, flat ? flat.getBoundingClientRect().top - tip.offsetHeight - 2 : e.clientY - tip.offsetHeight - 14)}px`;
  }
  /** @param {number} p @param {number} m */
  function look(p, m) {
    if (p === peek && m === peekMain) return;
    [peek, peekMain] = [p, m];
    update();
    on.stage().draw();
  }
  root.addEventListener('wheel', (e) => { // before the zoom
    if (!e.shiftKey || !on.enabled() || !on.card()) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    // over the marker of the chosen colour it is for that one, else for the next pick
    const own = current >= 0 && pipette.marker === current, to = Math.max(0, Math.min(AREAS.max, (own ? positionOf(picks[current]) : tools.area) + ((e.deltaY || e.deltaX) < 0 ? 1 : -1)));
    if (own) resample(to); else tools.area = to;
    on.onChange();
    pipette.again();
  }, { capture: true, passive: false });

  // ---------------------------------------------------------------- output

  const pipette = createPipette(root, {
    picks: on.enabled,
    stage: on.stage,
    state: () => ({ picks, current, peek, area: area(), onMarkers: tools.marker === 'choose', hidden: !on.markers(), cardWidth: cardWidth() }),
    source,
    sample(at) {
      const from = source(), found = from && colorAt(at, area(), from);
      return found && { rgb: found.rgb, mixed: !!found.parts, text: `${nameOf(found.rgb)} · ${area()} px` };
    },
    about(i) {
      const p = picks[i], list = tools.compare !== 'names' && compared(), [best] = list ? closest(list.pens, p.rgb, 1) : [];
      return `${i + 1}: ${hexOf(p.rgb)} ${nameOf(p.rgb)} · area ${p.d} px${best ? ` · ${penText(best)} ${alike(best.difference)} %` : ''}`;
    },
    onPick: pick,
    onChoose: (i) => choose(i),
    mask: () => on.cover() || mask,
  });

  /** The picked colours, always in sight, so that one can go through them without changing the tab; from two on. @param {HTMLElement} el @param {boolean} stats */
  function updateStrip(el, stats) {
    el.hidden = picks.length < 2;
    const list = () => /** @type {HTMLElement | null} */ (el.querySelector('.pick-strip__list')), left = list()?.scrollLeft || 0;
    if (!put(el, picks.length < 2 ? '' : `<button type="button" class="pick-strip__go" data-go="-1" title="Previous picked colour (←)" aria-label="Previous picked colour">‹</button>
      <div class="pick-strip__list">${picks.map((p, i) => `<button type="button" class="pick-strip__pick" data-pick="${i}" aria-pressed="${i === current}" title="Colour ${i + 1}: ${hexOf(p.rgb)} ${nameOf(p.rgb)}${i === current && (lit || !stats) ? '. Click to take the choice away' : ''}" style="background:${hexOf(p.rgb)};color:${inkOn(p.rgb)}">${i + 1}</button>`).join('')}</div>
      <button type="button" class="pick-strip__go" data-go="1" title="Next picked colour (→)" aria-label="Next picked colour">›</button>`)) return;
    const now = list();
    if (now) { now.scrollLeft = left; /** @type {HTMLElement | null} */ (now.querySelector('[aria-pressed="true"]'))?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }
  }

  /** The closest pen or name in a row of Statistics. @param {ReturnType<typeof closest>[number]} best */
  const closestHTML = (best) => `${tools.compare === 'names' ? '' : swatch(`#${best.hex}`)}<span>${esc(penText(best))}<small>${alike(best.difference)} % match${best.difference > POOR ? ', poor' : ''}</small></span>`;

  function updateStats() {
    const found = counted(region());
    if (!found) return;
    const { colors, histograms: h, main } = found, list = compared(), k = peek >= 0 ? -1 : peekMain >= 0 ? peekMain : pinned;
    const p = k >= 0 ? null : picks[peek >= 0 ? peek : current] || null, rgb = k >= 0 ? main.list[k]?.rgb || null : p && p.rgb, marks = { chosen: rgb, others: picks.filter((q) => q !== p).map((q) => q.rgb) };
    const { clear, partly } = colors.transparency;
    put(part(statsRoot, 'diagrams'), !main.list.length ? '<p class="hint">This part of the picture is clear.</p>' : `<h3 class="setting-heading">Brightness</h3>${brightnessChart(h, marks)}<h3 class="setting-heading">Red, green, blue</h3>${channelsChart(h, marks)}
      <h3 class="setting-heading">Hues</h3><div class="hue-row">${hueRing(h, marks)}<p class="hint">How much of the picture has which hue. Grey, black and white have none; their share is in the middle.</p></div>
      ${clear || partly ? `<p class="hint">Transparency: ${percent(clear)} of the pixels are clear and do not count${partly ? `, ${percent(partly)} are partly clear and count by their share` : ''}.</p>` : ''}`);
    put(part(statsRoot, 'bar'), main.list.map((m) => `<i style="flex:${m.share.toFixed(4)};background:${hexOf(m.rgb)}" data-tip="${hexOf(m.rgb)} ${nameOf(m.rgb)}: ${percent(m.share)}"></i>`).join(''));

    // which picked colours belong to which main colour
    const near = picks.map((q) => closestMain(main, q.rgb)), own = p && near[picks.indexOf(p)];
    part(statsRoot, 'main-note').textContent = k >= 0 ? `${hexOf(main.list[k].rgb)} is marked in the diagrams.` : p && own ? `Colour ${picks.indexOf(p) + 1} is closest to ${hexOf(main.list[own.index].rgb)} (${alike(own.difference)} %).`
      : picks.length ? 'No colour is chosen. Click on one above or on its marker.' : 'Pick colours on the picture to see where they belong.';
    put(part(statsRoot, 'main'), main.list.length ? `<div class="main-color main-color--head"><span>on the card</span><span>${!list ? '' : tools.compare === 'names' ? 'closest name' : 'closest pen'}</span><span>share</span></div>${main.list.map((m, i) => {
      const hex = hexOf(m.rgb), [best] = list ? closest(list.pens, m.rgb, 1) : [];
      return `<button type="button" class="main-color${own && peek < 0 && own.index === i ? ' main-color--near' : ''}" data-main="${i}" aria-pressed="${i === pinned}" title="Point at it to see it on the card; click to keep it"><span>${swatch(hex)}${hex}</span>
        <span>${best ? closestHTML(best) : ''}</span>
        <span>${near.map((q, n) => (q && q.index === i && alike(q.difference) ? `<b class="main-color__pick" data-pick="${n}" title="Picked colour ${n + 1}: ${alike(q.difference)} %. Point at it to see it on the card; click to keep it">${n + 1}</b>` : '')).join('')}${percent(m.share)}</span></button>`;
    }).join('')}` : '');

    // the picked colours themselves, in rows like those above
    part(statsRoot, 'picked').hidden = !picks.length;
    put(part(statsRoot, 'picked-list'), picks.map((q, i) => {
      const [best] = list ? closest(list.pens, q.rgb, 1) : [];
      return `<button type="button" class="main-color" data-pick="${i}" aria-pressed="${i === current}" title="Point at it to see it on the card; click to keep it"><span>${swatch(hexOf(q.rgb))}${hexOf(q.rgb)}</span>
        <span>${best ? closestHTML(best) : ''}</span><span><b class="main-color__pick">${i + 1}</b></span></button>`;
    }).join(''));
  }

  function updatePick() {
    const n = peek >= 0 ? peek : current, p = picks[n], list = compared();
    part(colorsRoot, 'same').hidden = !p;
    if (!p) { put(part(colorsRoot, 'pick'), `<p class="hint">${picks.length ? `No colour is chosen. Click on a marker${picks.length > 1 ? ', or on a colour above,' : ''} to choose one, or on the picture to pick another.` : 'Click on the picture to pick a colour.'}</p>`); return; }
    const hex = hexOf(p.rgb), [h, s, l] = hslOf(p.rgb);
    put(part(colorsRoot, 'pick'), `<h3 class="setting-heading">Colour ${n + 1}: ${nameOf(p.rgb)}</h3>
      <div class="picked-color"><i class="picked-color__swatch" style="background:${hex}"></i><canvas class="picked-color__area" title="The sampled area: ${p.d} px of the card${p.of ? ', from the shown picture' : ''}"></canvas>
        <dl><dt>Hex</dt><dd>${hex}</dd><dt>RGB</dt><dd>${p.rgb.join(', ')}</dd><dt>HSL</dt><dd>${h}°, ${s} %, ${l} %</dd><dt>Lightness</dt><dd>${Math.round(lab(...p.rgb)[0])}</dd></dl></div>
      <div class="picked-color__tools"><button type="button" class="setting__button" data-copy="${hex}">Copy hex</button><button type="button" class="setting__button" data-deselect title="Choose none: the sampled area then is that of the next colours. A second click on the marker does the same">Deselect</button><button type="button" class="setting__button" data-remove="${n}">Remove</button>${picks.length > 1 ? '<button type="button" class="setting__button" data-remove="all">Remove all</button>' : ''}</div>
      ${p.parts ? `<p class="hint hint--warn">Mixed area: the average is a colour that is not there. It is mainly:</p>${p.parts.map((q) => `<div class="match">${swatch(hexOf(q.rgb))}<span>${hexOf(q.rgb)} ${nameOf(q.rgb)}</span><span></span><span>${percent(q.share)}</span></div>`).join('')}` : ''}
      ${list && list.pens.length ? `<h3 class="setting-heading">Closest ${tools.compare === 'names' ? 'names' : 'pens'}</h3>${closest(list.pens, p.rgb, 5).map((q) => `<div class="match" title="Colour difference ${q.difference.toFixed(1)}${q.difference > POOR ? ': a poor match' : ''}">${swatch(`#${q.hex}`)}<span>${esc(penText(q))}</span>
        <i class="match__bar" style="--match:${alike(q.difference)}%"></i><span>${alike(q.difference)} %</span></div>`).join('')}` : ''}`);
    const canvas = /** @type {HTMLCanvasElement} */ (colorsRoot.querySelector('.picked-color__area')), from = source();
    if (canvas.dataset.of !== JSON.stringify([p.x, p.y, p.d, p.of])) {
      canvas.dataset.of = JSON.stringify([p.x, p.y, p.d, p.of]);
      paintPick(canvas, p, from);
    }
  }
  /** @param {HTMLCanvasElement} canvas @param {Pick} p @param {ReturnType<typeof source>} from */
  function paintPick(canvas, p, from) {
    const size = 92, r = window.devicePixelRatio || 1, ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    canvas.width = canvas.height = Math.round(size * r);
    ctx.setTransform(r, 0, 0, r, 0, 0);
    paintPlace(ctx, size, p, from);
  }
  /** Where a pick was taken; its plain colour if that picture is not shown now. @param {CanvasRenderingContext2D} ctx @param {number} size @param {Pick} p @param {ReturnType<typeof source>} [from] */
  function paintPlace(ctx, size, p, from) {
    const px = pixels(), card = px && cache.bitmap ? { image: cache.bitmap, width: px.width, height: px.height, box: /** @type {Box} */ ([0, 0, 1, 1]) } : null;
    const there = !p.of ? card : from && from.study === p.of ? from : null;
    paintArea(ctx, size, there, p, cardWidth(), 0.75);
    if (!there) { ctx.fillStyle = hexOf(p.rgb); ctx.fillRect(0, 0, size, size); }
  }

  /** Bring the open tab and the highlighting up to date. */
  function update() {
    const card = on.card(), tab = on.tab(), px = card && card.bitmap;
    if (!px) { mask = null; put(part(colorsRoot, 'pick'), '<p class="hint">Open a card first.</p>'); part(colorsRoot, 'same').hidden = true; for (const el of roots) part(el, 'strip').hidden = true; return; }
    updateMask();
    const el = tab === 'stats' ? statsRoot : tab === 'colors' ? colorsRoot : null;
    if (!el) return;

    // the controls
    const whole = on.drawn().join() === '0,0,1,1', limits = fringeLimits(px.width, px.height, speckShare(tools.speck));
    const chosen = picks[current], positions = { ...tools, area: chosen ? positionOf(chosen) : tools.area };
    const texts = /** @type {Record<string, string>} */ ({ area: `${chosen ? chosen.d : area()} px`, speck: `${limits.least} px`, tolerance: String(tools.tolerance) });
    for (const c of /** @type {NodeListOf<HTMLInputElement>} */ (el.querySelectorAll('[name]'))) {
      const k = /** @type {keyof Tools} */ (c.name.split('-')[1]), row = /** @type {HTMLElement} */ (c.closest('.setting')), reset = /** @type {HTMLElement | null} */ (row.querySelector('[data-reset]'));
      if (k === 'compare') put(c, `<option value="names">colour names</option><option value="">nothing</option>${paletteOptions(on.palettes.all(tools.compare), tools.compare)}`);
      if (c.type === 'checkbox') c.checked = !!tools[k]; else c.value = String(positions[k]);
      if (c.type === 'range') /** @type {HTMLElement} */ (row.querySelector('output')).textContent = texts[k];
      if (reset) reset.hidden = positions[k] === DEFAULTS[k];
      c.disabled = (k === 'speck' && !tools.calm) || (k === 'region' && whole) || (k === 'tolerance' && el === colorsRoot && !tools.same) || (k === 'area' && !samplable()) || (k === 'of' && !on.shownPicture()) || (['calm', 'speck'].includes(k) && el === colorsRoot && !tools.same);
      row.classList.toggle('setting--off', c.disabled);
    }
    part(el, 'show-pens').hidden = !on.palettes.get(tools.compare);

    updateStrip(part(el, 'strip'), el === statsRoot);
    if (el === statsRoot) updateStats(); else {
      updatePick();
      part(el, 'area-note').textContent = !chosen ? 'For the colours you pick next.' : samplable() ? `Of colour ${current + 1}. The next ones get ${area()} px: deselect it to change that, or use Shift + wheel.` : `Colour ${current + 1} comes from another picture, which is not shown now.`;
    }
    part(el, 'share').textContent = maskText() || (el === statsRoot ? 'Point at a colour to see where it is.' : '');
  }

  const compareForFile = () => (tools.compare === 'names' ? null : compared()); // the name of every colour is saved anyway

  return {
    update,
    /** For the stage. */
    tool: pipette,
    /** The arrow keys go through the picked colours. @param {KeyboardEvent} e @returns {boolean} the key was used */
    onKey(e) {
      if (!['ArrowLeft', 'ArrowRight'].includes(e.key) || !picks.length || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || (e.target instanceof HTMLElement && e.target.matches('input, select, textarea'))) return false;
      e.preventDefault();
      go(e.key === 'ArrowLeft' ? -1 : 1);
      return true;
    },
    /** @param {string} id of a palette that was loaded for the comparison, or '' if it was removed */
    compareWith(id) { tools.compare = id || 'names'; on.onChange(); },
    /** Another card, with the picks of a record or none; those of the card are sampled again. @param {any} [view] */
    open(view) {
      opened++;
      const px = pixels(), whole = px && cache.bitmap ? { image: cache.bitmap, width: px.width, height: px.height, box: /** @type {Box} */ ([0, 0, 1, 1]), px, study: '' } : null;
      picks = readPicks(view).map((p) => (p.of || !whole ? p : { ...p, ...(colorAt(p, p.d, whole) || {}) }));
      current = picks.length ? 0 : -1;
      pinned = peek = peekMain = -1;
      lit = false;
    },
    get count() { return picks.length; },
    get picks() { return picks; },
    /** What is chosen, for the end-to-end test. */
    get state() { return { ...tools, picks, current, lit, pinned, peek, peekMain, area: area(), mask: mask && { shown: mask.shown, left: mask.left } }; },
    /** To keep for the next visit. */
    get tools() { return tools; },
    /** For the view of a record; nothing without picked colours. */
    get view() { return picks.length ? { picks: viewOfPicks(picks) } : {}; },
    /** The same as long as the saved colours would be the same. */
    get key() { return JSON.stringify([viewOfPicks(picks), tools.compare === 'names' ? '' : tools.compare]); },
    /** The picked colours for a file. @param {[number, number]} size */
    file: (size) => ({ list: colorsForFile(picks, compareForFile(), size), paint: (/** @type {CanvasRenderingContext2D} */ ctx, /** @type {number} */ side, /** @type {number} */ i) => paintPlace(ctx, side, picks[i], source()) }),
    /** The statistics for a file, of the part that is set. */
    statistics() {
      const box = region(), found = counted(box);
      if (!found) return null;
      const { colors, histograms: h, main } = found, short = (/** @type {number} */ v) => Math.round(v * 1e5) / 1e5, list = compareForFile();
      return {
        part: box.map(short), transparency: { clear: short(colors.transparency.clear), partly: short(colors.transparency.partly) },
        brightness: { dark: short(h.dark), middle: short(h.middle), light: short(h.light), histogram: h.lightness.map(short) },
        channels: Object.fromEntries(['red', 'green', 'blue'].map((name, i) => [name, h.channels[i].map(short)])), hues: { grey: short(h.grey), histogram: h.hues.map(short) },
        colors: main.list.map((m) => { const [best] = list ? closest(list.pens, m.rgb, 1) : []; return { hex: hexOf(m.rgb), name: nameOf(m.rgb), share: short(m.share), ...(best && list ? { closest: { from: list.name, code: best.code, hex: `#${best.hex}`, match: alike(best.difference) } } : {}) }; }),
      };
    },
  };
}
