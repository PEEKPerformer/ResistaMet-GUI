// The cable null: the resistance of the leads with their tips shorted, which
// the backend takes off every 2-wire reading. A 4-wire reading does not include
// the leads: a null that is set is left out there, and shown so.

import type { CableNullRecord as CableNull } from "../generated/session";
import type { Overrides } from "./overridesModel";
import { clock } from "./resultsToday.ts";

export type { CableNull };

const KEY = "res_cable_null";

/** What is taken off every reading of a run with these settings, in ohms. */
export function takenOff(values: Overrides): number {
  const ohms = values[KEY];
  return typeof ohms === "number" && values.res_measurement_type !== "4-wire" ? ohms : 0;
}

export interface NullShown {
  ohms: number;
  /** "Ana, 14:05", with the day when it was not today; "from the profile"
   *  for a number nobody here measured. */
  origin: string;
  /** Not today's: cables get changed. */
  old: boolean;
  used: boolean;
}

/** The null on the tab, and where it came from; null when there is none. */
export function shownNull(values: Overrides, record: CableNull | null, now: Date): NullShown | null {
  const ohms = values[KEY];
  if (typeof ohms !== "number" || ohms <= 0) return null;
  const used = takenOff(values) > 0;
  if (record === null || record.resistance_ohm !== ohms) return { ohms, origin: "from the profile", old: false, used };
  const at = new Date(record.measured_at * 1000);
  const old = at.toDateString() !== now.toDateString();
  return { ohms, origin: `${record.measured_by}, ${when(at, old)}`, old, used };
}

/** A null somebody measured on these leads that this tab does not use. */
export function offeredNull(values: Overrides, record: CableNull | null): CableNull | null {
  return record !== null && record.resistance_ohm > 0 && !values[KEY] ? record : null;
}

export function when(at: Date, withDay: boolean): string {
  const time = clock(at.getTime() / 1000);
  return withDay ? `${at.toLocaleDateString(undefined, { day: "numeric", month: "short" })} ${time}` : time;
}
