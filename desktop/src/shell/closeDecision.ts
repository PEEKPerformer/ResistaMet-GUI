// What a request to close the window should do, given what the backend says
// the session is doing. Kept apart from the component so it can be tested.

import type { SessionStatus } from "../generated/session";
import { readingEnds, readingName } from "../lib/runState.ts";

export type CloseDecision =
  /** Nothing is running: close without a word. */
  | { kind: "close" }
  /** A run would be stopped: the operator decides. */
  | { kind: "ask"; mode: SessionStatus["mode"] }
  /** The instrument tests itself, which is no run and has no file. */
  | { kind: "ask-self-test" }
  /** The backend did not say. A run cannot be ruled out, so ask. */
  | { kind: "ask-unknown" };

/** `status` is null when the backend could not be asked or did not answer. */
export function decideClose(status: SessionStatus | null): CloseDecision {
  if (status === null) return { kind: "ask-unknown" };
  // Asking who is there, as the window does when it opens, stops for nobody.
  // All else holds the instrument: a run, one parked on a prompt or still on
  // its way down, or the cables being measured.
  if (status.state === "idle" || status.state === "identifying") return { kind: "close" };
  if (status.state === "self_testing") return { kind: "ask-self-test" };
  return { kind: "ask", mode: status.mode };
}

/** What stands between the answer and the output being off: a reading that
 *  nothing cuts short. Null when there is none. */
export function heldOn(status: SessionStatus | null, nowMs: number): string | null {
  const ends = readingEnds(status, nowMs);
  return ends && `This ${readingName(status!.mode)} cannot be interrupted: the output stays on until it ends, ${ends}. The app closes when it is off.`;
}
