// A finished sweep: its resistance with what it rests on, and the curve.

import type { CSSProperties, ReactNode } from "react";
import { Caption, FileLine } from "../../frame";
import { readout } from "../../lib/readout";
import type { ResultFileActions } from "../shared/useResultFile";
import type { SweepFinding } from "../../lib/sweep/words";
import { Readout, readoutLength, Stat, Stats } from "../../ui";
import styles from "./SweepView.module.css";

interface Props {
  finding: SweepFinding;
  sample: string | null;
  file: ResultFileActions;
  /** How it ended. */
  end: string;
  /** The curve. */
  children: ReactNode;
}

export function SweepResult({ finding, sample, file, end, children }: Props) {
  const { title, note, readings, stats, remark } = finding;
  const [first] = readings;
  const value = readings.length === 1 && first && first.reading.value !== null ? readout(first.reading, "Ω").text : null;
  return (
    <>
      <section className={styles.result} aria-label="Result">
        <Caption title={title} note={[note, sample].filter(Boolean).join(", ")} />
        <div className={styles.figures}>
          {readings.map(({ label, reading }) => (
            <div key={label ?? ""} className={styles.reading} data-several={readings.length > 1} style={{ "--length": readoutLength(reading, "Ω") } as CSSProperties}>
              {label === null ? null : <h2>{label}</h2>}
              <Readout reading={reading} unit="Ω" size={readings.length > 1 ? "small" : "medium"} />
            </div>
          ))}
          <Stats>
            {stats.map((stat) => (
              <Stat key={stat.label} {...stat} />
            ))}
          </Stats>
        </div>
        {remark ? <p className={styles.remark}>{remark}</p> : null}
        {file.name === null ? null : (
          <FileLine file={{ name: file.name, note: file.problem ?? end }} onOpenFolder={file.onOpenFolder} onCopy={value === null ? undefined : () => file.copy(value)} copied={file.copied} />
        )}
      </section>
      {children}
    </>
  );
}
