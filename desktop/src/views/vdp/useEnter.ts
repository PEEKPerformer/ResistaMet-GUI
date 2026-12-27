// Enter, anywhere on the view, for the one thing there is to do. Not when it
// is held down, and not when it belongs to what has the focus.

import { useEffect, useRef } from "react";

const OWN_ENTER = "a, button, input, select, textarea, [role='dialog'], [role='alertdialog']";

export function useEnter(act: (() => void) | null): void {
  const latest = useRef(act);
  useEffect(() => {
    latest.current = act;
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter") return;
      // A held key would go on to press whatever takes the focus next.
      if (e.repeat) return e.preventDefault();
      if (e.target instanceof Element && e.target.closest(OWN_ENTER)) return;
      latest.current?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}
