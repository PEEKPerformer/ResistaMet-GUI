// The voltage a run can put on leads a person handles, said before Start,
// with whether the run will stop to ask about it.

import type { Hazard } from "./api";
import { timedSilenceEnd } from "./safetySilence.ts";

/** `measurement` is the profile's as the backend resolved it. Null when there
 *  is nothing to say. */
export function hazardText(hazard: Hazard | null, measurement: Record<string, unknown>, nowMs: number): string | null {
  if (hazard === null || !hazard.hazardous) return null;
  const voltage = hazard.explanation ?? `${hazard.reason} = ${hazard.voltage_v} V is at or above the ${hazard.threshold_v} V touch-safety threshold.`;
  const until = hazard.silenced_until ? new Date(hazard.silenced_until * 1000) : timedSilenceEnd(measurement, nowMs);
  const silenced = until !== null || measurement.safety_voltage_warn_silenced === true;
  // A backend that says whether it will ask knows better than the profile does.
  if (hazard.will_prompt ?? !silenced) return `${voltage} You will be asked to acknowledge before the output turns on.`;
  return `${voltage} You will not be asked: the warning is silenced ${until ? `until ${until.toLocaleString()}` : "for this profile"} (Settings ▸ Voltage warning).`;
}
