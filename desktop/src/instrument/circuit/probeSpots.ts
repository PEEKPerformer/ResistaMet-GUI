// The spots of a map as the picture shows them, and the words on it. The
// values are the backend's; here they are only chosen, rounded and named. Pure.

import type { MapSpot } from "../../generated/maps";
import { formatEngineering, prefixFor } from "../../lib/format.ts";
import { edgeError, QUANTITIES, spotValue, type Quantity } from "../../lib/map/figure.ts";
import type { Outline, Point, PreflightState } from "../../lib/map/geometry.ts";
import { signedPercent } from "../../lib/map/spotPreflight.ts";

export interface ProbeSpot {
  index: number;
  label: string;
  /** mm from the centre of the sample, y up. null: the run gave none. */
  at: Point | null;
  angleDeg: number | null;
  /** The mean of the quantity shown, or null when it has none. */
  value: number | null;
  /** Left out of the mean. Its readings stay in the file. */
  excluded: boolean;
  /** "+2.4 %", the effect of the edge when it is worth saying. */
  edgeNote: string | null;
}

export function probeSpots(spots: MapSpot[], quantity: Quantity, edgeWarnPct: number, excluded: ReadonlySet<number>): ProbeSpot[] {
  return spots.map((spot) => {
    const error = edgeError(spot);
    const placed = typeof spot.x_mm === "number" && typeof spot.y_mm === "number";
    return {
      index: spot.index,
      label: spot.label,
      at: placed ? { x: spot.x_mm!, y: spot.y_mm! } : null,
      angleDeg: spot.angle_deg ?? null,
      value: spotValue(spot, quantity),
      excluded: excluded.has(spot.index),
      edgeNote: error !== null && Math.abs(error) * 100 > edgeWarnPct ? signedPercent(error) : null,
    };
  });
}

/** What the backend says about the position (POST /spots/preflight, or the
 *  run's geometry_warning). `relativeError` is a fraction; it is reported and
 *  never applied. */
export interface EdgeEffect {
  state: PreflightState;
  relativeError: number | null;
}

/** The two ends of a colour scale under one prefix, with the decimals it takes
 *  to tell its middle from its ends. */
export function rangeLabels(min: number, max: number, unit: string): { low: string; high: string; unit: string } {
  const { scale, prefix } = prefixFor(Math.max(Math.abs(min), Math.abs(max)), unit);
  const range = (max - min) / scale;
  const decimals = range > 0 ? Math.min(9, Math.max(0, 1 - Math.floor(Math.log10(range)))) : 0;
  return { low: (min / scale).toFixed(decimals), high: (max / scale).toFixed(decimals), unit: prefix + unit };
}

/** A coordinate with a real minus sign: "−18.7". */
export function signed(value: number, decimals = 1): string {
  const text = Math.abs(value).toFixed(decimals);
  return value < 0 && Number(text) !== 0 ? `−${text}` : text;
}

/** As many decimals as the position has, up to the 0.01 mm that is kept. */
export function positionWords({ x, y }: Point, angleDeg: number): string {
  const decimals = [x, y].some((v) => Math.abs(v * 10 - Math.round(v * 10)) > 1e-6) ? 2 : 1;
  const turned = angleDeg === 0 ? "" : `, ${signed(angleDeg, Number.isInteger(angleDeg) ? 0 : 1)}°`;
  return `x ${signed(x, decimals)}, y ${signed(y, decimals)} mm${turned}`;
}

export function outlineWords(outline: Outline | null): string {
  if (outline === null) return "Sample size not entered";
  if (outline.shape === "circle") return `Sample ${outline.diameterMm} mm across`;
  if (outline.shape === "rectangle") return `Sample ${outline.lengthMm} by ${outline.widthMm} mm`;
  return "Sample without edges";
}

/** "Tip 4 is off the sample". */
export function offWords(tips: number[]): string {
  return tips.length === 1 ? `Tip ${tips[0]} is off the sample` : `Tips ${tips.slice(0, -1).join(", ")} and ${tips[tips.length - 1]} are off the sample`;
}

export function edgeWords(edge: EdgeEffect | null, tipsOff: number[]): string | null {
  if (tipsOff.length > 0) return offWords(tipsOff);
  if (edge === null || edge.relativeError === null) return null;
  return `Edge effect ${signedPercent(edge.relativeError)}`;
}

export function spotWords(spot: ProbeSpot, quantity: Quantity): string {
  const said = [spot.label === `Spot ${spot.index}` ? spot.label : `Spot ${spot.index}, ${spot.label}`];
  said.push(spot.value === null ? "no value" : formatEngineering(spot.value, QUANTITIES[quantity].unit));
  if (spot.at !== null) said.push(positionWords(spot.at, spot.angleDeg ?? 0));
  if (spot.edgeNote !== null) said.push(`edge effect ${spot.edgeNote}`);
  if (spot.excluded) said.push("excluded");
  return said.join(", ");
}
