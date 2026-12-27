// A row of named figures under a readout.

import type { ReactNode } from "react";
import styles from "./Stat.module.css";

export interface StatProps {
  label: string;
  value: string;
  /** Said more quietly after it: "0.08 %". */
  note?: string | undefined;
  /** Left out in the smallest window. */
  minor?: boolean | undefined;
}

/** `split`: in two columns, each note under its figure, for a narrow place. */
export function Stats({ split = false, children }: { split?: boolean | undefined; children: ReactNode }) {
  return (
    <dl className={styles.stats} data-split={split}>
      {children}
    </dl>
  );
}

export function Stat({ label, value, note, minor = false }: StatProps) {
  return (
    <div className={styles.stat} data-minor={minor}>
      <dt>{label}</dt>
      <dd>
        {value}
        {note ? <small>{note}</small> : null}
      </dd>
    </div>
  );
}
