// The enclosure: rail left, run bar on top, the display, the settings strip.

import type { ReactNode } from "react";
import { Base } from "../../ui";
import styles from "./Frame.module.css";

export interface FrameProps {
  rail: ReactNode;
  bar: ReactNode;
  /** The Display. */
  children: ReactNode;
  /** A SettingsStrip or an AskedStrip; without one the display goes down to
   *  the edge. */
  strip?: ReactNode;
  /** A Drawer, over the display's lower right corner. */
  drawer?: ReactNode;
  /** Dialogs. */
  over?: ReactNode;
}

export function Frame({ rail, bar, children, strip, drawer, over }: FrameProps) {
  return (
    <Base>
      <div className={styles.frame} data-strip={strip != null}>
        <div className={styles.rail}>{rail}</div>
        <div className={styles.bar}>{bar}</div>
        <main className={styles.display}>
          {children}
          {drawer}
        </main>
        {strip != null ? <div className={styles.strip}>{strip}</div> : null}
        {over}
      </div>
    </Base>
  );
}
