// The cable null: the resistance of the leads with their tips shorted, taken
// off every 2-wire reading. In 4-wire the leads are not in the reading, so
// there a null would only make it wrong.

import type { Overrides } from "./overridesModel";

/** One measurement of it, as the backend keeps it for this PC's leads. */
export interface CableNull {
  resistance_ohm: number;
  /** The current it was measured at. */
  test_current_a: number;
  /** Unix seconds. */
  measured_at: number;
  measured_by: string;
  address: string;
}

const KEY = "res_cable_null";

/** The tab's values as a run is started with them: without a null in 4-wire,
 *  whatever the tab holds for the next 2-wire run. */
export function asSent(values: Overrides): Overrides {
  return values.res_measurement_type === "4-wire" && values[KEY] ? { ...values, [KEY]: 0 } : values;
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
  const used = values.res_measurement_type !== "4-wire";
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
  const time = `${String(at.getHours()).padStart(2, "0")}:${String(at.getMinutes()).padStart(2, "0")}`;
  return withDay ? `${at.toLocaleDateString(undefined, { day: "numeric", month: "short" })} ${time}` : time;
}
