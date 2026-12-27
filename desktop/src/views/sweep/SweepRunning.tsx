// A sweep that is going. The instrument runs a leg as one block, so there is
// nothing to show of it until it is over: what can be said is how long that
// takes and what Stop does meanwhile.

import type { ReactNode } from "react";
import { Caption } from "../../frame";
import { formatElapsed } from "../../lib/format";
import { timeLeftWords, type SweepClock } from "../../lib/sweep/clock";
import styles from "./SweepView.module.css";

interface Props {
  /** Null until the instrument has been told to start. */
  clock: SweepClock | null;
  /** Milliseconds. */
  now: number;
  legs: 1 | 2;
  /** Legs that have come back. */
  done: number;
  /** Stop was asked for: when the leg under way ends, which is the last. Unix seconds. */
  stopsAt?: number | null;
  children: ReactNode;
}

export function SweepRunning({ clock, now, legs, done, stopsAt = null, children }: Props) {
  const back = clock !== null && clock.backAt !== null;
  const which = legs === 1 ? "Sweeping" : back ? "Sweeping back" : "Sweeping out";
  const arrive = legs === 1 ? "The readings arrive together at the end." : done > 0 ? "The first leg is in; the second arrives when it ends." : "The readings of each leg arrive when it ends.";
  return (
    <>
      <section className={styles.result} aria-label="Sweep">
        <Caption title={clock === null ? "Setting up" : which} note={clock === null ? undefined : legs === 2 ? `leg ${back ? 2 : 1} of 2` : undefined} />
        <p className={styles.left} role="timer">
          {clock === null
            ? "Connecting"
            : stopsAt === null
              ? timeLeftWords(clock, now / 1000)
              : stopsAt - now / 1000 < 1
                ? "any moment now"
                : `about ${formatElapsed(Math.ceil(stopsAt - now / 1000))} left of this leg`}
        </p>
        <p className={styles.quiet}>
          {arrive} Stop acts {legs === 1 ? "then too" : "when a leg ends"}: the output stays on until then.
        </p>
      </section>
      {children}
    </>
  );
}
