// What the session's state says about a run.

import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";

/** Modes that read on a timer until stopped, and so can be paused and marked.
 *  A sweep is one command to the instrument; a van der Pauw run waits for a
 *  person at every step anyway. */
export function isContinuous(mode: Mode): boolean {
  return mode !== "sweep" && mode !== "vdp";
}

/** A run holds the instrument: measuring, paused, waiting for an answer or
 *  on its way down. Identifying it and measuring its cables hold it too, but
 *  are no run. */
export function runGoing(status: Pick<SessionStatus, "state"> | null): boolean {
  return status !== null && !["idle", "identifying", "nulling"].includes(status.state);
}
