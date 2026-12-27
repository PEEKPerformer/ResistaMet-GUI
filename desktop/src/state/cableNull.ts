// The cable null this PC's backend keeps, for whoever measures here next.

import { useSyncExternalStore } from "react";
import type { CableNull } from "../lib/cableNull";

/** Undefined: this backend cannot measure one, or has not said yet. */
let record: CableNull | null | undefined;
const listeners = new Set<() => void>();

export function setCableNull(next: CableNull | null): void {
  record = next;
  for (const listener of listeners) listener();
}

export function useCableNull(): CableNull | null | undefined {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => record,
  );
}
