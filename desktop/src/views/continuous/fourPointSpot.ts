// Between the four-point view and the backend's map: keep the store's copy
// current, and hold a position against the sample's outline.

import { useCallback, useEffect } from "react";
import type { ApiClient } from "../../lib/api";
import type { MapOwner } from "../../lib/map/mapId";
import { outlineFromSettings, preflight, type Preflight } from "../../lib/map/geometry";
import { useSession } from "../../state/session";
import { fetchMap } from "../../state/spotMap";
import { activeMapId, useSpots } from "../../state/spots";

/** Refetch when the map changes identity, whenever a spot completes and when
 *  the backend is back. Returns a way to ask again. */
export function useMapSync(api: ApiClient, owner: MapOwner | null): () => void {
  const spots = useSpots();
  const mapId = activeMapId(spots, owner);
  const user = owner?.user ?? null;
  const { completions } = spots;
  const reachable = useSession().backendReachable !== false;
  const read = useCallback(() => {
    if (mapId === null || user === null || !reachable) return;
    // What went wrong is in the store, for the panel and for Start.
    fetchMap(api, user, mapId).catch(() => undefined);
  }, [api, mapId, user, reachable]);
  useEffect(read, [read, completions]);
  return read;
}

/** What the client can say about a position before Start: exact for a tip
 *  off the sample, a guess for near an edge. null without a position or
 *  without an outline to hold it against. */
export function preflightFor(measurement: Record<string, unknown>, pending: { x_mm: number; y_mm: number } | null): Preflight | null {
  if (pending === null) return null;
  const outline = outlineFromSettings(measurement);
  if (outline === null) return null;
  const spacingCm = typeof measurement.fpp_spacing_cm === "number" ? measurement.fpp_spacing_cm : 0.1016;
  const angleDeg = typeof measurement.fpp_array_angle_deg === "number" ? measurement.fpp_array_angle_deg : 0;
  return preflight(outline, { x: pending.x_mm, y: pending.y_mm }, angleDeg, spacingCm * 10);
}

/** "0.5 s beyond the edge", in the backend's words for the same thing. */
export function describeClearance(p: Preflight): string {
  if (p.clearanceS === null) return "";
  return p.state === "off"
    ? `a probe tip is ${Math.abs(p.clearanceS).toFixed(2)} s beyond the edge`
    : `nearest tip ${p.clearanceS.toFixed(1)} s from the edge`;
}
