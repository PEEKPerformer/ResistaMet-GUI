// Whether what is on screen is what the instrument is doing.

export type Contact =
  | "live"
  /** The backend answers but its event stream is down: no new readings. */
  | "stream-down"
  /** The backend does not answer. The last run state and the last readings
   *  are all there is, and either may be out of date. */
  | "lost";

export function contactOf({ backendReachable, connected }: { backendReachable: boolean | null; connected: boolean }): Contact {
  if (backendReachable === false) return "lost";
  return connected ? "live" : "stream-down";
}
