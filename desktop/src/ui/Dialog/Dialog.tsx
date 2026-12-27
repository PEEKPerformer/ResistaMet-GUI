// A dialog. It covers what is below the run bar and leaves the bar in reach.
//
// Given `onClose` it has a Close key and Escape closes it. Without, it is a
// question: Escape does nothing and one of `actions` has to answer it. A
// click beside it never closes it; that has cost people their edits.

import { useId, useRef, type ReactNode } from "react";
import { Key } from "../Key/Key";
import { useModal } from "./useModal";
import styles from "./Dialog.module.css";

export interface DialogProps {
  title: string;
  onClose?: (() => void) | undefined;
  /** The keys at its foot. The first is the first Tab reaches. */
  actions?: ReactNode;
  width?: "normal" | "wide" | undefined;
  children: ReactNode;
}

export function Dialog({ title, onClose, actions, width = "normal", children }: DialogProps) {
  const id = useId();
  const ref = useRef<HTMLDivElement>(null);
  const onKeyDown = useModal(ref, onClose);
  return (
    <div className={styles.cover}>
      <div
        ref={ref}
        className={styles.dialog}
        data-width={width}
        role={onClose ? "dialog" : "alertdialog"}
        aria-modal="true"
        aria-labelledby={id}
        tabIndex={-1}
        onKeyDown={onKeyDown}
      >
        <header className={styles.header}>
          <h2 id={id}>{title}</h2>
          {onClose ? (
            <Key size="small" onClick={onClose}>
              Close
            </Key>
          ) : null}
        </header>
        <div className={styles.body}>{children}</div>
        {actions ? <footer className={styles.actions}>{actions}</footer> : null}
      </div>
    </div>
  );
}
