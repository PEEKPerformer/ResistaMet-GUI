// The last run's results stay on screen after it ends, in three stores. They
// belong to the operator who made them.

import type { View } from "../lib/uiState.ts";
import { getRunFacts } from "./runFacts.ts";
import { originOf, resetSamples } from "./samples.ts";
import { forgetResult, getSessionSnapshot, type Ended } from "./session.ts";
import { getSweep, resetSweep } from "./sweep.ts";
import { noteSampleMeasured, noteSampleStarted } from "./ui.ts";
import { getVdp, resetVdp } from "./vdp.ts";

/** Clear what the last run left on screen. */
export function clearShownRun(): void {
  forgetResult();
  resetSamples();
  resetSweep(null);
  resetVdp(null);
}

/** Another operator has sat down: the last one's curve must not be read as
 *  theirs. A run still going stays, whoever is watching it. */
export function operatorChanged(previous: string | null, next: string | null, runState: string | undefined): void {
  if (previous === null || previous === next) return;
  if (runState === undefined || runState === "idle") clearShownRun();
}

/** The run has ended: did it measure its sample? One that was at the limit
 *  throughout, or whose result does not stand, did not. The results come before
 *  the end, so this waits for no list of runs. */
export function sampleEnded({ runId, ok }: Pick<Ended, "runId" | "ok">): void {
  const { statistics, testResult } = getRunFacts(runId);
  const sweep = getSweep().result;
  const measured =
    testResult !== null
      ? testResult.valid && testResult.value !== null
      : (getVdp().result?.valid ?? (statistics?.n ?? (sweep?.forward.n ?? 0) + (sweep?.reverse?.n ?? 0)) > 0);
  if (ok && measured) noteSampleMeasured(runId, originOf(runId).sample);
}

/** This window's start of a run was answered. A short run can be over by then. */
export function sampleStarted(runId: string, on: View, sample: string): void {
  noteSampleStarted(runId, on, sample);
  const { lastRunEnded } = getSessionSnapshot();
  if (lastRunEnded !== null) sampleEnded(lastRunEnded);
}
