// What counts as a reading, and what is said about a sample that has none.
//
// The 2400 answers +9.9E37 when a value is out of range. It is a finite
// number, so left alone it is drawn, scales the axis to 1e38 and reads as
// "9.9e+25 TΩ". It is not a value; neither is the null the backend sends for
// a reading it could not parse. Both are a gap, and the gap says which.

import type { SamplePayload } from "../generated/events.ts";

/** At or above this a number is the instrument's overflow, not a reading:
 *  a tenth of the 9.9E37 the manual gives, and far above anything real. */
export const OVERFLOW = 9.9e36;

export function isOverflow(value: number): boolean {
  return Math.abs(value) >= OVERFLOW;
}

/** The value a plot may draw, or NaN: a gap. */
export function plottable(raw: unknown): number {
  return typeof raw === "number" && Math.abs(raw) < OVERFLOW ? raw : NaN;
}

/** What a row of the series carries beside its values: the backend's flag,
 *  or why there is no reading. */
export type SampleFlag = NonNullable<SamplePayload["compliance"]> | "OVERFLOW" | "MISSING";

/** Only the operator's own limit is called compliance. */
const FLAG_TEXT: Record<Exclude<SampleFlag, "OK">, string> = {
  STATE_MISMATCH: "reported state not as asked",
  V_COMP: "voltage compliance",
  I_COMP: "current compliance",
  COMP: "compliance",
  OVP: "held by overvoltage protection",
  RANGE_COMP: "held by the measurement range",
  OVERRANGE: "over range",
  NO_STATUS: "status not read",
  OVERFLOW: "overflow",
  MISSING: "no reading",
};

const LIMITS: readonly string[] = ["V_COMP", "I_COMP", "COMP", "OVP", "RANGE_COMP", "OVERRANGE"] satisfies SampleFlag[];

/** Something held the source: the operator's limit or another. */
export function isLimitFlag(flag: string): boolean {
  return LIMITS.includes(flag);
}

/** In words; "" for a sample there is nothing to say about. */
export function flagText(flag: string): string {
  return flag === "OK" || flag === "" ? "" : ((FLAG_TEXT as Record<string, string>)[flag] ?? flag);
}

/** The trace must break here: a value is not there to be drawn. */
export function isGapFlag(flag: string): boolean {
  return flag === "OVERFLOW" || flag === "OVERRANGE" || flag === "MISSING";
}

/** The flag of a sample from its measured values and the backend's flag. */
export function sampleFlag(measured: unknown[], compliance: string): string {
  if (compliance === "OVERRANGE") return compliance;
  if (measured.some((v) => typeof v === "number" && isOverflow(v))) return "OVERFLOW";
  if (measured.some((v) => Number.isNaN(plottable(v)))) return "MISSING";
  return compliance;
}
