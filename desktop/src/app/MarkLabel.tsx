// Marking the moment, on any view: M, unless the operator is typing, or was
// when the field went, or the key in the run bar. The label comes after, if at
// all: L, or a click, goes to it, and M still marks.

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { isLetterKey } from "../lib/letterKey";
import { MAX_TYPED_LENGTH, markLabel } from "../lib/markLabel";
import { offerLabel, useMarkOffer, withdrawOffer } from "../state/markOffer";
import { endsCutWord } from "../ui";
import styles from "./MarkLabel.module.css";

export interface Marking {
  /** Mark now. */
  mark: () => void;
  /** The field for the last mark's label; null when there is none to label. */
  field: ReactNode;
}

/** `letters`: M and L are for this run. */
export function useMarking(enabled: boolean, letters: boolean, send: (label?: string) => void): Marking {
  const offer = useMarkOffer();
  const [typed, setTyped] = useState("");
  const input = useRef<HTMLInputElement>(null);

  const label = () => {
    const text = markLabel(typed, offer?.rowS ?? null);
    withdrawOffer();
    if (text !== null) send(text);
  };
  const press = () => {
    // A label begun for the mark before this one is not lost to it.
    if (offer) label();
    offerLabel();
    setTyped("");
    send();
  };
  const latest = useRef(press);
  useEffect(() => {
    latest.current = press;
  });
  const mark = useCallback(() => latest.current(), []);

  useEffect(() => {
    if (!enabled || !letters) return;
    const onKey = (e: KeyboardEvent) => {
      if (endsCutWord()) return;
      const targetTag = (e.target as HTMLElement | null)?.tagName ?? null;
      const { metaKey, ctrlKey, altKey, repeat, key } = e;
      const pressed = { key, metaKey, ctrlKey, altKey, repeat, targetTag };
      if (isLetterKey(pressed, "m")) mark();
      else if (isLetterKey(pressed, "l") && input.current) {
        e.preventDefault();
        input.current.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, letters, mark]);
  // The offer ends with the run.
  useEffect(() => (enabled ? withdrawOffer : undefined), [enabled]);

  const field =
    offer && enabled ? (
      <input
        ref={input}
        className={styles.label}
        value={typed}
        maxLength={MAX_TYPED_LENGTH}
        placeholder="Label the mark (L)"
        aria-label="Label of the mark"
        autoComplete="off"
        spellCheck={false}
        onChange={(e) => setTyped(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") label();
          else if (e.key === "Escape") withdrawOffer();
        }}
      />
    ) : null;
  return { mark, field };
}
