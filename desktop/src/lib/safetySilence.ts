// The touch-safety silence: what the prompt's answer asks for, and whether
// a timed one is in force for Settings to show.
//
// Whether a run is asked is the backend's decision (safety.warning_silenced);
// nothing here feeds it. The answer's fields are the SafetyAckFields
// contract, and the backend saves them to the run's profile.

import type { SafetyAckFields } from "../generated/session";

export type SilenceChoice = "ask" | "week" | "year" | "forever";

export const SILENCE_CHOICES: readonly { value: SilenceChoice; label: string }[] = [
  { value: "ask", label: "Ask every time" },
  { value: "week", label: "Don't ask again for 7 days" },
  { value: "forever", label: "Don't ask again" },
];

/** For the question about a lost sense lead: the backend keeps the answer for
 *  that question alone, and for a year at most. */
export const LEAD_SILENCE_CHOICES: readonly { value: SilenceChoice; label: string }[] = [
  { value: "ask", label: "Ask every time" },
  { value: "week", label: "Don't ask about sense leads for 7 days" },
  { value: "year", label: "For a year" },
];

/** The fields an acknowledge carries for a choice. A cancel carries none. */
export function silenceFields(choice: SilenceChoice): SafetyAckFields {
  switch (choice) {
    case "week":
      return { silence_for_days: 7 };
    case "year":
      return { silence_for_days: 365 };
    case "forever":
      return { silence_for_profile: true };
    default:
      return {};
  }
}

/** When a timed silence on this measurement section runs out, if it has not
 *  yet at `nowMs`; null when there is none or it is over. */
export function timedSilenceEnd(measurement: Record<string, unknown>, nowMs: number, key: keyof typeof UNSILENCED = "safety_voltage_warn_silenced_until"): Date | null {
  const until = measurement[key];
  if (typeof until !== "number" || !Number.isFinite(until)) return null;
  return until * 1000 > nowMs ? new Date(until * 1000) : null;
}

/** The measurement keys that put every question back on: no timed silence and
 *  no sticky one. */
export const UNSILENCED = {
  safety_voltage_warn_silenced_until: null,
  safety_voltage_warn_silenced: false,
  safety_sense_lead_silenced_until: null,
} as const;
