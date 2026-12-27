// A measured number with its uncertainty and unit; lib/readout.ts decides the
// digits. It shrinks before it would run out of its box.

import type { CSSProperties } from "react";
import { readout, type Reading } from "../../lib/readout";
import styles from "./Readout.module.css";

export interface ReadoutProps {
  reading: Reading;
  /** The base unit; the prefix is chosen here. */
  unit: string;
  size?: "full" | "medium" | "small" | undefined;
  /** The number no longer holds: "past" dims it, "lost" strikes it out too. */
  state?: "live" | "past" | "lost" | undefined;
  /** Significant figures while there is no uncertainty to go by. */
  digits?: number | undefined;
}

/** How wide it is in figures: the unit and the uncertainty stand beside the
 *  number, at 0.31 of its size. */
export function readoutLength(reading: Reading, unit: string, digits?: number): number {
  const { bound, sure, doubtful, uncertainty, unit: shown } = readout(reading, unit, digits);
  const beside = Math.max(shown.length, uncertainty === null ? 0 : uncertainty.length + 2);
  return bound.length + sure.length + doubtful.length + beside * 0.31 + 0.7;
}

export function Readout({ reading, unit, size = "full", state = "live", digits }: ReadoutProps) {
  const { bound, sure, doubtful, uncertainty, unit: shown, text } = readout(reading, unit, digits);
  const length = readoutLength(reading, unit, digits);
  return (
    <div className={styles.box}>
      <div className={styles.readout} data-size={size} data-state={state} style={{ "--length": length } as CSSProperties}>
        <span className={styles.spoken}>{text}</span>
        <span className={styles.number} aria-hidden="true">
          {bound ? <span className={styles.bound}>{bound}</span> : null}
          {sure}
          {doubtful ? <span className={styles.doubtful}>{doubtful}</span> : null}
        </span>
        <span className={styles.beside} aria-hidden="true">
          <span>{shown}</span>
          {uncertainty === null ? null : <span>±&thinsp;{uncertainty}</span>}
        </span>
      </div>
    </div>
  );
}
