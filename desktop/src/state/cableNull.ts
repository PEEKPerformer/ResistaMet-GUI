// The cable null this PC's backend keeps, for whoever measures here next.

import type { CableNull } from "../lib/cableNull";
import { newStore, useStore } from "./store.ts";

/** Undefined: this backend cannot measure one, or has not said yet. */
const record = newStore<CableNull | null | undefined>(undefined);
export const setCableNull = record.set;
export const useCableNull = () => useStore(record);
