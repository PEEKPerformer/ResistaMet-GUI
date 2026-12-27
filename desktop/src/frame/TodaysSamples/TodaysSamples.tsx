// Today's samples of one mode, newest first, their values as dots with ± u on
// one shared scale.

import type { CSSProperties } from "react";
import { axisLabels } from "../../lib/format";
import { readout } from "../../lib/readout";
import { sampleScale, type SampleScale } from "../../lib/sampleScale";
import styles from "./TodaysSamples.module.css";

export interface TodaysSample {
  id: string;
  name: string;
  /** "14:27". */
  time: string;
  /** In base units; null when the run gave no result. */
  value: number | null;
  u?: number | null | undefined;
  /** Stands in place of a missing value, and beside a doubtful one: "no
   *  result", "at the limit". */
  note?: string | undefined;
}

export interface TodaysSamplesProps {
  title: string;
  unit: string;
  quantity: "r" | "v" | "i";
  samples: readonly TodaysSample[];
  /** The one just measured, or on the plane. */
  current?: string | undefined;
  onOpen?: ((id: string) => void) | undefined;
  /** Why the list could not be read; what it shows is then not all. */
  problem?: string | undefined;
}

type Measured = TodaysSample & { value: number };

export function TodaysSamples({ title, unit, quantity, samples, current, onOpen, problem }: TodaysSamplesProps) {
  const scale = sampleScale(samples.filter((s): s is Measured => s.value !== null));
  return (
    <section className={styles.today} aria-label={`${title}, today's samples`} data-quantity={quantity}>
      <header className={styles.title}>
        <h2>{title}</h2>
        <span>today</span>
      </header>
      {problem ? <p className={styles.problem}>Not read: {problem}</p> : null}
      {samples.length === 0 && !problem ? <p className={styles.quiet}>None yet.</p> : null}
      <ol className={styles.rows}>
        {samples.map((sample) => (
          <li key={sample.id} data-current={sample.id === current}>
            <Row sample={sample} unit={unit} scale={scale} onOpen={onOpen} />
          </li>
        ))}
      </ol>
      {scale ? <Ends scale={scale} unit={unit} /> : null}
    </section>
  );
}

interface RowProps {
  sample: TodaysSample;
  unit: string;
  scale: SampleScale | null;
  onOpen: ((id: string) => void) | undefined;
}

function Row({ sample, unit, scale, onOpen }: RowProps) {
  const { id, name, time, value, u, note } = sample;
  const words = (
    <>
      <span className={styles.name}>
        <b>{name}</b> <small>{time}</small>
      </span>
      <span className={styles.value}>
        {value === null ? null : <span>{readout({ value, u }, unit).text}</span>}
        {note ? <em>{note}</em> : null}
      </span>
    </>
  );
  return (
    <>
      {onOpen ? (
        <button type="button" className={styles.words} onClick={() => onOpen(id)}>
          {words}
        </button>
      ) : (
        <div className={styles.words}>{words}</div>
      )}
      {scale && value !== null ? <Dot scale={scale} value={value} u={u ?? 0} /> : null}
    </>
  );
}

function Dot({ scale, value, u }: { scale: SampleScale; value: number; u: number }) {
  const from = scale.place(value - u);
  const at = { "--at": scale.place(value), "--from": from, "--width": scale.place(value + u) - from } as CSSProperties;
  return (
    <div className={styles.track} style={at} aria-hidden="true">
      <i className={styles.bar} />
      <i className={styles.dot} />
    </div>
  );
}

function Ends({ scale, unit }: { scale: SampleScale; unit: string }) {
  // One prefix for both ends of a linear scale; decades need their own.
  const [low, high] = scale.log ? scale.ends.flatMap((end) => axisLabels([end], unit)) : axisLabels(scale.ends, unit);
  return (
    <div className={styles.ends} aria-hidden="true">
      <span>{scale.log ? "log scale" : ""}</span>
      <div>
        <span>{low}</span>
        <span>{high}</span>
      </div>
    </div>
  );
}
