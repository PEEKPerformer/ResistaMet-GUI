// What makes a dialog modal. Focus goes in when it opens, unless it is on
// Stop. Tab goes round in it, everything behind it is inert, and focus returns
// where it came from, unless that starts a run.
//
// The run bar is the exception: Stop has to work whatever is open, so what is
// marked with ALWAYS_LIVE stays live and is part of the round.

import { useEffect, useRef, type KeyboardEventHandler, type RefObject } from "react";
import { CONTAINER, trappedTabStop } from "../../lib/focusTrap";
import { focusIsNowhere } from "../Key/hands";

export const ALWAYS_LIVE = { "data-always-live": "" };
const LIVE = "[data-always-live]";
const STARTS = "[data-starts]";

/** A group of radio buttons is one stop, at the chosen one. */
const TAB_STOPS =
  'a[href], button:not(:disabled), input:not(:disabled, [type="radio"]:not(:checked)), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])';

/** Open dialogs, the one on top last. Only that one has the keyboard. */
const open: HTMLElement[] = [];

/** What is inert because of the one on top. */
let silenced: HTMLElement[] = [];

const liveBeside = (dialog: HTMLElement): HTMLElement[] =>
  [...document.querySelectorAll<HTMLElement>(LIVE)].filter((el) => !el.contains(dialog));

/** Worked out afresh whenever a dialog opens or closes, since the one below
 *  may close first: a prompt can arrive over Settings. */
function silenceBehindTop(): void {
  for (const el of silenced) el.inert = false;
  const top = open.at(-1);
  silenced = top === undefined ? [] : silence(document.body, [top, ...liveBeside(top)]);
}

/** `onEscape` absent: Escape does nothing, the dialog has to be answered.
 *  Returns the dialog's onKeyDown. */
export function useModal(ref: RefObject<HTMLElement | null>, onEscape: (() => void) | undefined): KeyboardEventHandler {
  // Kept fresh in a ref: a parent hands over a new function on every render,
  // and focus must be taken once, when the dialog opens.
  const escape = useRef(onEscape);
  useEffect(() => {
    escape.current = onEscape;
  });

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    const opener = document.activeElement;
    open.push(dialog);
    silenceBehindTop();
    if (!liveBeside(dialog).some((el) => el.contains(opener))) dialog.focus();

    const onKey = (e: KeyboardEvent) => {
      if (open.at(-1) !== dialog) return;
      if (e.key === "Tab") {
        e.preventDefault();
        const stops = [dialog, ...liveBeside(dialog)].flatMap((el) => [...el.querySelectorAll<HTMLElement>(TAB_STOPS)]).filter(isShown);
        const active = stops.indexOf(document.activeElement as HTMLElement);
        // Null is "as the browser would", which in WebKit is past the buttons.
        const to = trappedTabStop(stops.length, active, e.shiftKey) ?? active + (e.shiftKey ? -1 : 1);
        (to === CONTAINER ? dialog : stops[to]!).focus();
      }
      // A key pressed with focus outside goes no further, so that a view's
      // shortcut (M marks a run) cannot act behind the dialog. It still does
      // what the browser makes of it: Enter on Stop is Stop.
      if (e.target instanceof Node && dialog.contains(e.target)) return;
      e.stopPropagation();
      if (e.key === "Escape") escape.current?.();
    };
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      const onTop = open.at(-1) === dialog;
      open.splice(open.indexOf(dialog), 1);
      silenceBehindTop();
      if (onTop && focusIsNowhere() && opener instanceof HTMLElement && !opener.matches(STARTS)) opener.focus();
    };
  }, [ref]);

  // React's own handler, so that it runs after those of the fields inside: one
  // that used Escape to drop its edit has stopped it already.
  return (e) => {
    e.stopPropagation();
    if (e.key === "Escape") escape.current?.();
  };
}

const isShown = (el: HTMLElement): boolean => el.getClientRects().length > 0;

/** Make everything under `root` inert but the kept elements and what they
 *  stand in. Returns what was changed. */
function silence(root: Element, kept: readonly Element[]): HTMLElement[] {
  return [...root.children].flatMap((child) => {
    if (kept.includes(child)) return [];
    if (kept.some((el) => child.contains(el))) return silence(child, kept);
    if (!(child instanceof HTMLElement) || child.inert) return [];
    child.inert = true;
    return [child];
  });
}
