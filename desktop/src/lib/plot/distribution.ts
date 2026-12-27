// Two pictures of repeatability: how one spot's samples are spread, and how
// the spots of a sample compare. Drawing only: a mean or an uncertainty
// shown here is the backend's and is passed in.

import { formatEngineering } from "../format.ts";
import { readout } from "../readout.ts";
import { plottable } from "../reading.ts";
import { autoRange, project, unproject, type Range } from "./axis.ts";
import { layoutPlot, type DataColor, type Frame, type PlotFigure } from "./figure.ts";

export interface Quantity {
  label: string;
  unit: string;
  color: DataColor;
}

export interface Bin {
  from: number;
  to: number;
  count: number;
}

/** Equal bins over the values, a third as many as there are values and
 *  between 5 and 30, as v1 drew them. Values that are not there are left
 *  out; equal ones are one bin. */
export function histogramBins(raw: (number | null)[]): Bin[] {
  const values = raw.map(plottable).filter((v) => !Number.isNaN(v));
  if (values.length === 0) return [];
  let min = Infinity;
  let max = -Infinity;
  for (const v of values) {
    min = Math.min(min, v);
    max = Math.max(max, v);
  }
  const size = Math.max(Math.abs(min), Math.abs(max));
  // A spread in the last bits is rounding, not a distribution.
  if (max - min <= 1e-9 * size) {
    const half = size === 0 ? 0.5 : size / 1000;
    return [{ from: min - half, to: max + half, count: values.length }];
  }
  const n = Math.min(30, Math.max(5, Math.floor(values.length / 3)));
  const width = (max - min) / n;
  const bins = Array.from({ length: n }, (_, i) => ({ from: min + i * width, to: min + (i + 1) * width, count: 0 }));
  // The highest value ends the last bin rather than starting another.
  for (const v of values) bins[Math.min(n - 1, Math.floor((v - min) / width))]!.count += 1;
  return bins;
}

export function histogramPlot(bins: Bin[], quantity: Quantity, mean: number | null, frame: Frame): PlotFigure {
  const range: Range | null = bins.length > 0 ? { min: bins[0]!.from, max: bins.at(-1)!.to } : null;
  const tallest = Math.max(1, ...bins.map((bin) => bin.count));
  return layoutPlot({
    ...frame,
    x: { label: quantity.label, unit: quantity.unit, scale: autoRange(range) },
    panels: [{ key: "count", label: "Samples", unit: "", scale: autoRange({ min: 0, max: tallest }, { zero: true }), curves: [], bars: { color: quantity.color, at: bins } }],
    marks: mean !== null && Number.isFinite(mean) ? [{ at: mean, label: "mean" }] : [],
  });
}

export function readHistogram(bins: Bin[], quantity: Quantity, figure: PlotFigure, x: number): string | null {
  const value = unproject(x, figure.x.scale, figure.x.from, figure.x.to);
  const bin = bins.find((b) => value >= b.from && value <= b.to);
  if (!bin) return null;
  const edge = (v: number) => formatEngineering(v, quantity.unit, 5);
  return `${edge(bin.from)} to ${edge(bin.to)}   ${bin.count} ${bin.count === 1 ? "sample" : "samples"}`;
}

export interface SpotValue {
  label: string;
  /** Null for a spot with no result: every sample in compliance, say. */
  value: number | null;
  /** Its uncertainty, or null when there is none to give. */
  u: number | null;
}

/** The spots side by side as points with error bars. Not as bars: a bar's
 *  length is its value, and these axes do not start at zero. A spot with no
 *  value keeps its place, empty. */
export function spotPlot(spots: SpotValue[], quantity: Quantity, mean: number | null, frame: Frame): PlotFigure {
  const placed = spots.map((spot, i) => ({ x: i + 1, value: plottable(spot.value), u: Math.abs(plottable(spot.u)) || 0 }));
  const there = placed.filter((spot) => !Number.isNaN(spot.value));
  const reach = there.flatMap((spot) => [spot.value - spot.u, spot.value + spot.u]);
  const range = reach.length > 0 ? { min: Math.min(...reach), max: Math.max(...reach) } : null;
  // A name needs some 60 pixels; with less, every second, third... is named.
  const every = Math.max(1, Math.ceil((60 * spots.length) / Math.max(1, frame.width - 80)));
  const named = spots.map((spot, i) => ({ at: i + 1, label: spot.label.length > 10 ? `${spot.label.slice(0, 9)}…` : spot.label })).filter((_, i) => i % every === 0);
  return layoutPlot({
    ...frame,
    x: {
      label: "Spot",
      unit: "",
      scale: { min: 0.5, max: Math.max(1, spots.length) + 0.5, log: false },
      ticks: { at: named.map((n) => n.at), labels: named.map((n) => n.label), unit: "" },
    },
    panels: [
      {
        key: "value",
        label: quantity.label,
        unit: quantity.unit,
        scale: autoRange(range),
        curves: [{ label: quantity.label, color: quantity.color, runs: there.map((spot) => ({ x: [spot.x], y: [spot.value] })) }],
        whiskers: { color: quantity.color, at: there.filter((spot) => spot.u > 0).map((spot) => ({ x: spot.x, low: spot.value - spot.u, high: spot.value + spot.u })) },
        ...(mean !== null && Number.isFinite(mean) ? { level: mean } : {}),
      },
    ],
  });
}

export function readSpotPlot(spots: SpotValue[], quantity: Quantity, figure: PlotFigure, x: number): { text: string; dots: { x: number; y: number }[] } | null {
  const i = Math.round(unproject(x, figure.x.scale, figure.x.from, figure.x.to)) - 1;
  const spot = spots[i];
  if (!spot) return null;
  const panel = figure.panels[0]!;
  const y = project(plottable(spot.value), panel.scale, panel.bottom, panel.top);
  const at = project(i + 1, figure.x.scale, figure.x.from, figure.x.to);
  const value = Number.isNaN(plottable(spot.value)) ? "no result" : readout({ value: spot.value, u: spot.u }, quantity.unit).text;
  return { text: `${spot.label}   ${value}`, dots: Number.isFinite(y) ? [{ x: at, y }] : [] };
}
