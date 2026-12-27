// What is said beside Start of a run the backend will take: a voltage that can
// hurt, and whether the run will stop to ask about it; a rate it cannot reach.
// In a few words: the question about the voltage, with the sample in view,
// comes after Start.

import type { Resolved } from "../api";
import { timedSilenceEnd } from "../safetySilence.ts";

export function startNote(resolved: Resolved | null, nowMs: number): string | undefined {
  return [hazardNote(resolved, nowMs), rateNote(resolved)].filter(Boolean).join(" ") || undefined;
}

/** The rate there will be, once more is asked for than these settings allow:
 *  the backend's figure for the most they do. */
export function rateNote(resolved: Pick<Resolved, "derived" | "warnings"> | null): string | null {
  const most = resolved?.derived.max_rate_hz;
  if (typeof most !== "number" || !resolved!.warnings.some((warning) => warning.keys.includes("sampling_rate"))) return null;
  return `Reads at about ${Number(most.toPrecision(2))}\u00a0Hz.`;
}

export function hazardNote(resolved: Pick<Resolved, "hazard" | "settings"> | null, nowMs: number): string | null {
  const hazard = resolved?.hazard ?? null;
  if (resolved === null || hazard === null || !hazard.hazardous) return null;
  const lost = typeof hazard.asked_v === "number" && typeof hazard.voltage_v === "number" && hazard.asked_v < hazard.voltage_v;
  const volts = `${lost ? "Up to " : ""}${hazard.voltage_v}\u00a0V on the leads${lost ? " if a sense lead comes off" : ""}, touch threshold ${hazard.threshold_v}\u00a0V.`;
  const measurement = resolved.settings.measurement ?? {};
  const until = hazard.silenced_until ? new Date(hazard.silenced_until * 1000) : timedSilenceEnd(measurement, nowMs);
  if (hazard.will_prompt ?? !(until !== null || measurement.safety_voltage_warn_silenced === true)) return `${volts} Asks before it turns on.`;
  return `${volts} Will not ask${until ? ` until ${until.toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}: silenced for this profile.`;
}
