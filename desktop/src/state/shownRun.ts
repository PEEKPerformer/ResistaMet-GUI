// The last run's results stay on screen after it ends, in three stores. They
// belong to the operator who made them.

import { resetSamples } from "./samples.ts";
import { forgetResult } from "./session.ts";
import { resetSweep } from "./sweep.ts";
import { resetVdp } from "./vdp.ts";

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
