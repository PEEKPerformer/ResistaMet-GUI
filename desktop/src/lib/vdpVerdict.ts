// What a van der Pauw result's check line says.
//
// F76 compares two groups of wirings. They are reciprocal: the same contacts
// with current and voltage exchanged, which read the same on any linear
// sample. So the line gives how far apart they are and F76's limit, and does
// not call the sample homogeneous, which this cannot show.
//
// An invalid result (readings in voltage compliance, or signs that cannot be
// one sample's) is neither within the limit nor over it: its numbers are kept
// for diagnosis and it is shown as invalid, with the run's reason.

import type { VdpResultPayload } from "../generated/events";

/** ASTM F76 §11.1, for a result from before the limit was recorded with it. */
const F76_LIMIT_PCT = 10;

export interface VdpVerdict {
  tone: "ok" | "danger";
  label: string;
  detail: string;
}

type Checked = Pick<VdpResultPayload, "valid" | "invalid_reason" | "homogeneous" | "asymmetry_pct" | "asymmetry_limit_pct">;

export function vdpVerdict(result: Checked): VdpVerdict {
  // A result from before the field existed has no `valid`: it is valid.
  if (result.valid === false) {
    return { tone: "danger", label: "Invalid result", detail: result.invalid_reason || "no reason given" };
  }
  return {
    tone: result.homogeneous ? "ok" : "danger",
    label: `Groups A and B ${apart(result.asymmetry_pct)} apart`,
    detail: `F76 allows ${result.asymmetry_limit_pct ?? F76_LIMIT_PCT} %`,
  };
}

/** Non-finite numbers arrive as null, whatever the generated type says. */
export function apart(pct: number | null): string {
  if (typeof pct !== "number" || !Number.isFinite(pct)) return "– %";
  return `${pct.toFixed(pct < 9.995 ? 2 : 1)} %`;
}
