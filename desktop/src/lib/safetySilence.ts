// The silence a person can give with the answer to the touch-safety question,
// and how Settings shows one. Whether a run is asked is the backend's decision
// (safety.covering_silence); nothing here feeds it.

import type { TouchSafety } from "./touchSafety";

export type SilenceChoice = "ask" | "today";

/** What each choice covers is safety.silence_for_answer: the voltage that was
 *  set, and beyond it only what a lost sense lead would make of it. */
export function silenceChoices({ volts, asked, leadOnly }: Pick<TouchSafety, "volts" | "asked" | "leadOnly">): readonly { value: SilenceChoice; label: string }[] {
  const covers = leadOnly || asked === undefined ? `up to ${volts}` : `up to ${asked}, or ${volts} if a sense lead comes off`;
  return [
    { value: "ask", label: "Ask every time" },
    { value: "today", label: `Don't ask ${leadOnly ? "about lost sense leads" : "again"} today, ${covers}` },
  ];
}

/** The two questions there are, as the profile's keys name them. */
export type SilenceAbout = "voltage_warn" | "sense_lead";

const keysOf = (about: SilenceAbout) => [`safety_${about}_silenced_until`, `safety_${about}_silenced_v`] as const;

/** Up to how many volts a profile is not asked today; null when it is. One that
 *  does not end with today, or names no voltage, is from an earlier version and
 *  counts for nothing. */
export function silencedUpTo(measurement: Readonly<Record<string, unknown>>, about: SilenceAbout, nowMs: number): number | null {
  const [until, volts] = keysOf(about).map((key) => measurement[key]);
  if (typeof until !== "number" || typeof volts !== "number") return null;
  const lastOfIt = new Date(until * 1000 - 1);
  return until * 1000 > nowMs && lastOfIt.toDateString() === new Date(nowMs).toDateString() ? volts : null;
}

/** What puts the question back on. */
export const unsilenced = (about: SilenceAbout) => keysOf(about).map((key) => ({ section: "measurement", key, value: null }) as const);
