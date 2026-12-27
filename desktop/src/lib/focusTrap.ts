// Where Tab goes while a modal dialog is open.

/** Stands for the dialog itself, which holds focus when it has no tab stop. */
export const CONTAINER = -1;

/** The tab stop Tab moves to, or CONTAINER for the dialog itself. Every step
 *  is taken here, none left to the browser: Safari and the Mac app's webview
 *  tab past buttons, and walked out of a dialog whose last stop was one.
 *
 *  `active` is the index of the focused tab stop, or negative when focus is
 *  on the dialog itself or somewhere behind it. */
export function trappedTabStop(count: number, active: number, backwards: boolean): number {
  if (count === 0) return CONTAINER;
  if (active < 0) return backwards ? count - 1 : 0;
  return (active + (backwards ? count - 1 : 1)) % count;
}
