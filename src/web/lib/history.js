// @ts-check
/* Undo history of a settings object, without DOM: whole states, as they are small. The picker has its own
 * (picker/picker.js), which also describes and joins steps on the picture.
 */

/** @param {any} a @param {any} b */
export const same = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);

/**
 * A slider that moves is one step: `set` with the same `key` replaces the last one until `close`.
 * @template T @param {T} initial
 */
export function createHistory(initial) {
  /** @typedef {{label: string, icon: string, state: T}} Entry icon: the entry's name in the `steps` menu icons, or '' */
  /** @type {Entry[]} */ let past = [];
  /** @type {Entry[]} */ let future = [];
  let state = initial;
  let open = ''; // key of the step that still takes changes
  /** Move `steps` entries from one list to the other. @param {Entry[]} from @param {Entry[]} to @param {number} steps */
  function move(from, to, steps) {
    for (; steps > 0 && from.length; steps--) {
      const e = /** @type {Entry} */ (from.pop());
      to.push({ ...e, state });
      state = e.state;
    }
    open = '';
  }
  return {
    get state() { return state; },
    /** What each step did, the next one to undo or redo first. @returns {{label: string, icon: string}[]} */
    get pastSteps() { return past.map(({ label, icon }) => ({ label, icon })).reverse(); },
    get futureSteps() { return future.map(({ label, icon }) => ({ label, icon })).reverse(); },
    get pastLabels() { return past.map((e) => e.label).reverse(); },
    get futureLabels() { return future.map((e) => e.label).reverse(); },
    /** @param {T} next @param {string} label @param {string} [icon] @param {string} [key] more changes with this key belong to the same step */
    set(next, label, icon = '', key = '') {
      if (same(next, state)) return;
      if (key && open === key) past[past.length - 1].label = label;
      else past.push({ label, icon, state });
      open = key;
      if (past.length > 200) past = past.slice(-200);
      future = [];
      state = next;
    },
    /** The slider was let go: the next change is a new step. */
    close() { open = ''; },
    undo(steps = 1) { move(past, future, steps); },
    redo(steps = 1) { move(future, past, steps); },
    /** @param {T} next */
    reset(next) { past = []; future = []; state = next; open = ''; },
  };
}
