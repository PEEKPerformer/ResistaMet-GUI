// What stands under More in a settings strip: what is changed less often, in
// groups, and how far it all is from where it started.

import type { ReactNode } from "react";
import styles from "./More.module.css";

export function More({ locked = false, children }: { locked?: boolean; children: ReactNode }) {
  return (
    <fieldset className={styles.more} disabled={locked}>
      {children}
    </fieldset>
  );
}

export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="group" aria-label={title} className={styles.group}>
      <h3>{title}</h3>
      <div>{children}</div>
    </div>
  );
}

export const Changed = ({ children }: { children: ReactNode }) => <div className={styles.changed}>{children}</div>;
