// The cable null this PC's backend keeps, for whoever measures here next.

import type { ApiClient } from "../lib/api";
import type { CableNull } from "../lib/cableNull";
import { setOverride } from "./overrides.ts";
import { newStore, useStore } from "./store.ts";

/** The setting of a tab that takes it off. */
export const NULL_KEY = "res_cable_null";

/** Undefined: this backend cannot measure one, or has not said yet. */
const record = newStore<CableNull | null | undefined>(undefined);
export const setCableNull = record.set;
export const useCableNull = () => useStore(record);

const measuring = newStore(false);
export const getMeasuringLeads = measuring.get;
/** This window is having them measured, whatever view is open. The output is on. */
export const useMeasuringLeads = () => useStore(measuring);

/** Have them measured, tips shorted, and taken off on that operator's tab,
 *  whoever is selected by then. */
export async function measureLeads(api: Pick<ApiClient, "measureCableNull" | "status">, username: string, tab: string, amps: number): Promise<void> {
  measuring.set(true);
  try {
    const measured = await api.measureCableNull(username, amps);
    record.set(measured);
    setOverride(tab, NULL_KEY, measured.resistance_ohm, username);
  } finally {
    // The last one may still say that they are being measured.
    await api.status().catch(() => undefined);
    measuring.set(false);
  }
}
