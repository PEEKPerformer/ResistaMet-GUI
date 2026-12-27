// What the session's state says about a run.

import type { SessionStatus } from "../generated/session";
import type { Mode } from "../generated/settings";
import { span } from "./sweep/plan.ts";

/** Modes that read on a timer until stopped, and so can be paused and marked.
 *  A sweep is one command to the instrument; a van der Pauw run waits for a
 *  person at every step anyway. */
export function isContinuous(mode: Mode): boolean {
  return mode !== "sweep" && mode !== "vdp";
}

/** How much longer the reading under way keeps the output on, whatever is
 *  pressed: "56 s". Null when it is as good as over, or there is none. */
export function readingLeft(status: Pick<SessionStatus, "reading_ends_at"> | null, nowMs: number): string | null {
  const left = (status?.reading_ends_at ?? 0) - nowMs / 1000;
  return left < 2 ? null : span(left);
}

/** What that reading is called: a sweep takes a whole leg at once. */
export const readingName = (mode: Mode | null): string => (mode === "sweep" ? "leg" : "reading");

/** A run holds the instrument: measuring, paused, waiting for an answer or
 *  on its way down. Identifying it and measuring its cables hold it too, but
 *  are no run. */
export function runGoing(status: Pick<SessionStatus, "state"> | null): boolean {
  return status !== null && !["idle", "identifying", "nulling"].includes(status.state);
}
