// A key that turns the output on, or lets a run do so: Start, "Turn on 60 V",
// the next wiring, the current that was found.
//
// It can come up under a finger that meant something else. So it takes no
// press in the first moment after it appeared, was switched on, moved, or was
// handed the focus, and none from a key that is held down (hands.ts). Until
// then it looks as it does when it is off. Every way to such a key goes
// through its click: the pointer, Enter on it, and Enter in a field of its
// form.

import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import { byHand, endsCutWord } from "./hands";
import { Key, type KeyProps } from "./Key";

/** Far longer than a double press, and shorter than hands need to do what is
 *  asked of them. */
const MOMENT_MS = 1500;

/** More than a key goes down when it is pressed. */
const MOVED_PX = 8;
const LOOK_MS = 100;

/** What has a use for Enter of its own. */
const OWN_ENTER = "a, button, input, select, textarea, [role='dialog'], [role='alertdialog']";

export interface LiveKeyProps extends KeyProps {
  /** Off, for a reason of its own. A press is handed on, to say why. */
  off?: boolean | undefined;
  /** The person ends that reason by typing, and then knows what Enter does:
   *  no moment follows. */
  typed?: boolean | undefined;
  /** What it answers: for another question the moment begins again. */
  about?: string | undefined;
  /** Enter presses it wherever the focus is not on something else. */
  enter?: boolean | undefined;
}

export function LiveKey({ off = false, typed = false, about, enter = false, disabled = false, onClick, children, ...rest }: LiveKeyProps) {
  const button = useRef<HTMLButtonElement>(null);
  const [ready, setReady] = useState(false);
  const isReady = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const settle = useCallback(() => {
    clearTimeout(timer.current);
    isReady.current = false;
    setReady(false);
    timer.current = setTimeout(() => {
      isReady.current = true;
      setReady(true);
    }, MOMENT_MS);
  }, []);
  // Before it is painted, or it would be there for a frame as if it were ready.
  useLayoutEffect(() => {
    settle();
    return () => clearTimeout(timer.current);
  }, [off && !typed, disabled, about, settle]);

  const place = useRef<{ x: number; y: number } | null>(null);
  const look = useCallback(() => {
    const { x, y } = button.current!.getBoundingClientRect();
    const was = place.current;
    place.current = { x, y };
    if (was !== null && Math.max(Math.abs(x - was.x), Math.abs(y - was.y)) > MOVED_PX) settle();
  }, [settle]);
  useEffect(() => {
    const looking = setInterval(look, LOOK_MS);
    return () => clearInterval(looking);
  }, [look]);

  useEffect(() => {
    if (!enter) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.defaultPrevented || endsCutWord()) return;
      if (e.target instanceof Element && e.target.closest(OWN_ENTER)) return;
      button.current!.click();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enter]);

  const press = (e: MouseEvent<HTMLButtonElement>) => {
    look();
    // Prevented, it does not send its form either.
    if (!off && !isReady.current) e.preventDefault();
    else onClick?.(e);
  };
  return (
    <Key
      {...rest}
      // Nothing puts the focus on it but the person: see useModal.
      data-starts=""
      ref={button}
      disabled={disabled}
      aria-disabled={off || !ready || undefined}
      aria-keyshortcuts={enter ? "Enter" : undefined}
      onClick={press}
      onFocus={() => byHand() || settle()}
    >
      {children}
      {enter ? <kbd aria-hidden="true">Enter</kbd> : null}
    </Key>
  );
}
