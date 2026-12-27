// One line of what has to be read on a drawing. A limit stands on yellow, as
// everywhere in the app; an alarm is in the alarm's colour.

import { classes } from "./Conductor";
import type { Note } from "./report";
import styles from "./circuit.module.css";

interface Props {
  x: number;
  /** Baseline. */
  y: number;
  size: number;
  kind: Note["kind"];
  /** Set from its middle, or from its left end. */
  centred: boolean;
  children: string;
}

export function NoteText({ x, y, size, kind, centred, children }: Props) {
  // The typeface is condensed: half an em is a little more than a letter.
  const width = children.length * size * 0.5 + 14;
  return (
    <>
      {kind === "limit" ? <rect x={centred ? x - width / 2 : x - 7} y={y - size * 1.02} width={width} height={size * 1.4} rx={3} className={styles.limitChip} /> : null}
      <text
        x={x}
        y={y}
        textAnchor={centred ? "middle" : "start"}
        fontSize={size}
        className={kind === "limit" ? styles.limitText : classes(styles.halo, kind === "alarm" ? styles.alarmText : styles.strong)}
      >
        {children}
      </text>
    </>
  );
}
