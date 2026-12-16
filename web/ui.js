// @ts-check
/* DOM components. Markup lives in index.html; components find their elements via data-*
 * hooks, re-render from the store state, and report user intent through callbacks.
 * Pattern: create(root, store, ...) -> {update(state), ...}.
 */
(function (CS) {
  'use strict';

  const P = CS.picker;
  const W = CS.warp;

  /** @param {ParentNode} root @param {string} sel @returns {any} */
  const $ = (root, sel) => root.querySelector(sel);
  /** @param {ParentNode} root @param {string} sel @returns {any[]} */
  const $$ = (root, sel) => [...root.querySelectorAll(sel)];
  /** @param {string} s */
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c] || c);
  /** @param {number} v @param {number} [n] */
  const fmt = (v, n = 1) => (Number.isFinite(v) ? v.toFixed(n) : '–');
  const EDGE_LABEL = { top: 'Top', right: 'Right', bottom: 'Bottom', left: 'Left' };
  const BRIDGE_ACTIONS = new Set(['hint-toggle', 'hint-adopt', 'save']);

  // ==========================================================================
  // Section: toolbar — actions, edge buttons, modes (block: toolbar)
  // ==========================================================================

  /**
   * @param {HTMLElement} root the .toolbar element
   * @param {any} store
   * @param {(action: string, el: HTMLElement) => void} onAction
   */
  function createToolbar(root, store, onAction) {
    root.addEventListener('click', (e) => {
      const el = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
      if (el && root.contains(el)) onAction(/** @type {string} */ (el.dataset.action), el);
    });
    const select = $(root, '[data-role="images"]');
    select.addEventListener('change', () => onAction('open-bridge-image', select));

    /** @param {any} s */
    function update(s) {
      const d = P.derive(s);
      for (const btn of $$(root, '[data-action="edge"]')) {
        const e = btn.dataset.edge;
        const n = s.points[e].length;
        btn.classList.toggle('toolbar__button--active', s.activeEdge === e);
        btn.classList.toggle('toolbar__button--done', n >= P.MIN_POINTS);
        $(btn, '[data-role="count"]').textContent = String(n);
      }
      const mode = $(root, '[data-action="line-mode"]');
      mode.querySelector('[data-role="value"]').textContent = s.lineMode === 'fitted' ? 'fitted' : 'neighbours';
      for (const btn of $$(root, '[data-action="aid"]')) btn.classList.toggle('toolbar__button--active', btn.dataset.aid === s.aid);
      $(root, '[data-action="undo"]').disabled = !store.history.canUndo;
      $(root, '[data-action="redo"]').disabled = !store.history.canRedo;
      const hasImage = !!s.image, hasQuad = !!d.quad;
      for (const btn of $$(root, '[data-needs="image"]')) btn.disabled = !hasImage;
      for (const btn of $$(root, '[data-needs="quad"]')) btn.disabled = !hasQuad;
      const connected = s.bridge.status === 'connected';
      for (const btn of $$(root, '[data-bridge]')) {
        btn.classList.toggle('toolbar__button--unavailable', !connected);
        btn.title = connected ? btn.dataset.title || '' : 'Backend not connected (click to check)';
      }
      $(root, '[data-action="hint-toggle"]').classList.toggle('toolbar__button--active', s.showHint && !!s.hint);
      $(root, '[data-action="save"]').classList.toggle('toolbar__button--attention', s.dirty && hasQuad && connected && !!(s.image && s.image.path));
      select.hidden = !CS.storage || s.bridge.status === 'unavailable';
    }

    /** @param {any[]} images @param {string | null} current */
    function setImages(images, current) {
      select.innerHTML = '<option value="">Images from the backend…</option>' + images.map((im) =>
        `<option value="${esc(im.path)}"${im.path === current ? ' selected' : ''}>${im.annotation ? '✓ ' : ''}${esc(im.path)}</option>`).join('');
    }

    return { update, setImages, select };
  }

  // ==========================================================================
  // Section: status-chip — bridge connection state (block: status-chip)
  // ==========================================================================

  /** @param {HTMLElement} el the .status-chip button @param {() => void} onCheck */
  function createStatusChip(el, onCheck) {
    el.addEventListener('click', onCheck);
    const label = $(el, '.status-chip__label');
    const TEXT = { connected: 'backend', reconnecting: 'reconnecting…', offline: 'offline', unavailable: 'no backend' };
    /** @param {any} s */
    function update(s) {
      const b = s.bridge;
      for (const k of Object.keys(TEXT)) el.classList.toggle(`status-chip--${k}`, b.status === k);
      label.textContent = TEXT[/** @type {keyof TEXT} */ (b.status)] || b.status;
      const when = b.lastCheck ? `last check ${new Date(b.lastCheck).toLocaleTimeString()}` : 'not checked yet';
      el.title = b.status === 'unavailable'
        ? 'Opened as a file: start `uv run scripts/serve_picker.py` and open its URL for hints, layers and saving.'
        : `Python backend: ${b.status} (${when}). Click to check now.`;
    }
    return { update };
  }

  // ==========================================================================
  // Section: radial-menu — floating actions around a point or corner (block: radial-menu)
  // ==========================================================================

  /**
   * @param {HTMLElement} viewerRoot the element the menu is positioned in
   * @param {any} store
   */
  function createRadialMenu(viewerRoot, store) {
    const el = document.createElement('div');
    el.className = 'radial-menu';
    el.setAttribute('role', 'menu');
    viewerRoot.appendChild(el);
    /** @type {any} */
    let target = null;

    function close() {
      el.classList.remove('radial-menu--open');
      el.innerHTML = '';
      target = null;
    }

    /**
     * @param {any} hit point or corner hit from the viewer
     * @param {{x: number, y: number}} at position in viewer coordinates
     */
    function open(hit, at) {
      const s = store.getState();
      /** @type {{action: string, label: string, title: string, mod: string, edge?: string}[]} */
      const items = [];
      if (hit.kind === 'point') {
        items.push({ action: 'menu-delete', label: '🗑', title: 'Delete point (Del)', mod: 'delete' });
        for (const e of P.EDGES) {
          items.push({ action: 'menu-edge', edge: e, label: e[0].toUpperCase(), title: `Move to the ${e} edge`,
            mod: e === hit.edge ? 'edge radial-menu__item--current' : 'edge' });
        }
      } else {
        if (s.pinned[hit.name]) items.push({ action: 'menu-unpin', label: '⌖', title: 'Unpin: back to the line intersection', mod: 'unpin' });
        items.push({ action: 'menu-pin', label: '◆', title: 'Pin here', mod: 'pin' });
      }
      items.push({ action: 'menu-close', label: '✕', title: 'Close (Esc)', mod: 'close' });
      const R = 52;
      el.innerHTML = items.map((it, i) => {
        const ang = -Math.PI / 2 + (2 * Math.PI * i) / items.length;
        const x = Math.cos(ang) * R, y = Math.sin(ang) * R;
        const mods = it.mod.split(' ').map((m) => (m.startsWith('radial-menu__') ? m : `radial-menu__item--${m}`)).join(' ');
        return `<button type="button" role="menuitem" class="radial-menu__item ${mods}" style="--x:${x.toFixed(1)}px;--y:${y.toFixed(1)}px"
          data-action="${it.action}"${it.edge ? ` data-edge="${it.edge}"` : ''} title="${esc(it.title)}" aria-label="${esc(it.title)}">${esc(it.label)}</button>`;
      }).join('') + '<span class="radial-menu__hub"></span>';
      const box = viewerRoot.getBoundingClientRect();
      const x = Math.min(Math.max(at.x, R + 24), box.width - R - 24);
      const y = Math.min(Math.max(at.y, R + 24), box.height - R - 24);
      el.style.left = `${x}px`;
      el.style.top = `${y}px`;
      target = hit;
      el.classList.add('radial-menu--open');
      store.dispatch({ type: 'select', selection: hit.kind === 'point' ? { kind: 'point', edge: hit.edge, id: hit.id } : { kind: 'corner', name: hit.name } });
    }

    el.addEventListener('click', (e) => {
      const btn = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-action]'));
      if (!btn || !target) return;
      const t = target;
      switch (btn.dataset.action) {
        case 'menu-delete': store.dispatch({ type: 'deletePoint', edge: t.edge, id: t.id }); break;
        case 'menu-edge': store.dispatch({ type: 'setPointEdge', edge: t.edge, id: t.id, to: btn.dataset.edge }); break;
        case 'menu-unpin': store.dispatch({ type: 'unpinCorner', name: t.name }); break;
        case 'menu-pin': store.dispatch({ type: 'pinCorner', name: t.name, x: t.x, y: t.y }); break;
        default: break;
      }
      close();
    });

    return { open, close, get isOpen() { return !!target; } };
  }

  // ==========================================================================
  // Section: info-panel — picks, corners, detection details (block: info-panel)
  // ==========================================================================

  /** @param {HTMLElement} root the .info-panel element */
  function createInfoPanel(root) {
    /** @param {any} s */
    function update(s) {
      if (!s.image) { root.innerHTML = '<p class="info-panel__empty">No image loaded.</p>' + shortcuts(); return; }
      const d = P.derive(s);
      const im = s.image;
      const edgeRows = P.EDGES.map((e) => {
        const fit = d.lines[e];
        const rms = fit && fit.residuals.length >= 3 ? Math.sqrt(fit.residuals.reduce((a, r) => a + r * r, 0) / fit.residuals.length) : NaN;
        return `<tr><th scope="row"><span class="info-panel__swatch info-panel__swatch--${e}"></span>${EDGE_LABEL[e]}</th>
          <td>${s.points[e].length} pts</td><td>${fit ? (s.points[e].length >= 3 ? `rms ${fmt(rms, 2)} px` : 'exact') : 'needs 2'}</td></tr>`;
      }).join('');
      const cornerRows = P.CORNERS.map((c) => {
        const p = d.corners[c], dist = d.pinDistance[c];
        const status = s.pinned[c] ? 'pinned' : p ? 'intersection' : 'missing';
        const off = dist != null && dist >= 0.05
          ? `<span class="info-panel__offset${d.diagonal && dist / d.diagonal > 0.01 ? ' info-panel__offset--large' : ''}">${fmt(dist)} px${d.diagonal ? ` · ${fmt(100 * dist / d.diagonal, 2)} %` : ''} off</span>` : '';
        return `<tr><th scope="row">${c}</th><td>${p ? `${fmt(p.x)}, ${fmt(p.y)}` : '–'}</td><td>${status} ${off}</td></tr>`;
      }).join('');
      const quadState = !d.quad ? 'incomplete: every edge needs 2 points (or pin the corners)'
        : d.convex ? 'complete' : '<strong class="info-panel__warn">not convex: check the point order of the edges</strong>';
      root.innerHTML = `
        <h3 class="info-panel__title">${esc(im.name)}</h3>
        <p class="info-panel__meta">${im.width} × ${im.height} px · sha256 ${esc(im.sha256.slice(0, 12))}… · ${im.source === 'bridge' ? 'from backend (EXIF applied by the pipeline)' : 'local file (EXIF applied by the browser)'}</p>
        <table class="info-panel__table"><tbody>${edgeRows}</tbody></table>
        <table class="info-panel__table"><tbody>${cornerRows}</tbody></table>
        <p class="info-panel__status">Quad: ${quadState}</p>
        ${hintInfo(s.hint)}
        ${shortcuts()}`;
    }

    /** @param {any} hint */
    function hintInfo(hint) {
      if (!hint) return '';
      if (hint.error) return `<h4 class="info-panel__heading">Detection</h4><p class="info-panel__warn">${esc(hint.error)}</p>`;
      const m = hint.metrics || {};
      const warn = (hint.warnings || []).map((/** @type {any} */ w) => `<li class="info-panel__item"><code>${esc(w.code)}</code> ${esc(w.message || '')}</li>`).join('');
      const cand = (hint.candidates || []).map((/** @type {any} */ c) =>
        `<li class="info-panel__item"><span class="info-panel__dot" style="background:${esc(c.color)}"></span>#${c.rank} ${fmt(c.score, 3)} ${esc(c.source)}</li>`).join('');
      return `<h4 class="info-panel__heading">Detection (pipeline)</h4>
        <p class="info-panel__meta">ratio ${fmt(m.ratio, 3)} · confidence ${fmt(m.confidence, 2)} · ${hint.timings ? `${fmt(hint.timings.total, 1)} s` : ''}</p>
        ${warn ? `<ul class="info-panel__list">${warn}</ul>` : '<p class="info-panel__meta">no warnings</p>'}
        ${cand ? `<h4 class="info-panel__heading">Candidates</h4><ul class="info-panel__list">${cand}</ul>` : ''}`;
    }

    function shortcuts() {
      return `<details class="info-panel__help"><summary>Shortcuts</summary><ul class="info-panel__list">
        <li><kbd>1</kbd>–<kbd>4</kbd> active edge (top, right, bottom, left)</li>
        <li><kbd>L</kbd> help lines: fitted / neighbours</li>
        <li><kbd>F</kbd> fit view · <kbd>+</kbd>/<kbd>-</kbd> zoom</li>
        <li><kbd>←↑→↓</kbd> nudge selection 1 px (<kbd>Shift</kbd> 0.1 px)</li>
        <li><kbd>Del</kbd> delete point / unpin corner · <kbd>Esc</kbd> deselect</li>
        <li><kbd>Ctrl</kbd>+<kbd>Z</kbd> / <kbd>Ctrl</kbd>+<kbd>Y</kbd> undo / redo</li>
        <li>Drag a corner to pin it; drag a point onto the trash to delete it; tap a point for its menu.</li>
      </ul></details>`;
    }

    return { update };
  }

  // ==========================================================================
  // Section: preview-panel — full-size output and downloads (block: preview-panel)
  // ==========================================================================

  /**
   * @param {HTMLElement} root the .preview-panel element
   * @param {any} store
   * @param {() => any} getSource source pixels or null
   */
  function createPreviewPanel(root, store, getSource) {
    const canvas = $(root, '[data-role="output"]');
    const empty = $(root, '[data-role="empty"]');
    const inputs = { width: $(root, '[name="width"]'), margin: $(root, '[name="margin"]'), transparent: $(root, '[name="transparent"]') };
    /** @type {ImageData | null} */
    let last = null;
    /** @type {ReturnType<typeof setTimeout> | null} */
    let timer = null;
    let visible = true;

    function options() {
      return {
        width: Math.min(3000, Math.max(50, parseInt(inputs.width.value, 10) || 750)),
        margin: Math.min(500, Math.max(0, parseInt(inputs.margin.value, 10) || 0)),
        transparent: inputs.transparent.checked,
      };
    }

    function render() {
      timer = null;
      const s = store.getState();
      const d = P.derive(s);
      const src = d.quad && d.convex ? getSource() : null;
      last = src ? W.rectify(src, d.quad, options()) : null;
      canvas.hidden = !last;
      empty.hidden = !!last;
      empty.textContent = !s.image ? 'Open an image to start.' : !d.quad ? 'Place 2 points on every edge to see the straightened card.' : 'The quad is not convex.';
      if (last) W.putImage(canvas, last);
    }

    /** Re-render shortly after the last change (i.e. once a drag ends), not on every move. */
    function schedule() {
      if (!visible) return;
      if (timer) clearTimeout(timer);
      timer = setTimeout(render, 250);
    }

    for (const el of Object.values(inputs)) el.addEventListener('change', schedule);

    return {
      update: schedule,
      /** @param {boolean} on */
      setVisible(on) { visible = on; if (on) schedule(); },
      /** Current output, rendered now if needed. */
      output() { if (timer || !last) render(); return last; },
      options,
    };
  }

  // ==========================================================================
  // Section: mini-preview — small live rectified card while picking (block: mini-preview)
  // ==========================================================================

  /**
   * @param {HTMLElement} root the .mini-preview element (inside the viewer)
   * @param {any} store
   * @param {() => any} getSource
   */
  function createMiniPreview(root, store, getSource) {
    const canvas = $(root, '[data-role="mini"]');
    const header = $(root, '.mini-preview__header');
    const toggle = $(root, '[data-action="mini-toggle"]');
    let frame = 0;
    let collapsed = false;

    function render() {
      frame = 0;
      const s = store.getState();
      const on = s.aid === 'preview' || s.aid === 'both';
      const d = P.derive(s);
      root.classList.toggle('mini-preview--visible', on && !!s.image);
      root.classList.toggle('mini-preview--collapsed', collapsed);
      if (!on || collapsed || !s.image) return;
      const src = d.quad && d.convex ? getSource() : null;
      const img = src ? W.rectify(src, d.quad, { width: 160 }) : null;
      root.classList.toggle('mini-preview--empty', !img);
      if (img) W.putImage(canvas, img);
    }

    function update() {
      if (!frame) frame = requestAnimationFrame(render);
    }

    toggle.addEventListener('click', () => {
      collapsed = !collapsed;
      toggle.textContent = collapsed ? '▸' : '▾';
      update();
    });

    // drag the preview around by its header
    /** @type {{x: number, y: number, left: number, top: number} | null} */
    let drag = null;
    header.addEventListener('pointerdown', (/** @type {PointerEvent} */ e) => {
      if (/** @type {HTMLElement} */ (e.target).closest('button')) return;
      const r = root.getBoundingClientRect(), pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
      drag = { x: e.clientX, y: e.clientY, left: r.left - pr.left, top: r.top - pr.top };
      header.setPointerCapture(e.pointerId);
    });
    header.addEventListener('pointermove', (/** @type {PointerEvent} */ e) => {
      if (!drag) return;
      const pr = /** @type {HTMLElement} */ (root.offsetParent || document.body).getBoundingClientRect();
      const left = Math.min(Math.max(0, drag.left + e.clientX - drag.x), pr.width - root.offsetWidth);
      const top = Math.min(Math.max(0, drag.top + e.clientY - drag.y), pr.height - root.offsetHeight);
      Object.assign(root.style, { left: `${left}px`, top: `${top}px`, right: 'auto' });
    });
    const stop = () => { drag = null; };
    header.addEventListener('pointerup', stop);
    header.addEventListener('pointercancel', stop);

    return { update };
  }

  // ==========================================================================
  // Section: side-panel — tabs for output, info and layers (block: side-panel)
  // ==========================================================================

  /** @param {HTMLElement} root @param {(tab: string) => void} onTab */
  function createSidePanel(root, onTab) {
    let current = 'output';
    /** @param {string} tab */
    function show(tab) {
      current = tab;
      for (const b of $$(root, '[data-tab-button]')) b.classList.toggle('side-panel__tab--active', b.dataset.tabButton === tab);
      for (const p of $$(root, '[data-tab]')) p.hidden = p.dataset.tab !== tab;
      onTab(tab);
    }
    root.addEventListener('click', (e) => {
      const b = /** @type {HTMLElement | null} */ (/** @type {HTMLElement} */ (e.target).closest('[data-tab-button]'));
      if (b) show(/** @type {string} */ (b.dataset.tabButton));
    });
    return {
      show,
      get current() { return current; },
      /** @param {boolean} [on] */
      toggle(on) { root.classList.toggle('side-panel--collapsed', on === undefined ? undefined : !on); },
      get open() { return !root.classList.contains('side-panel--collapsed'); },
    };
  }

  // ==========================================================================
  // Section: toast — short messages (block: toast)
  // ==========================================================================

  /** @param {HTMLElement} root the .toast-stack element */
  function createToasts(root) {
    /** @param {string} message @param {'info' | 'ok' | 'error'} [kind] @param {number} [ms] */
    function show(message, kind = 'info', ms = 3500) {
      const el = document.createElement('div');
      el.className = `toast toast--${kind}`;
      el.setAttribute('role', kind === 'error' ? 'alert' : 'status');
      el.textContent = message;
      root.appendChild(el);
      requestAnimationFrame(() => el.classList.add('toast--visible'));
      setTimeout(() => { el.classList.remove('toast--visible'); setTimeout(() => el.remove(), 300); }, ms);
    }
    return { show };
  }

  // ==========================================================================
  // Section: dialog — modal choices such as "restore points?" (block: dialog)
  // ==========================================================================

  /** @param {HTMLDialogElement} el the .dialog element */
  function createDialog(el) {
    /**
     * @param {{title: string, message: string, buttons: {label: string, value: string, primary?: boolean}[]}} opts
     * @returns {Promise<string>} value of the chosen button ('' when dismissed)
     */
    function ask(opts) {
      el.innerHTML = `<form method="dialog" class="dialog__form">
        <h2 class="dialog__title">${esc(opts.title)}</h2>
        <p class="dialog__message">${esc(opts.message)}</p>
        <div class="dialog__buttons">${opts.buttons.map((b) =>
          `<button class="dialog__button${b.primary ? ' dialog__button--primary' : ''}" value="${esc(b.value)}">${esc(b.label)}</button>`).join('')}</div>
      </form>`;
      return new Promise((resolve) => {
        el.addEventListener('close', () => resolve(el.returnValue || ''), { once: true });
        el.returnValue = '';
        el.showModal();
        const primary = /** @type {HTMLElement | null} */ (el.querySelector('.dialog__button--primary'));
        if (primary) primary.focus();
      });
    }
    return { ask };
  }

  CS.ui = { createToolbar, createStatusChip, createRadialMenu, createInfoPanel, createPreviewPanel, createMiniPreview,
    createSidePanel, createToasts, createDialog, BRIDGE_ACTIONS, esc };
})(/** @type {any} */ (globalThis).CS ??= {});
