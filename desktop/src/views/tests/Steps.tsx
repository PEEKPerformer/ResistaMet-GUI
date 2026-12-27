// The steps entered in a run, and saying that one was mistyped: in two
// presses, for its readings then belong to no step. Nothing leaves the file.

import { useState } from "react";
import type { TestResultPayload } from "../../generated/events";
import { formatElapsed } from "../../lib/format";
import { Key } from "../../ui";
import styles from "./tests.module.css";

export type EnteredStep = NonNullable<TestResultPayload["steps"]>[number];

interface Props {
  steps: readonly EnteredStep[];
  unit: string;
  /** Takes a step, counted from 1, out of the result. Absent: not now. */
  onWithdraw?: ((step: number) => void) | undefined;
  /** Counts a withdrawn one again. */
  onCount?: ((step: number) => void) | undefined;
}

export function Steps({ steps, unit, onWithdraw, onCount }: Props) {
  const [asked, setAsked] = useState<number | null>(null);
  return (
    <ol className={styles.steps} aria-label="Steps entered">
      {steps.map(({ value, at_s, withdrawn }, i) => {
        const step = i + 1;
        const said = `${value} ${unit}`.trim();
        return (
          <li key={step} data-withdrawn={withdrawn != null}>
            {asked === step && withdrawn == null ? (
              <>
                <Key onClick={() => (setAsked(null), onWithdraw?.(step))}>Withdraw {said}</Key>
                <Key onClick={() => setAsked(null)}>Keep</Key>
              </>
            ) : (
              <>
                <Key size="small" aria-label={`Step ${step}, ${said}${withdrawn == null ? "" : ", withdrawn"}`} disabled={withdrawn != null || !onWithdraw} onClick={() => setAsked(step)}>
                  <b>{said}</b> <small>{formatElapsed(at_s)}</small>
                </Key>
                {withdrawn != null && onCount ? (
                  <>
                    <small>withdrawn {withdrawn.replace(/T(\d\d:\d\d).*$/, " $1")}</small>
                    <Key size="small" onClick={() => onCount(step)}>
                      Count {said} again
                    </Key>
                  </>
                ) : null}
              </>
            )}
          </li>
        );
      })}
    </ol>
  );
}
