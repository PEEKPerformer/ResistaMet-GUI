// The display. Its edge is the output's state, the same as the lamp's: thin
// when off, solid when on, hatched above the touch threshold, dashed when
// contact is lost.

import type { ReactNode } from "react";
import type { Edge } from "../output";
import styles from "./Display.module.css";

export interface DisplayProps {
  edge: Edge;
  children: ReactNode;
  /** The instrument pane, right. */
  pane?: ReactNode;
  /** "pane": narrow, a fixed width. "even": near half, for a step that needs
   *  both. */
  split?: "pane" | "even" | undefined;
  /** What is in it draws up to the edge: a HazardPrompt. */
  flush?: boolean | undefined;
}

export function Display({ edge, children, pane, split = "pane", flush = false }: DisplayProps) {
  return (
    <div className={styles.edge} data-edge={edge}>
      <div className={styles.glass} data-split={pane == null ? "none" : split}>
        <section className={styles.main} data-flush={flush}>{children}</section>
        {pane == null ? null : <aside className={styles.pane}>{pane}</aside>}
      </div>
    </div>
  );
}

/** The line over a readout: what it is, and which. */
export function Caption({ title, note }: { title: string; note?: string | undefined }) {
  return (
    <div className={styles.caption}>
      <h1>{title}</h1>
      {note ? <span>{note}</span> : null}
    </div>
  );
}

/** The line over a plot, with its controls. */
export function PlotBar({ children }: { children: ReactNode }) {
  return <div className={styles.plotBar}>{children}</div>;
}
