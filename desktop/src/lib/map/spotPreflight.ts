// The question POST /spots/preflight answers, and its answer as the drawing of
// the probe takes it.

import type { SpotPreflight, SpotPreflightRequest } from "../../generated/maps";
import type { EdgeEffect } from "../../instrument/circuit/probeSpots.ts";

/** A pre-flight names no run, so the spot's identity is a stand-in: only the
 *  position is looked at. */
const STAND_IN = { map_id: "preflight", index: 0, label: "next" };

/** Without a position the answer is how the rows will get Rs. */
export function preflightBody(username: string, overrides: Record<string, unknown>, position: { x_mm: number; y_mm: number } | null): SpotPreflightRequest {
  return { username, overrides, spot: position === null ? null : { ...STAND_IN, x_mm: position.x_mm, y_mm: position.y_mm } };
}

/** A fraction, signed, as a percentage. */
export function signedPercent(fraction: number): string {
  const pct = fraction * 100;
  const size = Math.abs(pct).toFixed(Math.abs(pct) < 10 ? 1 : 0);
  // What rounds to nothing has no direction.
  const sign = Number(size) === 0 ? "" : pct > 0 ? "+" : "−";
  return `${sign}${size} %`;
}

/** The edge's effect at the position asked about, for the drawing: against
 *  the factor the run's rows apply when there is one, else against a centred
 *  probe. Null when the answer is about no position. */
export function edgeEffect(answer: SpotPreflight | null): EdgeEffect | null {
  if (answer === null || answer.checked !== true) return null;
  const relativeError = [answer.relative_error_rows, answer.relative_error].find((v) => typeof v === "number") ?? null;
  return { state: answer.off_sample ? "off" : answer.near_edge ? "caution" : "ok", relativeError };
}
