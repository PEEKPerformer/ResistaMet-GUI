// What the person's hands were just doing, for what must not be started, or
// marked, by a press that was meant for something else. Watched in one place
// and before anything else hears of a key.

/** Focus that follows a press this closely was moved by it. */
const AT_ONCE_MS = 100;

let typing = false;
let cut = false;
let moved = -Infinity;
let count = 0;

const isTextField = (at: EventTarget | null): boolean => at instanceof HTMLElement && at.matches("input:not([type=radio], [type=checkbox]), textarea");

window.addEventListener(
  "keydown",
  (e) => {
    count++;
    // A key that is held down has been pressed once.
    if (e.repeat && e.key === "Enter") e.preventDefault();
    if (e.key === "Tab") moved = performance.now();
    cut = typing && !isTextField(e.target);
    if (["Enter", "Tab", "Escape"].includes(e.key)) typing = false;
    else if (isTextField(e.target)) typing = true;
  },
  true,
);
window.addEventListener(
  "pointerdown",
  () => {
    count++;
    typing = cut = false;
    moved = performance.now();
  },
  true,
);

/** The key being pressed goes on with a word whose field has gone, or ends it:
 *  a run began or ended while it was typed. */
export const endsCutWord = (): boolean => cut;

/** How many keys and pointers have been pressed: whether another was since. */
export const presses = (): number => count;

/** The person has just moved the focus, not the program. */
export const byHand = (): boolean => performance.now() - moved < AT_ONCE_MS;

/** Nothing has the focus, so that nothing would lose it. */
export const focusIsNowhere = (): boolean => document.activeElement === null || document.activeElement === document.body;
