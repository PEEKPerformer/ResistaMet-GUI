// What a named test adds to its mode's screen, drawn by the Stage round
// whatever the view draws: before a run what the test fixes and checks, during
// it the test's own figure and its steps, after it the result first.

import type { ReactNode } from "react";
import type { Run } from "../shared/useRun";
import type { RunTest } from "../shared/runTest";
import { TestReady, TestWiring } from "./TestReady";
import { TestRecords, TestResult, useTestResult } from "./TestResult";
import { CheckLog } from "./CheckLog";
import { StepEntry } from "./StepEntry";
import { TestFields } from "./TestFields";
import styles from "./tests.module.css";

export interface NamedRun {
  run: Run;
  test: RunTest;
  phase: "ready" | "running" | "done";
}

interface Props extends NamedRun {
  children: ReactNode;
}

export function TestDisplay({ children, ...named }: Props) {
  const result = useTestResult();
  if (named.phase === "ready") {
    return (
      <>
        <TestReady {...named} />
        {children}
      </>
    );
  }
  // Until the test has a figure of its own the mode's is the first.
  if (result === null && named.phase === "running") return children;
  return (
    <div className={styles.under} data-phase={named.phase}>
      <TestResult {...named} result={result} />
      <div className={styles.mode} data-second={result !== null && !result.handed_on}>
        {children}
      </div>
    </div>
  );
}

export function TestPane({ children, ...named }: Props) {
  if (named.phase === "running") return children;
  return (
    <div className={styles.pane}>
      {named.phase === "done" ? <TestRecords {...named} /> : <TestWiring {...named} />}
      {named.test.definition.instrument_log ? <CheckLog /> : null}
      {children}
    </div>
  );
}

/** The test's own row over its mode's strip: what it has to be told, and
 *  during the run the steps set by hand. */
export function TestStrip({ children, run, test, phase }: Props) {
  const { step } = test.definition;
  return (
    <>
      {phase !== "running" ? <TestFields test={test} issues={run.resolved?.issues ?? []} locked={run.locked} /> : step ? <StepEntry step={step} /> : null}
      {children}
    </>
  );
}
