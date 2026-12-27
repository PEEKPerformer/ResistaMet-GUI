// The enclosure: rail left, run bar on top, and under the bar the work, which
// is the display and the strip below it. The work belongs to the view and
// changes with it; the rail and the bar stay, whatever the view does.

import type { ReactNode } from "react";
import { Base } from "../../ui";
import styles from "./Frame.module.css";

export interface FrameProps {
  rail: ReactNode;
  bar: ReactNode;
  /** A Work. */
  children: ReactNode;
  /** Dialogs. */
  over?: ReactNode;
}

export function Frame({ rail, bar, children, over }: FrameProps) {
  return (
    <Base>
      <div className={styles.frame}>
        <div className={styles.rail}>{rail}</div>
        <div className={styles.bar}>{bar}</div>
        {children}
        {over}
      </div>
    </Base>
  );
}

export interface WorkProps {
  /** The Display. */
  children: ReactNode;
  /** A SettingsStrip or an AskedStrip; without one the display goes down to
   *  the edge. */
  strip?: ReactNode;
  /** A Drawer, over the display's lower right corner. */
  drawer?: ReactNode;
}

export function Work({ children, strip, drawer }: WorkProps) {
  return (
    <main className={styles.work}>
      <div className={styles.display}>
        {children}
        {drawer}
      </div>
      {strip != null ? <div className={styles.strip}>{strip}</div> : null}
    </main>
  );
}
