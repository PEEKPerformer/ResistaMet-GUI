// Several runs on one pair of axes. One of them is lit, in the colour of its
// quantity; the rest are ink. Which is which is said by the list beside the
// plot, where a run is picked: twelve colours would say less, and colour
// means a quantity here.

import { formatEngineering } from "../format.ts";
import { autoRange, clockTime, project, type Range, type RangeOptions } from "../plot/axis.ts";
import type { XYCurve } from "../plot/curvePlot.ts";
import { layoutPlot, magnitudeLabel, type Frame, type PlotFigure } from "../plot/figure.ts";
import type { TimeData, TimeTrace } from "../plot/timePlot.ts";
import { extent, nearestInTime, timeRuns } from "../plot/trace.ts";
import { fileTimeData, openingTraces } from "../resultFile.ts";
import { sweepInFile } from "../sweep/compare.ts";
import type { Leg } from "../../instrument/plane/ivGeometry.ts";
import type { ParsedCsv } from "../csv.ts";

/** As many as can be told apart, and read from a slow drive while one waits. */
export const OVERLAY_MAX = 12;

export interface OverlayRun {
  id: string;
  sample: string;
  data: TimeData;
  trace: TimeTrace;
}

/** A run's main quantity against its own time, or null for a file with none. */
export function overlayRun(id: string, sample: string, parsed: ParsedCsv): OverlayRun | null {
  const data = fileTimeData(parsed);
  const trace = openingTraces(parsed)[0];
  return data && trace && !sweepInFile(parsed) ? { id, sample, data, trace } : null;
}

export function wholeTime(runs: readonly OverlayRun[]): Range {
  const last = Math.max(0, ...runs.map(({ data }) => data.t.at(-1) ?? 0));
  return { min: 0, max: last > 0 ? last : 1 };
}

export function overlayPlot(runs: readonly OverlayRun[], lit: string | null, view: Range, options: RangeOptions, frame: Frame): PlotFigure {
  const log = options.log ?? false;
  const columns = Math.max(1, Math.round(frame.width));
  const drawn = runs.map((run) => ({ run, lines: timeRuns(run.data, run.data.values[run.trace.key] ?? [], view, columns, log) }));
  const every = drawn.flatMap(({ lines }) => lines);
  const { label = "", unit = "" } = runs[0]?.trace ?? {};
  const own = drawn.find(({ run }) => run.id === lit);
  const others = drawn.filter((one) => one !== own).flatMap(({ lines }) => lines);
  return layoutPlot({
    ...frame,
    x: { label: "t", scale: { ...view, log: false }, unit: "time" },
    panels: [
      {
        key: "y",
        label: log ? magnitudeLabel(label, every.some((line) => line.y.some((v) => v < 0))) : label,
        unit,
        scale: autoRange(extent(every, "y", log, view) ?? extent(every, "y", log), options),
        // The lit one last, on top.
        curves: [
          ...(others.length > 0 ? [{ label: "the others", color: "rest" as const, runs: others }] : []),
          ...(own ? [{ label: own.run.sample, color: own.run.trace.color, runs: own.lines }] : []),
        ],
      },
    ],
  });
}

/** The lit run's reading at the cursor. */
export function readOverlay(runs: readonly OverlayRun[], lit: string | null, figure: PlotFigure, px: number): { text: string; line: number; dots: { x: number; y: number }[] } | null {
  const run = runs.find(({ id }) => id === lit);
  const { from, to, scale } = figure.x;
  if (!run || px < from || px > to) return null;
  const at = nearestInTime(run.data.t, scale.min + ((px - from) / (to - from)) * (scale.max - scale.min));
  const t = run.data.t[at];
  const value = run.data.values[run.trace.key]?.[at];
  if (t === undefined || value === undefined) return null;
  const line = project(t, scale, from, to);
  const panel = figure.panels[0]!;
  const said = Number.isNaN(value) ? "no reading" : formatEngineering(value, run.trace.unit, 6);
  return {
    text: `${run.sample}   ${clockTime(t)}   ${said}`,
    line,
    dots: Number.isNaN(value) ? [] : [{ x: line, y: project(value, panel.scale, panel.bottom, panel.top) }],
  };
}

/** The curves of several sweeps, the lit one last and in the colour of what
 *  it measured. A sweep's way back stays dashed. */
export function overlayCurves(sweeps: readonly { id: string; sample: string; legs: readonly Leg[] }[], lit: string | null): XYCurve[] {
  const inOrder = [...sweeps.filter(({ id }) => id !== lit), ...sweeps.filter(({ id }) => id === lit)];
  return inOrder.flatMap(({ id, sample, legs }) =>
    legs.map(({ direction, voltages: x, currents: y, compliance }) => ({
      ...{ x, y, compliance, unlisted: id !== lit, dashed: direction === "reverse" },
      color: id === lit ? ("r" as const) : ("rest" as const),
      label: legs.length > 1 ? `${sample}, ${direction}` : sample,
    })),
  );
}

