// @ts-check
/* Key hints: a tap on Alt shows each key on its button, as in Microsoft Word (docs/plans/29-key-hints.md).
 * The keys themselves work with and without the hints. Each page has its own table of keys.
 */

/**
 * @typedef {object} ButtonKey
 * @property {string} button selector of the button, or of the combo button around it
 * @property {string} key as shown
 * @property {string} [press] the key that clicks the button (with Ctrl if `key` says so); without it app.js handles the key itself
 * @property {{button: string, key: string}} [joined] a neighbour that shares one key cap, as two would overlap, and the text for both
 */

/** The element that is clicked: a combo button's main part, or the button itself (not the ▾ list with the same data-combo: that is a child of body). @param {string} selector */
function clickable(selector) {
  const el = /** @type {HTMLElement | null} */ (document.querySelector(`body > * ${selector}`));
  return /** @type {HTMLButtonElement | null} */ (el && (el.querySelector(':scope > [data-role="main"]') || el));
}

/** Keys that only modify another one. @param {string} key */
const isModifier = (key) => ['Alt', 'AltGraph', 'Control', 'Meta', 'Shift'].includes(key);

/** Keys belong to the field that is typed in, or to the open dialog. @param {EventTarget | null} target */
export function keysTaken(target) {
  return (target instanceof Element && !!target.closest('input, select, textarea')) || !!document.querySelector('dialog[open]');
}

/**
 * The button that a key clicks, if there is one: also while it is disabled or hidden, so the caller can tell.
 * @param {KeyboardEvent} e @param {ButtonKey[]} keys @returns {HTMLButtonElement | null}
 */
export function buttonForKey(e, keys) {
  if (e.altKey || e.shiftKey) return null; // Ctrl+Shift+S and the like belong to the browser
  const mod = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  const entry = keys.find((b) => b.press === k && b.key.startsWith('Ctrl+') === mod);
  return entry ? clickable(entry.button) : null;
}

/** Can be clicked now: enabled, on the screen and not covered (scrolled out, under a menu). @param {HTMLButtonElement | null} el */
function reachable(el) {
  if (!el || el.disabled) return false;
  const r = el.getBoundingClientRect();
  if (!r.width) return false; // hidden
  const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return !!top && el.contains(top);
}

/**
 * The key hints: a layer above the page, so nothing moves, and no mode, as every key does its normal job.
 *
 * Flow: Alt down, Alt up with nothing in between → show; the next key, a click, a resize, scrolling or leaving the window → hide.
 * @param {ButtonKey[]} keys
 */
export function createKeyHints(keys) {
  const layer = document.createElement('div');
  layer.className = 'key-hints';
  layer.setAttribute('aria-hidden', 'true'); // the tooltips and the help name the keys
  layer.hidden = true;
  document.body.appendChild(layer);
  let tap = false; // Alt is down, and nothing else happened since

  function draw() {
    layer.innerHTML = '';
    /** @type {Set<string>} */
    const done = new Set(); // buttons covered by a neighbour's key cap
    /** @type {{x: number, y: number, half: number} | null} */
    let last = null;
    for (const { button, key, joined } of keys) {
      const el = clickable(button);
      if (done.has(button) || !el || !reachable(el)) continue;
      const box = el.closest('.combo-button') || el; // a combo button: centred over both parts
      const r = box.getBoundingClientRect();
      let right = r.right, text = key;
      const other = joined ? clickable(joined.button) : null;
      if (joined && other && reachable(other)) {
        right = (other.closest('.combo-button') || other).getBoundingClientRect().right;
        text = joined.key;
        done.add(joined.button);
      }
      const cap = document.createElement('kbd');
      cap.className = 'key-hints__key';
      cap.textContent = text;
      layer.appendChild(cap);
      const half = cap.offsetWidth / 2 + 2; // stays inside the window
      let x = Math.max(half, Math.min((r.left + right) / 2, innerWidth - half));
      if (last && Math.abs(last.y - r.bottom) < cap.offsetHeight && x > last.x) x = Math.max(x, last.x + last.half + half - 2); // beside the one before
      last = { x, y: r.bottom, half };
      cap.style.left = `${x}px`;
      cap.style.top = `${r.bottom}px`;
    }
  }

  /** @param {boolean} on */
  function show(on) {
    if (layer.hidden === !on) return;
    layer.hidden = !on;
    if (on) draw(); else layer.innerHTML = '';
  }
  const hide = () => { tap = false; show(false); };

  // Capturing: before the page's own handlers, so that Esc only removes the hints (one level at a time)
  addEventListener('keydown', (e) => {
    if (e.key === 'Alt' && !e.ctrlKey && !e.metaKey && !e.shiftKey && !keysTaken(e.target)) { // AltGr is not this key, or comes with Ctrl
      if (!e.repeat) tap = true;
      e.preventDefault(); // else the browser moves the focus to its menu
      return;
    }
    tap = false;
    if (layer.hidden || isModifier(e.key)) return; // Ctrl of Ctrl+Z: the hints stay until the Z
    show(false);
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); }
  }, true);
  addEventListener('keyup', (e) => {
    if (e.key !== 'Alt' || !tap) return;
    tap = false;
    e.preventDefault();
    show(layer.hidden === true);
  }, true);
  addEventListener('pointerdown', hide, true);
  addEventListener('blur', hide); // Alt+Tab
  addEventListener('resize', hide);
  addEventListener('scroll', hide, true); // the toolbar scrolls on narrow windows

  return {
    /** The buttons may have changed (a finished detection, a panel): place the key caps again. */
    update() { if (!layer.hidden) draw(); },
  };
}
