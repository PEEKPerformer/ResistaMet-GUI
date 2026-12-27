// Keeps the store's copy of the backend's map current.

import { useCallback, useEffect } from "react";
import type { ApiClient } from "../../lib/api";
import type { MapOwner } from "../../lib/map/mapId";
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
    // What went wrong is in the store, for the view and for Start.
    fetchMap(api, user, mapId).catch(() => undefined);
  }, [api, mapId, user, reachable]);
  useEffect(read, [read, completions]);
  return read;
}
