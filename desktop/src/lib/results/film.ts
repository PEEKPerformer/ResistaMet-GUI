// What a film's picture needs, from the header of one of its files.

import type { Outline } from "../map/geometry.ts";
import { numberIn, within } from "./stats.ts";

/** The sample's outline as the spot's run had it; null when it was not given. */
export function outlineOf(summary: unknown): Outline | null {
  const at = (key: string) => numberIn(summary, "metadata", `spot.sample.${key}`);
  const shape = within(summary, "metadata", "spot.sample.shape");
  const [diameterMm, widthMm, lengthMm] = [at("diameter_mm"), at("width_mm"), at("length_mm")];
  if (shape === "circle" && diameterMm !== null) return { shape, diameterMm };
  if (shape === "rectangle" && widthMm !== null && lengthMm !== null) return { shape, widthMm, lengthMm };
  return shape === "unbounded" ? { shape } : null;
}

/** The tip spacing, or that of the usual 40 mil head. */
export function spacingOf(summary: unknown): number {
  return (numberIn(summary, "metadata", "params.probe_spacing_cm") ?? 0.1016) * 10;
}
