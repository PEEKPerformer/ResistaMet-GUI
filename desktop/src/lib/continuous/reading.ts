// What the three modes that read one sample on a timer have to show for a
// reading: a number with its uncertainty, or only a bound when something held
// the source. The numbers are the backend's own.

import type { Reading } from "../readout.ts";

export type TimedMode = "resistance" | "source_v" | "source_i";
export type Quantity = "r" | "v" | "i";

export const QUANTITY: Record<Quantity, { title: string; unit: string; value: string; u: string }> = {
  r: { title: "Resistance", unit: "Ω", value: "resistance", u: "resistance_unc" },
  v: { title: "Voltage", unit: "V", value: "voltage", u: "voltage_unc" },
  i: { title: "Current", unit: "A", value: "current", u: "current_unc" },
};

/** What a run is for, and so its big number. */
export const HEADLINE: Record<TimedMode, Quantity> = { resistance: "r", source_v: "i", source_i: "v" };

export interface Sampled {
  values: Readonly<Record<string, unknown>>;
  /** The row's flag, from the instrument's status word. */
  compliance: string;
}

/** The instrument was not doing what the run asked for, so the number is not
 *  of the quantity it stands under. */
const MISMATCH = "STATE_MISMATCH";

/** Flags of a reading that no limit held. Any other is a limit: the
 *  operator's, the protection's or the range's. */
const NOT_HELD: ReadonlySet<string> = new Set(["OK", "NO_STATUS", MISMATCH]);

/** The quantity a limit held, or null for a reading nothing stood in the way
 *  of. */
export function heldQuantity(mode: TimedMode, flag: string): "v" | "i" | null {
  if (NOT_HELD.has(flag)) return null;
  if (flag === "OVP") return "v";
  return mode === "source_v" ? "i" : "v";
}

/** Without a limit there would be more of what it held, and less of the rest:
 *  held at 5 V, a sample of 1 mA has at least 5 kΩ. */
function boundOf(quantity: Quantity, held: "v" | "i", value: number): "≥" | "≤" {
  const more = quantity === held || (quantity === "r" && held === "v");
  return more === value >= 0 ? "≥" : "≤";
}

export function readingOf(quantity: Quantity, mode: TimedMode, sample: Sampled | null): Reading {
  if (sample === null || sample.compliance === MISMATCH) return { value: null };
  const held = heldQuantity(mode, sample.compliance);
  const raw = sample.values[QUANTITY[quantity].value];
  if (raw === undefined) return { value: null };
  const value = typeof raw === "number" && !Number.isNaN(raw) ? raw : null;
  // The instrument had no number: past its range, which the flag tells from a
  // reply that could not be read.
  if (value === null) return { value: held === null ? null : Number.POSITIVE_INFINITY };
  if (held !== null) return { value, bound: boundOf(quantity, held, value) };
  const u = sample.values[QUANTITY[quantity].u];
  return { value, u: typeof u === "number" ? u : null };
}

/** A voltage source with no more current than the instrument can tell from
 *  zero: an open lead, or a sample beyond what these settings can read. */
export function readsOpen(mode: TimedMode, sample: Sampled | null): boolean {
  if (mode !== "source_v" || sample === null || sample.compliance !== "OK") return false;
  const { current, current_unc: u } = sample.values;
  return typeof current === "number" && typeof u === "number" && Math.abs(current) <= u;
}
