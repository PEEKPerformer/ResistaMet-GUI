// Moving the photograph under the outline. The outline stays put: it is the
// sample, and the sample is the coordinate system. Pure.

import type { Point, Registration } from "../../lib/map/geometry.ts";

/** The photograph dragged from one point of the sample to another, mm. */
export function draggedPhoto(photo: Registration, from: Point, to: Point): Registration {
  return { ...photo, centreXmm: photo.centreXmm + (to.x - from.x), centreYmm: photo.centreYmm + (to.y - from.y) };
}

/** The photograph scaled by `factor` with the point of it at `anchor` held. */
export function scaledPhoto(photo: Registration, anchor: Point, factor: number): Registration {
  return {
    ...photo,
    mmPerPx: photo.mmPerPx * factor,
    centreXmm: anchor.x + (photo.centreXmm - anchor.x) * factor,
    centreYmm: anchor.y + (photo.centreYmm - anchor.y) * factor,
  };
}

/** What one notch of the wheel does, from its `deltaY`. */
export const wheelFactor = (deltaY: number): number => Math.exp(-deltaY * 0.0015);
