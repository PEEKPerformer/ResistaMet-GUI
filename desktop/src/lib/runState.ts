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

/** When the reading under way lets go of the output, whatever is pressed: "in
 *  about 56 s". The end is an estimate, and one that has passed does not end
 *  the reading. Null while there is none that takes long enough to say. */
export function readingEnds(status: Pick<SessionStatus, "reading_ends_at"> | null, nowMs: number): string | null {
  if (status?.reading_ends_at == null) return null;
  const left = status.reading_ends_at - nowMs / 1000;
  return left < 1 ? "any moment now" : `in about ${span(left)}`;
}

/** What that reading is called: a sweep takes a whole leg at once. */
export const readingName = (mode: Mode | null): string => (mode === "sweep" ? "leg" : "reading");

/** A run holds the instrument: measuring, paused, waiting for an answer or
 *  on its way down. Identifying it and measuring its cables hold it too, but
 *  are no run. */
export function runGoing(status: Pick<SessionStatus, "state"> | null): boolean {
  return status !== null && !["idle", "identifying", "nulling"].includes(status.state);
}
