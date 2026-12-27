// One quantity against another, in the order it was measured: an I-V sweep.
// Each leg is its own curve. Every point is drawn, those with a flag
// hollow; the line joins them as they came, so a curve that turns back on
// itself is drawn turning back.

import { formatEngineering } from "../format.ts";
import { flagText, plottable } from "../reading.ts";
import { autoRange, project, type Range, type Scale } from "./axis.ts";
import { layoutPlot, magnitudeLabel, type DataColor, type Frame, type PlotFigure } from "./figure.ts";
import { extent, measuredRuns } from "./trace.ts";

export interface XYCurve {
  label: string;
  color: DataColor;
  dashed?: boolean;
  x: readonly number[];
  y: readonly number[];
  /** Per point: "OK", or the flag of its row (lib/reading.ts). */
  compliance?: readonly string[];
  /** Read by the cursor, and not in the key. */
  unlisted?: boolean;
}

export interface XYAxes {
  x: { label: string; unit: string };
  y: { label: string; unit: string };
}

export const IV_AXES: XYAxes = { x: { label: "V", unit: "V" }, y: { label: "I", unit: "A" } };

interface XYOptions {
  logX: boolean;
  logY: boolean;
  zero: boolean;
}

/** Markers on more points than this would run into a band. */
const MARKED_POINTS = 400;

export function curvePlot(
  curves: XYCurve[],
  axes: XYAxes,
  { logX, logY, zero }: XYOptions,
  zoom: { x: Range; y: Range } | null,
  frame: Frame,
): PlotFigure {
  const drawable = (x: number, y: number) => Number.isFinite(x) && Number.isFinite(y) && !(logX && x === 0) && !(logY && y === 0);
  const drawn = curves.map((curve) => {
    const x = curve.x.map(plottable);
    const y = curve.y.map(plottable);
    const hollow = { x: [] as number[], y: [] as number[], said: [] as string[] };
    x.forEach((value, i) => {
      const said = flagText(curve.compliance?.[i] ?? "OK");
      if (said === "" || !drawable(value, y[i]!)) return;
      hollow.x.push(value);
      hollow.y.push(y[i]!);
      if (!hollow.said.includes(said)) hollow.said.push(said);
    });
    return { curve, runs: measuredRuns(x, y, drawable), hollow };
  });
  const runs = drawn.flatMap((d) => d.runs);
  const scale = (axis: "x" | "y", log: boolean): Scale =>
    zoom ? { ...zoom[axis], log } : autoRange(extent(runs, axis, log), { log, zero });
  const label = (axis: "x" | "y", log: boolean) =>
    magnitudeLabel(axes[axis].label, log && runs.some((run) => run[axis].some((v) => v < 0)));
  return layoutPlot({
    ...frame,
    x: { label: label("x", logX), unit: axes.x.unit, scale: scale("x", logX) },
    panels: [
      {
        key: "y",
        label: label("y", logY),
        unit: axes.y.unit,
        scale: scale("y", logY),
        curves: drawn.map(({ curve, runs: own, hollow }) => ({
          label: curve.label,
          color: curve.color,
          dashed: curve.dashed ?? false,
          unlisted: curve.unlisted ?? false,
          runs: own,
          points: curve.x.length <= MARKED_POINTS,
          hollow,
        })),
      },
    ],
  });
}

/** How far from the pointer, in pixels, a point may be and still be read. */
const REACH = 40;

/** The measured point nearest the pointer on the plot, in words. */
export function readCurvePlot(curves: XYCurve[], axes: XYAxes, figure: PlotFigure, px: number, py: number): { text: string; x: number; y: number } | null {
  const panel = figure.panels[0]!;
  let best: { text: string; x: number; y: number } | null = null;
  let nearest = REACH;
  for (const curve of curves) {
    for (let i = 0; i < curve.x.length; i++) {
      const x = project(plottable(curve.x[i]), figure.x.scale, figure.x.from, figure.x.to);
      const y = project(plottable(curve.y[i]), panel.scale, panel.bottom, panel.top);
      const distance = Math.hypot(x - px, y - py);
      if (!(distance < nearest)) continue;
      nearest = distance;
      const said = [
        curves.length > 1 ? `${curve.label}, point ${i + 1}` : `point ${i + 1}`,
        `${axes.x.label} ${formatEngineering(curve.x[i]!, axes.x.unit, 6)}`,
        `${axes.y.label} ${formatEngineering(curve.y[i]!, axes.y.unit, 6)}`,
      ];
      const flag = flagText(curve.compliance?.[i] ?? "OK");
      if (flag !== "") said.push(flag);
      best = { text: said.join("   "), x, y };
    }
  }
  return best;
}
