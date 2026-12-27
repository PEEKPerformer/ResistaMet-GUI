// The photograph under the map: which one belongs to the map on the display,
// and how it lies on the film (state/mapPhoto.ts keeps it).

import { useEffect, useMemo } from "react";
import { useApi } from "../../app/AppContext";
import type { FigurePhoto } from "../../lib/map/figure";
import { outlineHalfExtents, type Point } from "../../lib/map/geometry";
import { followMap, loadStoredPhoto, setPhotoBackend, useMapPhoto, type PhotoState } from "../../state/mapPhoto";
import type { FourPoint } from "./useFourPoint";

export interface SamplePhoto {
  state: PhotoState;
  /** As the drawing and the figure take it. */
  photo: FigurePhoto | null;
  halfExtents: Point | null;
}

export function useSamplePhoto({ owner, map, mapId, outline, state: { current } }: FourPoint): SamplePhoto {
  const api = useApi();
  const state = useMapPhoto();
  const user = owner?.user ?? null;
  useEffect(() => setPhotoBackend(user === null ? null : { api, user }), [api, user]);
  // A map that ended because the operator asked for a new one keeps its
  // photograph; another film does not.
  useEffect(() => followMap(mapId, current === null), [mapId, current]);

  const halfExtents = useMemo(() => outline && outlineHalfExtents(outline), [outline]);
  const stored = map?.image ?? null;
  useEffect(() => {
    // The one kept beside the runs: the same after a reload, or on another PC.
    if (map && stored && state.photo === null) void loadStoredPhoto(map.map_id, stored, halfExtents);
  }, [map, stored, state.photo, halfExtents]);

  const { photo: loaded } = state;
  const photo = useMemo<FigurePhoto | null>(
    () =>
      loaded && {
        href: loaded.url,
        naturalWidth: loaded.naturalWidth,
        naturalHeight: loaded.naturalHeight,
        // Without an outline the photograph is the canvas: upright, centred,
        // and only its scale means anything.
        registration: halfExtents ? loaded.registration : { mmPerPx: loaded.registration.mmPerPx, centreXmm: 0, centreYmm: 0, rotationDeg: 0 },
        calibrated: loaded.calibrated,
      },
    [loaded, halfExtents],
  );
  return { state, photo, halfExtents };
}
