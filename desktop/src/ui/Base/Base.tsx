// The ground everything in the redesign stands on: typeface, ink, focus ring
// and the reset. It is a wrapper only for as long as the old UI's rules hold
// for the page; after that these are the page's own.

import type { ReactNode } from "react";
import styles from "./Base.module.css";

export function Base({ children }: { children: ReactNode }) {
  return <div className={styles.base}>{children}</div>;
}
