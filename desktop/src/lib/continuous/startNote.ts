// What is said beside Start of a run the backend will take: a voltage that can
// hurt, and whether the run will stop to ask about it; a range that failed its
// self-test; a rate it cannot reach.
// In a few words: the question about the voltage, with the sample in view,
// comes after Start.

import type { Resolved } from "../api";
import type { HazardPreview } from "../../generated/settings";

export function startNote(resolved: Resolved | null): string | undefined {
  return [hazardNote(resolved), resolved?.self_test_found, rateNote(resolved)].filter(Boolean).join(" ") || undefined;
}

/** The rate there will be, once more is asked for than these settings allow:
 *  the backend's figure for the most they do. */
export function rateNote(resolved: Pick<Resolved, "derived" | "warnings"> | null): string | null {
  const most = resolved?.derived.max_rate_hz;
  if (typeof most !== "number" || !resolved!.warnings.some((warning) => warning.keys.includes("sampling_rate"))) return null;
  return `Reads at about ${Number(most.toPrecision(2))}\u00a0Hz.`;
}

type Hazard = Pick<HazardPreview, "hazardous" | "voltage_v" | "asked_v" | "threshold_v" | "will_prompt" | "silenced_up_to_v">;

export function hazardNote(resolved: { hazard: Hazard | null } | null): string | null {
  const hazard = resolved?.hazard;
  if (!hazard?.hazardous) return null;
  const { voltage_v: volts, asked_v: asked } = hazard;
  const lost = asked !== null && volts !== null && asked < volts;
  return `${lost ? "Up to " : ""}${volts}\u00a0V on the leads${lost ? " if a sense lead comes off" : ""}, touch threshold ${hazard.threshold_v}\u00a0V. ${hazard.will_prompt ? "Asks before it turns on." : silenced(hazard)}`;
}

export const silenced = ({ silenced_up_to_v: volts }: Pick<Hazard, "silenced_up_to_v">): string => `Will not ask: silenced today, up to ${volts}\u00a0V.`;
