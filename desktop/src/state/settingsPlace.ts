// Which part of Settings is showing. It is the same part after a look at a
// measurement.

import { useSyncExternalStore } from "react";
import type { Mode } from "../generated/settings";
import type { Section } from "../lib/profileFields";

/** A section; of the defaults, those of one mode. */
export type Place = Exclude<Section, "defaults"> | `defaults:${Mode}`;

let place: Place = "instrument";
const listeners = new Set<() => void>();

export function showPlace(next: Place): void {
  place = next;
  for (const listener of listeners) listener();
}

export function usePlace(): Place {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => place,
  );
}
