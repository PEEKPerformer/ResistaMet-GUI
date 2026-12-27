// The last run's results stay on screen after it ends, in three stores. They
// belong to the operator who made them.

import type { Event } from "../generated/events.ts";
import { getRunFacts } from "./runFacts.ts";
import { originOf, resetSamples } from "./samples.ts";
import { forgetResult } from "./session.ts";
import { getSweep, resetSweep } from "./sweep.ts";
import { noteSampleMeasured } from "./ui.ts";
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
export function applySampleEnded({ run_id: runId = null, payload }: Event<"run_ended">): void {
  const { statistics, testResult } = getRunFacts(runId);
  const sweep = getSweep().result;
  const measured =
    testResult !== null
      ? testResult.valid && testResult.value !== null
      : (getVdp().result?.valid ?? (statistics?.n ?? (sweep?.forward.n ?? 0) + (sweep?.reverse?.n ?? 0)) > 0);
  if (payload.ok !== false && measured) noteSampleMeasured(runId, originOf(runId).sample);
}
