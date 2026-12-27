// What the session's state says about a run.

import type { SessionStatus } from "../generated/session";

/** A run holds the instrument: measuring, paused, waiting for an answer or
 *  on its way down. Identifying holds it too, but is no run. */
export function runGoing(status: Pick<SessionStatus, "state"> | null): boolean {
  return status !== null && status.state !== "idle" && status.state !== "identifying";
}
