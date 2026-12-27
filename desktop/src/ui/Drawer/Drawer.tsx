// A panel over the lower right corner of what it is placed in, beside the work
// and not in its way: what is under it stays live. Escape closes it from
// inside.

import { useId, type ReactNode } from "react";
import { Key } from "../Key/Key";
import styles from "./Drawer.module.css";

export interface DrawerProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
}

export function Drawer({ title, onClose, children }: DrawerProps) {
  const id = useId();
  return (
    <section
      className={styles.drawer}
      aria-labelledby={id}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        e.stopPropagation();
        onClose();
      }}
    >
      <header className={styles.header}>
        <h2 id={id}>{title}</h2>
        <Key size="small" onClick={onClose}>
          Close
        </Key>
      </header>
      {/* Focusable, so that the keyboard can scroll it. */}
      <div className={styles.body} tabIndex={0} role="group" aria-labelledby={id}>
        {children}
      </div>
    </section>
  );
}
