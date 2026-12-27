// How the operator likes the map shown. UI-only, kept across restarts.

import { useSyncExternalStore } from "react";
import type { LabelMode, Quantity } from "../lib/map/figure";
import type { Pattern } from "../lib/map/pattern";

/** How the spots are shown beside the map. */
export type SpotsAs = "table" | "chart" | "readings" | "maps";

export interface MapViewState {
  /** Where the next spot is suggested. */
  pattern: Pattern;
  spotsAs: SpotsAs;
  /** What the spots are coloured by. */
  quantity: Quantity;
  /** Open question 4 of the spots design: labels are off until asked for. */
  labels: LabelMode;
  /** Nearest-spot (Voronoi) fill. Not an interpolation, and off by default. */
  cells: boolean;
  /** Whether an exported figure includes the photograph. */
  exportPhoto: boolean;
}

const STORAGE_KEY = "resistamet.map.view";
const DEFAULTS: MapViewState = { pattern: "free", spotsAs: "table", quantity: "rs", labels: "none", cells: false, exportPhoto: true };

function load(): MapViewState {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    // Without a quantity: earlier versions stored "none chosen" as null.
    const kept = stored ? (JSON.parse(stored) as Partial<MapViewState>) : {};
    return { ...DEFAULTS, ...kept, quantity: kept.quantity ?? DEFAULTS.quantity };
  } catch {
    return DEFAULTS;
  }
}

let state = load();
const listeners = new Set<() => void>();

export function useMapView(): MapViewState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
    () => state,
  );
}

export function setMapView(patch: Partial<MapViewState>): void {
  state = { ...state, ...patch };
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // fine
  }
  for (const listener of listeners) listener();
}
