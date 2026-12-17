// @ts-check
/* Composition: creates the store and the components, loads images, talks to the bridge,
 * restores and autosaves picks, and handles global keyboard shortcuts.
 */
(function (CS) {
  'use strict';

  const P = CS.picker, S = CS.storage, W = CS.warp, UI = CS.ui;

  /** @param {string} sel @returns {any} */
  const $ = (sel) => document.querySelector(sel);

  // ==========================================================================
  // Section: state and image source
  // ==========================================================================

  const store = P.createStore();
  /** @type {ImageBitmap | HTMLImageElement | null} */
  let bitmap = null;
  /** @type {any} */
  let sourcePx = null;
  /** @type {any[]} */
  let bridgeImages = [];
  let loadToken = 0; // ignores results of loads that were superseded

  const getImage = () => bitmap;
  const getSource = () => (bitmap ? (sourcePx ||= W.sourcePixels(bitmap)) : null);

  /** Decode a blob, applying EXIF orientation (ImageBitmap, or an <img> as fallback). @param {Blob} blob */
  async function decode(blob) {
    try {
      return await createImageBitmap(blob, { imageOrientation: 'from-image' });
    } catch {
      const url = URL.createObjectURL(blob);
      const img = new Image();
      img.src = url;
      try { await img.decode(); } finally { setTimeout(() => URL.revokeObjectURL(url), 1000); }
      return img;
    }
  }

  /** @param {ImageBitmap | HTMLImageElement} img */
  const dims = (img) => ('naturalWidth' in img ? { w: img.naturalWidth, h: img.naturalHeight } : { w: img.width, h: img.height });

  // ==========================================================================
  // Section: components
  // ==========================================================================

  const toasts = UI.createToasts($('[data-role="toasts"]'));
  const dialog = UI.createDialog($('[data-role="dialog"]'));
  const viewerRoot = $('[data-role="viewer"]');
  const menu = UI.createRadialMenu(viewerRoot, store);

  const bridge = S.createBridge({
    onStatus(b) {
      const prev = store.getState().bridge.status;
      store.dispatch({ type: 'setBridge', bridge: b });
      if (b.status === 'connected' && prev !== 'connected') onBridgeConnected();
    },
  });

  /** @type {any} */
  let minimap = null;
  const viewer = CS.viewer.createViewer(viewerRoot, store, {
    getImage,
    getOverlays: () => layerPanel.overlays(),
    onTapHit: (/** @type {any} */ hit, /** @type {any} */ at) => menu.open(hit, at),
    onMenu: (/** @type {any} */ hit, /** @type {any} */ at) => menu.open(hit, at),
    onTapEmpty: () => {
      if (menu.isOpen) { menu.close(); return true; }
      return false;
    },
    onViewChange: () => { if (minimap) minimap.update(); },
  });
  minimap = CS.viewer.createMinimap(viewerRoot, store, viewer, getImage);

  const toolbar = UI.createToolbar($('[data-role="toolbar"]'), store, onAction);
  const chip = UI.createStatusChip($('.backend-group'), () => checkBridge(true));
  const info = UI.createInfoPanel($('.info-panel'));
  const preview = UI.createPreviewPanel($('.preview-panel'), store, getSource);
  const mini = UI.createMiniPreview($('.mini-preview'), store, getSource);
  const layerPanel = CS.layers.createLayerPanel($('.layer-panel'), store, bridge, {
    onChange: () => viewer.requestDraw(),
    onError: (/** @type {string} */ msg) => toasts.show(msg, 'error'),
    onNeedBridge: () => requireBridge(),
  });
  const side = UI.createSidePanel($('[data-role="side"]'), (/** @type {string} */ tab) => {
    preview.setVisible(tab === 'output');
    scheduleUI();
  });

  // DOM updates are batched per frame (the canvas has its own loop)
  let uiFrame = 0;
  function scheduleUI() {
    if (!uiFrame) uiFrame = requestAnimationFrame(updateUI);
  }
  function updateUI() {
    uiFrame = 0;
    const s = store.getState();
    toolbar.update(s);
    chip.update(s);
    if (side.current === 'info') info.update(s);
    if (side.current === 'layers') layerPanel.update(s);
    $('[data-role="empty"]').hidden = !!s.image;
  }

  store.subscribe((/** @type {any} */ s, /** @type {any} */ prev) => {
    scheduleUI();
    mini.update();
    if (s.points !== prev.points || s.pinned !== prev.pinned || s.image !== prev.image) preview.update();
    if (s.image && s.image === prev.image && (s.points !== prev.points || s.pinned !== prev.pinned)) autosave();
    if (menu.isOpen && s.image !== prev.image) menu.close();
  });

  // ==========================================================================
  // Section: loading images and restoring picks
  // ==========================================================================

  /** @param {any} info @param {ImageBitmap | HTMLImageElement} img */
  function setImage(info, img) {
    bitmap = img;
    sourcePx = null;
    layerPanel.clear();
    store.dispatch({ type: 'loadImage', image: info });
  }

  /** @param {File} file */
  async function openFile(file) {
    const token = ++loadToken;
    try {
      const buf = await file.arrayBuffer();
      const [sha, img] = await Promise.all([S.sha256(buf), decode(file)]);
      if (token !== loadToken) return;
      const { w, h } = dims(img);
      setImage({ name: file.name || 'pasted image', sha256: sha, width: w, height: h, source: 'file', path: null, orientation: 'browser' }, img);
      let annotation = null;
      if (bridge.connected) annotation = (await bridge.picks(sha).catch(() => ({ annotation: null }))).annotation;
      if (token === loadToken) await offerRestore(sha, annotation);
    } catch (err) {
      toasts.show(`Could not open the image: ${/** @type {Error} */ (err).message}`, 'error', 6000);
    }
  }

  /** @param {string} path */
  async function openBridgeImage(path) {
    if (!path) return;
    const token = ++loadToken;
    try {
      const entry = bridgeImages.find((im) => im.path === path) || (await refreshImages()).find((im) => im.path === path);
      if (!entry) throw new Error(`not offered by the backend: ${path}`);
      const img = await decode(await bridge.image(path));
      if (token !== loadToken) return;
      const { w, h } = dims(img);
      setImage({ name: entry.name, sha256: entry.sha256, width: w, height: h, source: 'bridge', path, orientation: 'pipeline' }, img);
      toolbar.select.value = path;
      history.replaceState(null, '', `?image=${encodeURIComponent(path)}`);
      detect(path);
      await offerRestore(entry.sha256, entry.annotation);
    } catch (err) {
      toasts.show(`Could not open ${path}: ${/** @type {Error} */ (err).message}`, 'error', 6000);
    }
  }

  /** Ask the pipeline for the detected quad, sides, warnings and layers. @param {string} path */
  async function detect(path) {
    store.dispatch({ type: 'setHint', hint: null });
    try {
      const hint = await bridge.detect(path);
      const s = store.getState();
      if (s.image && s.image.path === path) store.dispatch({ type: 'setHint', hint });
    } catch (err) {
      const s = store.getState();
      if (s.image && s.image.path === path) store.dispatch({ type: 'setHint', hint: { error: /** @type {Error} */ (err).message, layers: [] } });
    }
  }

  /** @param {string} iso */
  const when = (iso) => (iso ? new Date(iso).toLocaleString() : 'unknown date');

  /**
   * Offer earlier picks of the same image (same content hash): the local autosave and/or
   * the saved annotation; the newer one is the default.
   * @param {string} sha @param {any} annotation
   */
  async function offerRestore(sha, annotation) {
    const local = S.loadLocal(sha);
    /** @param {any} p */
    const describe = (p) => {
      const pins = Object.keys(p.pinned || {}).length;
      return `${S.countPoints(p)} points${pins ? ` + ${pins} pinned` : ''}`;
    };
    const localN = local ? S.countPoints(local) + Object.keys(local.pinned || {}).length : 0;
    /** @type {{label: string, value: string, primary?: boolean, time: number}[]} */
    const options = [];
    if (localN > 0) options.push({ label: `My last picks (${describe(local)}, ${when(local.savedAt)})`, value: 'local', time: Date.parse(local.savedAt) || 0 });
    const same = local && annotation && annotation.points
      && JSON.stringify(normalisePicks(local)) === JSON.stringify(normalisePicks(annotation));
    if (same) options.length = 0; // the autosave holds exactly what was saved: offer it once
    if (annotation && annotation.quad) {
      const what = annotation.points && S.countPoints(annotation) ? describe(annotation) : 'reference corners';
      options.push({ label: `Saved annotation (${what}, ${annotation.saved_at ? when(annotation.saved_at) : annotation.checked_by || 'checked'})`,
        value: 'annotation', time: Date.parse(annotation.saved_at) || 0 });
    }
    if (!options.length) return;
    options.sort((a, b) => b.time - a.time);
    options[0].primary = true;
    const choice = await dialog.ask({
      title: 'Restore points?',
      message: 'This image was picked before (recognised by its content, whatever its file name).',
      buttons: [...options, { label: 'Start fresh', value: 'fresh' }],
    });
    if (choice === 'local') {
      store.dispatch({ type: 'restorePicks', picks: local });
    } else if (choice === 'annotation') {
      if (annotation.points && S.countPoints(annotation) > 0) store.dispatch({ type: 'restorePicks', picks: annotation, dirty: false });
      else {
        store.dispatch({ type: 'adoptQuad', quad: annotation.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] })) });
        store.dispatch({ type: 'markSaved' });
      }
      toasts.show('Annotation loaded.', 'ok');
    }
  }

  /** Points and pins only, rounded like the saved form (to compare autosave and annotation). @param {any} picks */
  function normalisePicks(picks) {
    const r = (/** @type {number[]} */ xy) => [Math.round(xy[0] * 100) / 100, Math.round(xy[1] * 100) / 100];
    const points = {}, pinned = {};
    for (const e of P.EDGES) /** @type {any} */ (points)[e] = ((picks.points || {})[e] || []).map(r);
    for (const c of P.CORNERS) if (picks.pinned && picks.pinned[c]) /** @type {any} */ (pinned)[c] = r(picks.pinned[c]);
    return { points, pinned };
  }

  let autosaveTimer = /** @type {ReturnType<typeof setTimeout> | null} */ (null);
  function autosave() {
    if (autosaveTimer) clearTimeout(autosaveTimer);
    autosaveTimer = setTimeout(() => {
      autosaveTimer = null;
      const s = store.getState();
      if (!s.image) return;
      const picks = P.picks(s);
      if (S.countPoints(picks) === 0 && !Object.keys(picks.pinned).length) S.removeLocal(s.image.sha256);
      else S.saveLocal(s.image.sha256, s.image.name, picks);
    }, 400);
  }

  // ==========================================================================
  // Section: bridge — connection, image list, saving
  // ==========================================================================

  async function refreshImages() {
    try {
      const data = await bridge.images();
      bridgeImages = data.images || [];
      const s = store.getState();
      toolbar.setImages(bridgeImages, s.image && s.image.path);
    } catch (err) {
      toasts.show(`Image list failed: ${/** @type {Error} */ (err).message}`, 'error');
    }
    return bridgeImages;
  }

  async function onBridgeConnected() {
    await refreshImages();
    const s = store.getState();
    const wanted = new URLSearchParams(location.search).get('image');
    if (!s.image && wanted) openBridgeImage(wanted);
    else if (s.image && s.image.path && (!s.hint || s.hint.error)) detect(s.image.path);
  }

  /** Manual check (status chip). @param {boolean} verbose */
  async function checkBridge(verbose) {
    if (!bridge.available) {
      toasts.show('Opened as a file: start `uv run scripts/serve_picker.py` and open its URL to use the backend.', 'info', 7000);
      return false;
    }
    const ok = await bridge.check();
    if (verbose) toasts.show(ok ? 'Backend connected.' : 'Backend not reachable.', ok ? 'ok' : 'error');
    return ok;
  }

  /** Make sure the bridge is there before a bridge feature runs (pings now if needed). */
  async function requireBridge() {
    if (bridge.connected) return true;
    const ok = await checkBridge(false);
    if (!ok && bridge.available) toasts.show('Backend not reachable; this needs `scripts/serve_picker.py`.', 'error');
    return ok;
  }

  async function save() {
    const s = store.getState();
    const d = P.derive(s);
    if (!s.image || !d.quad) return;
    if (!s.image.path) {
      toasts.show('Saving to annotations needs an image from the backend list; use JSON to download the corners.', 'error', 6000);
      return;
    }
    if (!d.convex && (await dialog.ask({ title: 'Save a non-convex quad?', message: 'The corners do not form a convex quadrilateral.',
      buttons: [{ label: 'Save anyway', value: 'yes' }, { label: 'Cancel', value: 'no', primary: true }] })) !== 'yes') return;
    try {
      const r2 = (/** @type {number} */ v) => Math.round(v * 100) / 100;
      const res = await bridge.save({ path: s.image.path, quad: d.quad.map((/** @type {any} */ p) => [r2(p.x), r2(p.y)]), ...P.picks(s), note: '' });
      store.dispatch({ type: 'markSaved' });
      const entry = bridgeImages.find((im) => im.path === s.image.path);
      if (entry) { entry.annotation = res.annotation; toolbar.setImages(bridgeImages, s.image.path); }
      toasts.show('Saved to data/annotations.jsonl.', 'ok');
    } catch (err) {
      toasts.show(`Save failed: ${/** @type {Error} */ (err).message}`, 'error', 6000);
    }
  }

  // ==========================================================================
  // Section: actions — toolbar buttons
  // ==========================================================================

  /** Set the context aid by its combo value; without one, step to the next. @param {string} [value] */
  function setAid(value) {
    const i = UI.AIDS.findIndex((a) => a.value === UI.aidValue(store.getState()));
    const aid = UI.AIDS.find((a) => a.value === value) || UI.AIDS[(i + 1) % UI.AIDS.length];
    store.dispatch({ type: 'setAid', mask: aid.mask, preview: aid.preview });
  }

  /** @param {string} action @param {HTMLElement} el @param {string} [value] from a combo button */
  async function onAction(action, el, value) {
    const s = store.getState();
    if (el.hasAttribute('data-bridge') && !(await requireBridge())) return;
    switch (action) {
      case 'open-file': $('[data-role="file"]').click(); break;
      case 'open-bridge-image': openBridgeImage(/** @type {HTMLSelectElement} */ (el).value); break;
      case 'edge': store.dispatch({ type: 'setActiveEdge', edge: el.dataset.edge }); break;
      case 'line-mode': store.dispatch(value ? { type: 'setLineMode', mode: value } : { type: 'toggleLineMode' }); break;
      case 'aid': setAid(value); break;
      case 'help': dialog.info('Help', UI.helpHTML()); break;
      case 'export': onAction(`export-${value}`, el); break;
      case 'undo': store.dispatch({ type: 'undo' }); break;
      case 'redo': store.dispatch({ type: 'redo' }); break;
      case 'clear': store.dispatch({ type: 'clearPoints' }); break;
      case 'fit': viewer.fit(); break;
      case 'hint-toggle':
        if (!s.image) break;
        if (!s.image.path) { toasts.show('The hint needs an image from the backend list.', 'info'); break; }
        if (!s.hint || s.hint.error) { store.dispatch({ type: 'setShowHint', show: true }); detect(s.image.path); }
        else store.dispatch({ type: 'setShowHint', show: !s.showHint });
        break;
      case 'hint-adopt':
        if (!s.image || !s.image.path) { toasts.show('Adopting needs an image from the backend list.', 'info'); break; }
        if (!s.hint || !s.hint.quad) { toasts.show(s.hint && s.hint.error ? `No detection: ${s.hint.error}` : 'The detection is still running…', 'info'); break; }
        store.dispatch({ type: 'adoptQuad', quad: s.hint.quad.map((/** @type {number[]} */ p) => ({ x: p[0], y: p[1] })) });
        toasts.show('Detected outline adopted: 2 points per edge. Undo with Ctrl+Z.', 'ok');
        break;
      case 'save': save(); break;
      case 'export-png': {
        const out = preview.output();
        if (!out || !s.image) { toasts.show('No output yet: the quad is incomplete or not convex.', 'error'); break; }
        await W.downloadPNG(out, `${W.stem(s.image.name)}_card.png`, preview.dpi());
        const f = preview.upscale();
        if (f) toasts.show(`Note: the card is upscaled ×${f.toFixed(2)} over the photo's resolution; it gains no detail.`, 'info', 5000);
        break;
      }
      case 'export-json':
        if (s.image) W.downloadJSON(W.cornerRecord(s, P.derive(s)), `${W.stem(s.image.name)}_corners.json`);
        break;
      default: break;
    }
  }

  // ==========================================================================
  // Section: input — files, drag and drop, paste, keyboard
  // ==========================================================================

  const fileInput = $('[data-role="file"]');
  fileInput.addEventListener('change', () => {
    if (fileInput.files && fileInput.files[0]) openFile(fileInput.files[0]);
    fileInput.value = '';
  });

  viewerRoot.addEventListener('dragover', (/** @type {DragEvent} */ e) => { e.preventDefault(); viewerRoot.classList.add('viewer--drop'); });
  viewerRoot.addEventListener('dragleave', () => viewerRoot.classList.remove('viewer--drop'));
  viewerRoot.addEventListener('drop', (/** @type {DragEvent} */ e) => {
    e.preventDefault();
    viewerRoot.classList.remove('viewer--drop');
    const f = e.dataTransfer && [...e.dataTransfer.files].find((x) => x.type.startsWith('image/') || /\.(avif|webp)$/i.test(x.name));
    if (f) openFile(f);
  });
  window.addEventListener('paste', (e) => {
    const f = e.clipboardData && [...e.clipboardData.files].find((x) => x.type.startsWith('image/'));
    if (f) openFile(f);
  });

  /** Move the selection by (dx, dy) image px. @param {number} dx @param {number} dy */
  function nudge(dx, dy) {
    const s = store.getState();
    const sel = s.selected;
    if (!sel) return false;
    if (sel.kind === 'point') {
      const p = s.points[sel.edge].find((/** @type {any} */ q) => q.id === sel.id);
      if (p) store.dispatch({ type: 'movePoint', edge: sel.edge, id: sel.id, x: p.x + dx, y: p.y + dy });
    } else {
      const c = P.derive(s).corners[sel.name];
      if (c) store.dispatch({ type: 'pinCorner', name: sel.name, x: c.x + dx, y: c.y + dy });
    }
    return true;
  }

  document.addEventListener('keydown', (e) => {
    const t = /** @type {HTMLElement} */ (e.target);
    if (t.closest('input, select, textarea') || $('[data-role="dialog"]').open) return;
    const s = store.getState();
    const mod = e.ctrlKey || e.metaKey;
    const k = e.key;
    let handled = true;
    if (mod && (k === 'z' || k === 'Z')) store.dispatch({ type: e.shiftKey ? 'redo' : 'undo' });
    else if (mod && (k === 'y' || k === 'Y')) store.dispatch({ type: 'redo' });
    else if (mod) handled = false;
    else if (k >= '1' && k <= '4') store.dispatch({ type: 'setActiveEdge', edge: P.EDGES[+k - 1] });
    else if (k === 'l' || k === 'L') store.dispatch({ type: 'toggleLineMode' });
    else if (k === 'a' || k === 'A') setAid();
    else if (k === 'p' || k === 'P') side.toggle();
    else if (k === '?') dialog.info('Help', UI.helpHTML());
    else if (k === 'f' || k === 'F') viewer.fit();
    else if (k === '+' || k === '=') viewer.zoomTo(viewer.getView().scale * 1.5);
    else if (k === '-') viewer.zoomTo(viewer.getView().scale / 1.5);
    else if (k === 'Escape') { menu.close(); store.dispatch({ type: 'select', selection: null }); }
    else if (k === 'Delete' || k === 'Backspace') {
      const sel = s.selected;
      if (sel && sel.kind === 'point') store.dispatch({ type: 'deletePoint', edge: sel.edge, id: sel.id });
      else if (sel && sel.kind === 'corner' && s.pinned[sel.name]) store.dispatch({ type: 'unpinCorner', name: sel.name });
      else handled = false;
      menu.close();
    } else if (k.startsWith('Arrow')) {
      const step = e.shiftKey ? 0.1 : 1;
      const [dx, dy] = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[k] || [0, 0];
      handled = nudge(dx, dy);
    } else handled = false;
    if (handled) e.preventDefault();
  });

  // ==========================================================================
  // Section: start
  // ==========================================================================

  if (window.innerWidth < 800) side.toggle(false); // after scheduleUI's state exists
  scheduleUI();
  bridge.start();
  CS.app = { store, viewer, bridge, openFile, openBridgeImage }; // handy in the console and for tests
})(/** @type {any} */ (globalThis).CS ??= {});
