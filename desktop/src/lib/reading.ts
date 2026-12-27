// What counts as a reading, and what is said about a sample that has none.
//
// The 2400 answers +9.9E37 when a value is out of range. It is a finite
// number, so left alone it is drawn, scales the axis to 1e38 and reads as
// "9.9e+25 TΩ". It is not a value; neither is the null the backend sends for
// a reading it could not parse. Both are a gap, and the gap says which.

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

/** What a row of the series carries beside its values: the backend's
 *  compliance word, or why there is no reading. */
export type SampleFlag = "OK" | "V_COMP" | "I_COMP" | "OVERFLOW" | "MISSING";

const FLAG_TEXT: Record<string, string> = {
  V_COMP: "voltage compliance",
  I_COMP: "current compliance",
  COMP: "compliance",
  OVERFLOW: "overflow",
  MISSING: "no reading",
};

/** In words; "" for a sample there is nothing to say about. */
export function flagText(flag: string): string {
  return flag === "OK" || flag === "" ? "" : (FLAG_TEXT[flag] ?? flag);
}

/** The trace must break here: a value is not there to be drawn. */
export function isGapFlag(flag: string): boolean {
  return flag === "OVERFLOW" || flag === "MISSING";
}

/** The flag of a sample from its measured values and compliance word. */
export function sampleFlag(measured: unknown[], compliance: string): string {
  if (measured.some((v) => typeof v === "number" && isOverflow(v))) return "OVERFLOW";
  if (measured.some((v) => Number.isNaN(plottable(v)))) return "MISSING";
  return compliance;
}
