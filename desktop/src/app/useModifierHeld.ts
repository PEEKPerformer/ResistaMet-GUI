// Whether Ctrl or Cmd is being held by itself: somebody is about to use a
// shortcut and may want to know which. Not for the moment it takes to press
// one that is known.

import { useEffect, useState } from "react";

const HELD_MS = 350;

export function useModifierHeld(): boolean {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const release = () => {
      clearTimeout(timer);
      setHeld(false);
    };
    const press = (e: KeyboardEvent) => {
      if (e.repeat) return;
      release();
      if (e.key === "Control" || e.key === "Meta") timer = setTimeout(() => setHeld(true), HELD_MS);
    };
    window.addEventListener("keydown", press);
    window.addEventListener("keyup", release);
    // Cmd+Tab away: the release is never seen here.
    window.addEventListener("blur", release);
    return () => {
      release();
      window.removeEventListener("keydown", press);
      window.removeEventListener("keyup", release);
      window.removeEventListener("blur", release);
    };
  }, []);
  return held;
}
