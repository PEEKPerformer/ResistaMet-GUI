// A run against elapsed time: one strip per quantity, stacked over the same
// seconds. Voltage and current each have their own axis and their own space;
// on one pair of axes one of the two always hid the other.

import { formatEngineering } from "../format.ts";
import { flagText } from "../reading.ts";
import { autoRange, clockTime, project, unproject, type Range, type RangeOptions } from "./axis.ts";
import { layoutPlot, magnitudeLabel, panelsThatFit, type DataColor, type Frame, type PlotFigure } from "./figure.ts";
import { extent, flagSpans, nearestInTime, timeRuns, type TimeSeries } from "./trace.ts";

export interface TimeTrace {
  /** Key into the sample values. */
  key: string;
  label: string;
  unit: string;
  color: DataColor;
  /** Share of the plot's height; 1 unless given. 0: read by the cursor, not
   *  drawn. */
  weight?: number;
}

export interface TimeData extends TimeSeries {
  values: Record<string, number[]>;
  marks: { t: number; label: string }[];
  /** Samples whose extremes a pair of history rows holds. */
  samplesPerPair?: number;
}

/** The seconds to show: what the operator zoomed to, else the last
 *  `windowS` of the run, else (0) all of it. */
export function timeView(t: number[], windowS: number, zoom: Range | null): Range {
  if (zoom) return zoom;
  if (t.length === 0) return { min: 0, max: windowS > 0 ? windowS : 60 };
  const first = t[0]!;
  const last = t[t.length - 1]!;
  const min = windowS > 0 ? Math.max(first, last - windowS) : first;
  return { min, max: last > min ? last : min + 1 };
}

export function timePlot(data: TimeData, traces: TimeTrace[], view: Range, options: RangeOptions, frame: Frame): PlotFigure {
  const log = options.log ?? false;
  const columns = Math.max(1, Math.round(frame.width));
  // A quantity this run has no value of has no strip: an axis would be made
  // up for it. The first one stays, to say why it is empty, and before the
  // first sample every strip is shown. In a low window the first are kept.
  const hasValue = (trace: TimeTrace) => data.values[trace.key]?.some(Number.isFinite) ?? false;
  const sent = traces.filter((trace) => trace.weight !== 0 && (data.t.length === 0 || trace.key in data.values));
  const shown = sent
    .filter((trace, i) => i === 0 || data.t.length === 0 || hasValue(trace))
    .slice(0, panelsThatFit(frame));
  return layoutPlot({
    ...frame,
    x: { label: "t", scale: { ...view, log: false }, unit: "time" },
    panels: shown.map((trace) => {
      const runs = timeRuns(data, data.values[trace.key] ?? [], view, columns, log);
      const inView = extent(runs, "y", log, view) ?? extent(runs, "y", log);
      return {
        key: trace.key,
        label: log ? magnitudeLabel(trace.label, runs.some((run) => run.y.some((v) => v < 0))) : trace.label,
        unit: trace.unit,
        weight: trace.weight ?? 1,
        scale: autoRange(inView, options),
        curves: [{ label: trace.label, color: trace.color, runs }],
      };
    }),
    marks: data.marks.map((mark) => ({ at: mark.t, label: mark.label })),
    flags: flagSpans(data, view, columns),
  });
}

export interface TimeReading {
  /** The sample in words, time first. */
  text: string;
  /** Where to draw the cursor, and a dot per strip that has a value. */
  x: number;
  dots: { x: number; y: number }[];
}

/** The sample nearest a pixel: its own values, not the drawn line's, and
 *  all of them, drawn or not. */
export function readTimePlot(data: TimeData, traces: TimeTrace[], figure: PlotFigure, pixel: number): TimeReading | null {
  const { scale, from, to } = figure.x;
  const i = nearestInTime(data.t, unproject(pixel, scale, from, to));
  if (i < 0 || data.t[i]! < scale.min || data.t[i]! > scale.max) return null;
  const x = project(data.t[i]!, scale, from, to);
  const said = [clockTime(data.t[i]!)];
  const dots: TimeReading["dots"] = [];
  for (const trace of traces) {
    const value = data.values[trace.key]?.[i];
    if (value === undefined) continue;
    said.push(`${trace.label} ${Number.isNaN(value) ? "—" : formatEngineering(value, trace.unit, 6)}`);
    const panel = figure.panels.find((p) => p.key === trace.key);
    const y = panel ? project(value, panel.scale, panel.bottom, panel.top) : NaN;
    if (Number.isFinite(y)) dots.push({ x, y });
  }
  const flag = flagText(data.flags[i]!);
  if (flag) said.push(flag);
  // Older rows are extremes, and each column's own: V and I on one row were
  // not measured together.
  if (i < data.historyRows) said.push(`min/max of ${data.samplesPerPair} samples`);
  return { text: said.join("   "), x, dots };
}
