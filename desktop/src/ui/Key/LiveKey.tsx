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
import { byHand, endsCutWord, presses } from "./hands";
import { Key, type KeyProps } from "./Key";

/** Far longer than a double press, and shorter than hands need to do what is
 *  asked of them. */
const MOMENT_MS = 1500;

/** What the person did to switch it on, and how long the moment is then: a
 *  letter is no press, and after a number only its own double Enter is near. */
const AFTER_MS = { typing: 0, checking: 500 };

/** How long a click waits for the check of what it finished typing. */
const CHECK_MS = 1000;

/** More than a key goes down when it is pressed. */
const MOVED_PX = 8;
const LOOK_MS = 100;

/** What has a use for Enter of its own. */
const OWN_ENTER = "a, button, input, select, textarea, [role='dialog'], [role='alertdialog']";

export interface LiveKeyProps extends KeyProps {
  /** Off, for a reason of its own; "typing" when the person ends that by
   *  typing, "checking" while what they changed is checked. A press is handed
   *  on, to say why. */
  off?: boolean | keyof typeof AFTER_MS | undefined;
  /** What it answers: for another question the moment begins again. */
  about?: string | undefined;
  /** Enter presses it wherever the focus is not on something else. */
  enter?: boolean | undefined;
}

export function LiveKey({ off = false, about, enter = false, disabled = false, onClick, children, ...rest }: LiveKeyProps) {
  const button = useRef<HTMLButtonElement>(null);
  const [ready, setReady] = useState(false);
  /** When the moment is over; 0 once it is. */
  const until = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const settle = useCallback((ms = MOMENT_MS) => {
    if (ms === 0) return;
    const now = performance.now();
    until.current = Math.max(until.current, now + ms);
    clearTimeout(timer.current);
    setReady(false);
    timer.current = setTimeout(() => {
      until.current = 0;
      setReady(true);
    }, until.current - now);
  }, []);
  // Before it is painted, or it would be there for a frame as if it were ready.
  useLayoutEffect(() => {
    settle();
    return () => clearTimeout(timer.current);
  }, [disabled, about, settle]);

  // A click on it finishes the number that was being typed, which has to be
  // checked first. It waits for that, unless something else is pressed.
  const click = useRef<{ press: number; at: number; waits: boolean } | null>(null);
  const meant = useRef(false);
  const was = useRef(off);
  useLayoutEffect(() => {
    const before = was.current;
    was.current = off;
    if (off === "checking") return;
    const { press, at, waits } = click.current ?? { waits: false };
    click.current = null;
    if (off || !before) return;
    settle(before === true ? MOMENT_MS : AFTER_MS[before]);
    if (!waits || press !== presses() || performance.now() - at > CHECK_MS) return;
    meant.current = true;
    button.current!.click();
    meant.current = false;
  }, [off, settle]);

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
    if (off === "checking" && click.current?.press === presses()) click.current.waits = true;
    // Prevented, it does not send its form either.
    if (!off && until.current > 0 && !meant.current) e.preventDefault();
    else onClick?.(e);
  };
  return (
    <Key
      {...rest}
      // Nothing puts the focus on it but the person: see useModal.
      data-starts=""
      ref={button}
      disabled={disabled}
      aria-disabled={off !== false || !ready || undefined}
      aria-keyshortcuts={enter ? "Enter" : undefined}
      onPointerDown={() => {
        look();
        click.current = until.current === 0 && off !== "checking" ? { press: presses(), at: performance.now(), waits: false } : null;
      }}
      onClick={press}
      onFocus={() => byHand() || settle()}
    >
      {children}
      {enter ? <kbd aria-hidden="true">Enter</kbd> : null}
    </Key>
  );
}
