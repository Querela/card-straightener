// @ts-check
/* Print bleed page (bleed.html): open a flat card, tune the bleed, compare methods, download.
 * The algorithms live in bleed.js; this file is DOM wiring only.
 */
(function (CS) {
  'use strict';

  const B = CS.bleed;
  const W = CS.warp;
  const STORAGE_KEY = 'card-bleed-settings';
  const CORNER_RADIUS_RATIO = W.CORNER_RADIUS_RATIO;
  /** Variants shown in the compare view: [label, method, colour mode]. */
  const VARIANTS = [
    ['Automatic', 'auto', null], ['Replicate', 'replicate', null], ['Mirror', 'mirror', null],
    ['Colour, following the edge', 'color', 'along'], ['Colour, one per side', 'color', 'sides'],
    ['Smear', 'smear', null], ['Inpaint', 'inpaint', null],
  ];
  const METHOD_ABOUT = /** @type {Record<string, string>} */ ({
    auto: 'Colour for plain borders, mirror for everything else.',
    replicate: 'Stretches the outermost pixels outward.',
    mirror: 'Reflects the card border at the cut line.',
    color: 'Fills with the border colour sampled near the edge.',
    smear: 'Continues the edge and softens it with distance.',
    inpaint: 'Fills from the surroundings (Telea); slow on large cards.',
  });
  const UNIT_SHORT = /** @type {Record<string, string>} */ ({ mm: 'mm', in: 'in', pt: 'pt', px: 'px', '%': '%' });
  const METHOD_NAMES = /** @type {Record<string, string>} */ ({
    replicate: 'replicate', mirror: 'mirror', color: 'colour', smear: 'smear', inpaint: 'inpaint',
  });

  /** @template {Element} T @param {string} sel @returns {T} */
  const $ = (sel) => /** @type {T} */ (/** @type {unknown} */ (document.querySelector(sel)));
  const form = /** @type {HTMLFormElement} */ ($('[data-role="form"]'));
  const stage = /** @type {HTMLElement} */ ($('[data-role="stage"]'));
  const canvas = /** @type {HTMLCanvasElement} */ ($('[data-role="canvas"]'));
  const compareEl = /** @type {HTMLElement} */ ($('[data-role="compare"]'));
  const busyEl = /** @type {HTMLElement} */ ($('[data-role="busy"]'));
  const fileInput = /** @type {HTMLInputElement} */ ($('[data-role="file"]'));
  const guidesBox = /** @type {HTMLInputElement} */ ($('[data-role="guides"]'));
  const zoomSel = /** @type {HTMLSelectElement} */ ($('[data-role="zoom"]'));
  /** @param {string} name */
  const field = (name) => /** @type {HTMLInputElement & HTMLSelectElement} */ (form.elements.namedItem(name));

  /** @type {{name: string, pixels: ImageData, bitmap: ImageBitmap} | null} */
  let source = null;
  /** @type {{name: string, width: number, pixels: ImageData} | null} card at the chosen resolution */
  let card = null;
  /** @type {ReturnType<typeof B.addBleed> | null} */
  let result = null;
  const outCanvas = document.createElement('canvas');
  let view = 'single';
  let generation = 0;
  let timer = 0;

  // ==========================================================================
  // Section: settings — form <-> options, persisted in localStorage
  // ==========================================================================

  const SIDES = ['top', 'right', 'bottom', 'left'];
  const NUMBERS = ['all', ...SIDES, 'smear_radius', 'inpaint_radius', 'inset', 'band'];
  const CHOICES = ['unit', 'method', 'color_mode', 'corners', 'resolution'];

  function readSettings() {
    /** @type {Record<string, any>} */
    const s = { perSide: field('perSide').checked, guides: guidesBox.checked };
    for (const n of [...NUMBERS, ...CHOICES]) s[n] = field(n).value;
    return s;
  }

  /** @param {Record<string, any>} s */
  function writeSettings(s) {
    for (const n of [...NUMBERS, ...CHOICES]) if (s[n] !== undefined) field(n).value = s[n];
    if (s.perSide !== undefined) field('perSide').checked = s.perSide;
    if (s.guides !== undefined) guidesBox.checked = s.guides;
  }

  function saveSettings() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(readSettings())); } catch { /* private mode */ }
  }

  function loadSettings() {
    try { writeSettings(JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}')); } catch { /* ignore */ }
  }

  /** The bleed spec for bleed.js, e.g. "0.125in" or "3mm 2mm 3mm 2mm". */
  function bleedSpec() {
    const unit = field('unit').value;
    const v = (/** @type {string} */ n) => `${Number(field(n).value) || 0}${unit}`;
    return field('perSide').checked ? SIDES.map(v).join(' ') : v('all');
  }

  /** Target print resolution, or null for the image's own pixels. */
  function chosenDpi() {
    const r = field('resolution').value;
    return r === 'original' ? null : Number(r);
  }

  /** @param {string} [method] @param {string | null} [colorMode] @returns {import('./bleed.js').BleedOptions} */
  function options(method, colorMode) {
    const band = Number(field('band').value);
    return {
      bleed: bleedSpec(),
      method: method ?? field('method').value,
      color_mode: colorMode ?? field('color_mode').value,
      inset: Math.max(0, Math.round(Number(field('inset').value) || 0)),
      band: band > 0 ? Math.round(band) : null,
      corners: field('corners').value,
      dpi: chosenDpi(),
      smear_radius: Math.max(1, Math.round(Number(field('smear_radius').value) || 2)),
      inpaint_radius: Math.max(1, Math.round(Number(field('inpaint_radius').value) || 5)),
    };
  }

  function syncVisibility() {
    const per = field('perSide').checked;
    for (const el of form.querySelectorAll('[data-side="all"]')) /** @type {HTMLElement} */ (el).hidden = per;
    for (const el of form.querySelectorAll('[data-side="each"]')) /** @type {HTMLElement} */ (el).hidden = !per;
    const m = field('method').value;
    $('[data-role="method-about"]').textContent = METHOD_ABOUT[m] ?? '';
    for (const el of form.querySelectorAll('[data-role="unit"]')) el.textContent = UNIT_SHORT[field('unit').value];
    for (const el of form.querySelectorAll('[data-for]')) {
      const f = /** @type {HTMLElement} */ (el).dataset.for;
      /** @type {HTMLElement} */ (el).hidden = !(f === m || (f === 'color' && m === 'auto'));
    }
    for (const el of document.querySelectorAll('[data-needs="image"]')) /** @type {HTMLButtonElement} */ (el).disabled = !source;
    for (const el of document.querySelectorAll('[data-view]')) {
      el.classList.toggle('toolbar__button--active', /** @type {HTMLElement} */ (el).dataset.view === view);
    }
  }

  // ==========================================================================
  // Section: image loading and resampling
  // ==========================================================================

  /** @param {File} file */
  async function openFile(file) {
    let bitmap;
    try {
      bitmap = await createImageBitmap(file, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    } catch {
      toast(`Could not read ${file.name} as an image`, 'error');
      return;
    }
    source = { name: file.name, bitmap, pixels: toPixels(bitmap, bitmap.width, bitmap.height) };
    card = null;
    $('[data-role="file-name"]').textContent = `${file.name} · ${bitmap.width} × ${bitmap.height} px`;
    $('[data-role="empty"]').hidden = true;
    const original = /** @type {HTMLOptionElement} */ ($('[data-role="original"]'));
    original.textContent = `Original (${B.cardDpi(bitmap.width).toFixed(0)} dpi)`;
    syncVisibility();
    schedule(0);
  }

  /** @param {CanvasImageSource} img @param {number} w @param {number} h */
  function toPixels(img, w, h) {
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const ctx = /** @type {CanvasRenderingContext2D} */ (c.getContext('2d', { willReadFrequently: true }));
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, 0, 0, w, h);
    return ctx.getImageData(0, 0, w, h);
  }

  /** The card at the chosen resolution (cached). */
  function currentCard() {
    if (!source) return null;
    const dpi = chosenDpi();
    const width = dpi ? Math.round(dpi * B.CARD_W_MM / B.MM_PER_INCH) : source.bitmap.width;
    if (!card || card.width !== width || card.name !== source.name) {
      const pixels = width === source.bitmap.width ? source.pixels
        : toPixels(source.bitmap, width, Math.round(source.bitmap.height * width / source.bitmap.width));
      card = { name: source.name, width, pixels };
    }
    return card;
  }

  // ==========================================================================
  // Section: compute and render
  // ==========================================================================

  /** Recompute after `delay` ms (inputs are debounced). @param {number} [delay] */
  function schedule(delay = 150) {
    clearTimeout(timer);
    timer = window.setTimeout(() => { void run(); }, delay);
  }

  const nextFrame = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));

  async function run() {
    saveSettings();
    syncVisibility();
    const c = currentCard();
    updateBleedInfo(c);
    if (!c) return;
    const gen = ++generation;
    if (view === 'compare') { await runCompare(c, gen); return; }
    busyEl.hidden = false;
    await nextFrame();
    if (gen !== generation) return;
    try {
      const t0 = performance.now();
      result = B.addBleed(c.pixels, options());
      render();
      updateInfo(c, performance.now() - t0);
    } catch (e) {
      setHint('bleed-px', /** @type {Error} */ (e).message, true);
    } finally {
      if (gen === generation) busyEl.hidden = true;
    }
  }

  /** @param {{pixels: ImageData, width: number} | null} c */
  function updateBleedInfo(c) {
    if (!c) { setHint('bleed-px', ''); return; }
    const dpi = chosenDpi() || B.cardDpi(c.width);
    try {
      const pad = B.parseLengths(bleedSpec(), dpi, c.width);
      setHint('bleed-px', `${B.formatPad(pad)} at ${dpi.toFixed(dpi % 1 ? 1 : 0)} dpi`);
    } catch (e) {
      setHint('bleed-px', /** @type {Error} */ (e).message, true);
    }
  }

  /** @param {{pixels: ImageData, width: number}} c @param {number} ms */
  function updateInfo(c, ms) {
    if (!result) return;
    const { width: w, height: h } = result.image;
    const mm = (/** @type {number} */ px) => (px / result.dpi * B.MM_PER_INCH).toFixed(1);
    setHint('size', `Card ${c.pixels.width} × ${c.pixels.height} px; with bleed ${w} × ${h} px = ${mm(w)} × ${mm(h)} mm at ${result.dpi.toFixed(result.dpi % 1 ? 1 : 0)} dpi.`);
    const chosen = field('method').value === 'auto'
      ? `Automatic chose ${METHOD_NAMES[result.method]}: the border is ${result.method === 'color' ? 'plain' : 'not plain'}.` : '';
    setHint('method-info', `${chosen} ${ms > 300 ? `Took ${(ms / 1000).toFixed(1)} s.` : ''}`.trim());
  }

  /** @param {string} role @param {string} text @param {boolean} [warn] */
  function setHint(role, text, warn = false) {
    const el = $(`[data-role="${role}"]`);
    el.textContent = text;
    el.classList.toggle('bleed-panel__hint--warn', warn);
  }

  /** Display scale: image px -> CSS px. */
  function displayScale() {
    if (!result) return 1;
    const z = zoomSel.value;
    if (z !== 'fit') return Number(z);
    const pad = 24;
    return Math.min((stage.clientWidth - pad) / result.image.width, (stage.clientHeight - pad) / result.image.height);
  }

  function render() {
    if (!result) return;
    const { width: w, height: h } = result.image;
    outCanvas.width = w; outCanvas.height = h;
    /** @type {CanvasRenderingContext2D} */ (outCanvas.getContext('2d')).putImageData(/** @type {ImageData} */ (result.image), 0, 0);
    draw();
  }

  function draw() {
    canvas.hidden = view !== 'single' || !result;
    compareEl.hidden = view !== 'compare';
    stage.classList.toggle('bleed-stage--scroll', zoomSel.value !== 'fit');
    if (!result || view !== 'single') return;
    const s = displayScale(), dpr = window.devicePixelRatio || 1;
    const cw = result.image.width * s, ch = result.image.height * s;
    canvas.style.width = `${cw}px`; canvas.style.height = `${ch}px`;
    canvas.width = Math.round(cw * dpr); canvas.height = Math.round(ch * dpr);
    const ctx = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
    ctx.imageSmoothingEnabled = s * dpr < 1;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(outCanvas, 0, 0, canvas.width, canvas.height);
    if (guidesBox.checked) drawGuides(ctx, result, s * dpr, dpr);
  }

  /**
   * Cut line (the card outline with its rounded corners) and safe area (cut line moved inward by the bleed).
   * @param {CanvasRenderingContext2D} ctx @param {NonNullable<typeof result>} r @param {number} s px scale @param {number} dpr
   */
  function drawGuides(ctx, r, s, dpr) {
    const [t, rt, b, l] = r.pad;
    const cw = r.image.width - l - rt, ch = r.image.height - t - b;
    const rad = CORNER_RADIUS_RATIO * cw * s;
    ctx.save();
    ctx.lineWidth = 1.5 * dpr;
    ctx.strokeStyle = '#ff3df5'; // same as .bleed-panel__swatch--cut
    ctx.beginPath();
    ctx.roundRect(l * s, t * s, cw * s, ch * s, rad);
    ctx.stroke();
    ctx.setLineDash([6 * dpr, 4 * dpr]);
    ctx.strokeStyle = '#3df5ff'; // same as .bleed-panel__swatch--safe
    ctx.strokeRect((2 * l) * s, (2 * t) * s, (cw - l - rt) * s, (ch - t - b) * s);
    ctx.restore();
  }

  /** @param {{pixels: ImageData}} c @param {number} gen */
  async function runCompare(c, gen) {
    compareEl.replaceChildren();
    draw();
    const opts = options();
    for (const [label, method, mode] of VARIANTS) {
      const tile = document.createElement('button');
      tile.type = 'button';
      tile.className = 'bleed-compare__tile';
      const selected = method === opts.method && (method !== 'color' || mode === opts.color_mode);
      tile.classList.toggle('bleed-compare__tile--selected', selected);
      tile.title = `Use ${label.toLowerCase()}`;
      const name = document.createElement('span');
      name.className = 'bleed-compare__label';
      name.textContent = `${label} …`;
      const cv = document.createElement('canvas');
      cv.className = 'bleed-compare__canvas';
      tile.append(name, cv);
      tile.addEventListener('click', () => {
        field('method').value = /** @type {string} */ (method);
        if (mode) field('color_mode').value = mode;
        setView('single');
      });
      compareEl.append(tile);
    }
    const tiles = [...compareEl.children];
    for (let i = 0; i < VARIANTS.length; i++) {
      await nextFrame();
      if (gen !== generation) return;
      const [label, method, mode] = VARIANTS[i];
      const label_ = /** @type {HTMLElement} */ (tiles[i].firstChild);
      try {
        const t0 = performance.now();
        const r = B.addBleed(c.pixels, options(/** @type {string} */ (method), mode));
        const ms = performance.now() - t0;
        const auto = method === 'auto' ? `: ${METHOD_NAMES[r.method]}` : '';
        label_.textContent = `${label}${auto}${ms > 300 ? ` · ${(ms / 1000).toFixed(1)} s` : ''}`;
        drawThumb(/** @type {HTMLCanvasElement} */ (tiles[i].lastChild), r);
      } catch (e) {
        label_.textContent = `${label}: ${/** @type {Error} */ (e).message}`;
      }
    }
  }

  /** @param {HTMLCanvasElement} cv @param {ReturnType<typeof B.addBleed>} r */
  function drawThumb(cv, r) {
    const full = document.createElement('canvas');
    full.width = r.image.width; full.height = r.image.height;
    /** @type {CanvasRenderingContext2D} */ (full.getContext('2d')).putImageData(/** @type {ImageData} */ (r.image), 0, 0);
    const dpr = window.devicePixelRatio || 1;
    const cssW = Math.min(300, r.image.width);
    const s = cssW / r.image.width;
    cv.style.width = `${cssW}px`;
    cv.width = Math.round(r.image.width * s * dpr); cv.height = Math.round(r.image.height * s * dpr);
    const ctx = /** @type {CanvasRenderingContext2D} */ (cv.getContext('2d'));
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(full, 0, 0, cv.width, cv.height);
    if (guidesBox.checked) drawGuides(ctx, r, s * dpr, dpr);
  }

  /** @param {string} v */
  function setView(v) {
    view = v;
    syncVisibility();
    schedule(0);
  }

  // ==========================================================================
  // Section: actions — download, presets, unit conversion, toast
  // ==========================================================================

  function download() {
    if (!result || !source) return;
    const dpi = result.dpi;
    const name = `${W.stem(source.name)}-bleed.png`;
    outCanvas.toBlob((blob) => {
      if (!blob) { toast('Could not encode the PNG', 'error'); return; }
      W.withDpi(blob, dpi).then((b) => { W.downloadBlob(b, name); toast(`Saved ${name}`, 'ok'); },
        () => toast('Could not write the dpi into the PNG', 'error'));
    }, 'image/png');
  }

  /** @param {string} preset e.g. "0.125 in" */
  function applyPreset(preset) {
    const [value, unit] = preset.split(' ');
    field('unit').value = unit;
    field('perSide').checked = false;
    field('all').value = value;
    previousUnit = unit;
    schedule(0);
  }

  /** Convert the bleed values when the unit changes, so the bleed stays the same size. */
  let previousUnit = '';
  function convertUnit() {
    const c = currentCard();
    const to = field('unit').value, from = previousUnit;
    previousUnit = to;
    if (!c || !from || from === to) return;
    const dpi = chosenDpi() || B.cardDpi(c.width);
    const onePx = B.parseLength(`1${to}`, dpi, c.width);
    for (const n of ['all', ...SIDES]) {
      const el = field(n);
      if (el.value === '') continue;
      const px = B.parseLength(`${Number(el.value) || 0}${from}`, dpi, c.width);
      el.value = String(Math.round(px / onePx * 1000) / 1000);
    }
  }

  /** @param {string} text @param {'ok' | 'error' | ''} [kind] */
  function toast(text, kind = '') {
    const el = document.createElement('div');
    el.className = `toast${kind ? ` toast--${kind}` : ''}`;
    el.textContent = text;
    $('[data-role="toasts"]').append(el);
    requestAnimationFrame(() => el.classList.add('toast--visible'));
    setTimeout(() => { el.classList.remove('toast--visible'); setTimeout(() => el.remove(), 300); }, 2500);
  }

  // ==========================================================================
  // Section: wiring
  // ==========================================================================

  loadSettings();
  previousUnit = field('unit').value;
  syncVisibility();

  form.addEventListener('input', (e) => {
    const t = /** @type {HTMLInputElement} */ (e.target);
    if (t.name === 'unit') convertUnit();
    if (t.name === 'perSide' && t.checked) for (const n of SIDES) if (field(n).value === '') field(n).value = field('all').value;
    if (t.name === 'resolution') card = null;
    schedule(t.type === 'number' ? 300 : 0);
  });
  for (const el of document.querySelectorAll('[data-preset]')) {
    el.addEventListener('click', () => applyPreset(/** @type {string} */ (/** @type {HTMLElement} */ (el).dataset.preset)));
  }
  for (const el of document.querySelectorAll('[data-view]')) {
    el.addEventListener('click', () => setView(/** @type {string} */ (/** @type {HTMLElement} */ (el).dataset.view)));
  }
  guidesBox.addEventListener('change', () => { saveSettings(); if (view === 'compare') schedule(0); else draw(); });
  zoomSel.addEventListener('change', draw);
  window.addEventListener('resize', draw);
  $('[data-action="open"]').addEventListener('click', () => fileInput.click());
  $('[data-action="download"]').addEventListener('click', download);
  fileInput.addEventListener('change', () => { if (fileInput.files?.[0]) void openFile(fileInput.files[0]); fileInput.value = ''; });

  stage.addEventListener('dragover', (e) => { e.preventDefault(); stage.classList.add('viewer--drop'); });
  stage.addEventListener('dragleave', () => stage.classList.remove('viewer--drop'));
  stage.addEventListener('drop', (e) => {
    e.preventDefault();
    stage.classList.remove('viewer--drop');
    const f = e.dataTransfer?.files?.[0];
    if (f) void openFile(f);
  });
  window.addEventListener('paste', (e) => {
    const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith('image/'));
    if (f) void openFile(f);
  });
  window.addEventListener('keydown', (e) => {
    const tag = /** @type {HTMLElement} */ (e.target).tagName;
    if (e.ctrlKey || e.metaKey || e.altKey || ['INPUT', 'SELECT', 'TEXTAREA'].includes(tag)) return;
    if (e.key === 'g' || e.key === 'G') { guidesBox.checked = !guidesBox.checked; guidesBox.dispatchEvent(new Event('change')); }
    if ((e.key === 'c' || e.key === 'C') && source) setView(view === 'single' ? 'compare' : 'single');
  });

  /** For the end-to-end test and the console. */
  CS.bleedApp = { openFile, options, get result() { return result; }, get busy() { return !busyEl.hidden; }, get view() { return view; } };
})(/** @type {any} */ (globalThis).CS ??= {});
