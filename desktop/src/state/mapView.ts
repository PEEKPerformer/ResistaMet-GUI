// How the operator likes the map shown. UI-only, kept across restarts.

import type { LabelMode, Quantity } from "../lib/map/figure";
import type { Pattern } from "../lib/map/pattern";
import { newKeptStore, useStore } from "./store.ts";

/** How the spots are shown beside the map. */
export type SpotsAs = "table" | "chart" | "readings" | "maps";

interface MapViewState {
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

const DEFAULTS: MapViewState = { pattern: "free", spotsAs: "table", quantity: "rs", labels: "none", cells: false, exportPhoto: true };

const view = newKeptStore("resistamet.map.view", (text): MapViewState => {
  // Without a quantity: earlier versions stored "none chosen" as null.
  const kept = text ? (JSON.parse(text) as Partial<MapViewState>) : {};
  return { ...DEFAULTS, ...kept, quantity: kept.quantity ?? DEFAULTS.quantity };
});
export const useMapView = () => useStore(view);
export const setMapView = (patch: Partial<MapViewState>): void => view.set({ ...view.get(), ...patch });
