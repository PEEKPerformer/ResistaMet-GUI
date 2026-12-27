// The backend's running statistics as the figures under the big number.

import type { QuantityStats } from "../../generated/events";
import { formatEngineering, toSignificant } from "../format.ts";
import { readout } from "../readout.ts";

export interface Figure {
  label: string;
  value: string;
  note?: string | undefined;
}

const NONE = "–";

/** 1260 as "1 260", with a space that does not break. */
export function grouped(count: number): string {
  return String(count).replace(/\B(?=(\d{3})+$)/g, "\u202f");
}

/** A value to the digits its uncertainty leaves it. */
function toDigitsOf(value: number | null | undefined, u: number | null | undefined, unit: string): string {
  if (typeof value !== "number") return NONE;
  const { sure, doubtful, unit: shown } = readout({ value, u }, unit);
  return `${sure}${doubtful} ${shown}`;
}

/** Two figures: neither a spread nor a percentage is known better. */
export const percent = (value: number): string => `${toSignificant(value, 2)} %`;

/** Mean, spread, extremes and drift of a run so far. A figure that does not
 *  exist yet keeps its place, so that nothing moves when it comes. */
export function figuresOf(stats: QuantityStats | null | undefined, unit: string): Figure[] {
  const { mean, sd, rsd_pct: rsd, min, max, u_inst: u } = stats ?? {};
  return [
    { label: "Mean", value: toDigitsOf(mean, u, unit) },
    {
      label: "SD",
      value: typeof sd === "number" ? formatEngineering(sd, unit, 2) : NONE,
      note: typeof rsd === "number" ? percent(rsd) : undefined,
    },
    { label: "Min", value: toDigitsOf(min, u, unit) },
    { label: "Max", value: toDigitsOf(max, u, unit) },
    { label: "Drift", ...driftOf(stats, unit) },
  ];
}

/** The change from the first reading to the last, with its own uncertainty:
 *  a drift no larger than that is none. */
function driftOf(stats: QuantityStats | null | undefined, unit: string): Pick<Figure, "value" | "note"> {
  const { drift, u_drift: u } = stats ?? {};
  if (typeof drift !== "number") return { value: NONE };
  const { sure, doubtful, uncertainty, unit: shown } = readout({ value: drift, u }, unit);
  const sign = drift > 0 ? "+" : "";
  return { value: `${sign}${sure}${doubtful} ${shown}`, note: uncertainty === null ? undefined : `± ${uncertainty}` };
}
