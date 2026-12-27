// From readings to the lines that are drawn: where a line breaks, what a
// pixel column keeps of the samples under it, and which sample is under the
// cursor. Everything here works in data units; nothing here knows a pixel's
// position, only how many columns there are.

import { isGapFlag } from "../reading.ts";
import type { Range } from "./axis.ts";

/** Points joined by a line. Two runs have a gap between them; a run of one
 *  point is a reading with a gap on both sides, and is drawn as a dot. */
export interface Run {
  x: number[];
  y: number[];
}

/** First index with t >= value. `t` rises. */
export function lowerBound(t: number[], value: number): number {
  let lo = 0;
  let hi = t.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (t[mid]! < value) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

/** The sample nearest a time, or -1 for an empty series. */
export function nearestInTime(t: number[], value: number): number {
  const after = lowerBound(t, value);
  if (after === 0) return t.length === 0 ? -1 : 0;
  if (after === t.length) return t.length - 1;
  return value - t[after - 1]! <= t[after]! - value ? after - 1 : after;
}

export interface TimeSeries {
  t: number[];
  flags: string[];
  /** Rows at the front that are a min/max envelope (lib/thinSeries.ts). A
   *  gap in there is only a flag: the rows beside it do have values. */
  historyRows: number;
}

/** One column of a time series over `view`, as runs.
 *
 *  A missing reading ends the run, whatever its neighbours are. Where there
 *  are more samples than columns, each column keeps its first, lowest,
 *  highest and last in the order they came, so a one-sample spike and a
 *  one-sample gap are both on the plot however many samples it covers.
 *
 *  The sample either side of the view is included, so a line runs to the
 *  edge of the plot rather than stopping at the last sample inside it. */
export function timeRuns(series: TimeSeries, values: number[], view: Range, columns: number, log = false): Run[] {
  const { t, flags, historyRows } = series;
  const from = Math.max(0, lowerBound(t, view.min) - 1);
  const to = Math.min(t.length, lowerBound(t, view.max) + 1);
  const runs: Run[] = [];
  let run: Run = { x: [], y: [] };
  const endRun = () => {
    if (run.x.length > 0) runs.push(run);
    run = { x: [], y: [] };
  };
  const usable = (v: number) => (log ? v !== 0 && !Number.isNaN(v) : !Number.isNaN(v));

  if (to - from <= 2 * columns) {
    for (let i = from; i < to; i++) {
      const v = values[i]!;
      const broken = i < historyRows && isGapFlag(flags[i]!);
      if (broken || !usable(v)) endRun();
      if (!usable(v)) continue;
      run.x.push(t[i]!);
      run.y.push(v);
      if (broken) endRun();
    }
    endRun();
    return runs;
  }

  const perUnit = columns / (view.max - view.min);
  let column = -Infinity;
  // Indices kept for the column being filled; -1 while it has no reading.
  let first = -1;
  let low = -1;
  let high = -1;
  let last = -1;
  let lowest = 0;
  let highest = 0;
  let gap = false; // a reading was missing after the column's first one
  const flush = () => {
    if (first >= 0) {
      let previous = -1;
      for (const i of [first, Math.min(low, high), Math.max(low, high), last]) {
        if (i === previous) continue;
        run.x.push(t[i]!);
        run.y.push(values[i]!);
        previous = i;
      }
    }
    if (gap) endRun();
    first = -1;
    gap = false;
  };
  for (let i = from; i < to; i++) {
    const at = Math.floor((t[i]! - view.min) * perUnit);
    if (at !== column) {
      flush();
      column = at;
    }
    const v = values[i]!;
    const broken = i < historyRows && isGapFlag(flags[i]!);
    if (broken || !usable(v)) {
      if (first < 0) endRun();
      else gap = true;
    }
    if (!usable(v)) continue;
    if (broken) gap = true;
    const drawn = log ? Math.abs(v) : v;
    if (first < 0) {
      first = low = high = i;
      lowest = highest = drawn;
    } else if (drawn < lowest) {
      low = i;
      lowest = drawn;
    } else if (drawn > highest) {
      high = i;
      highest = drawn;
    }
    last = i;
  }
  flush();
  endRun();
  return runs;
}

/** Runs through points in the order they were measured, every one of them.
 *  An I-V curve can turn back in either direction (compliance, negative
 *  differential resistance, hysteresis), so nothing here sorts or merges. */
export function measuredRuns(x: number[], y: number[], drawable: (x: number, y: number) => boolean): Run[] {
  const runs: Run[] = [];
  let run: Run = { x: [], y: [] };
  for (let i = 0; i <= x.length; i++) {
    if (i < x.length && drawable(x[i]!, y[i]!)) {
      run.x.push(x[i]!);
      run.y.push(y[i]!);
    } else if (run.x.length > 0) {
      runs.push(run);
      run = { x: [], y: [] };
    }
  }
  return runs;
}

/** Lowest and highest of the runs' values; of the magnitudes on a log axis.
 *  `within` leaves out points of a time series that are outside the view. */
export function extent(runs: Run[], axis: "x" | "y", log: boolean, within?: Range): Range | null {
  let min = Infinity;
  let max = -Infinity;
  for (const run of runs) {
    const values = run[axis];
    for (let i = 0; i < values.length; i++) {
      if (within && (run.x[i]! < within.min || run.x[i]! > within.max)) continue;
      const v = log ? Math.abs(values[i]!) : values[i]!;
      if (v < min) min = v;
      if (v > max) max = v;
    }
  }
  return min <= max ? { min, max } : null;
}

export interface FlagSpan {
  from: number;
  to: number;
  flag: string;
}

/** The stretches of the view with something to say about them, each from
 *  its first flagged sample to the next one that is not. Stretches closer
 *  than a column are drawn as one. */
export function flagSpans(series: TimeSeries, view: Range, columns: number): FlagSpan[] {
  const { t, flags } = series;
  const to = Math.min(t.length, lowerBound(t, view.max) + 1);
  const column = (view.max - view.min) / columns;
  const spans: FlagSpan[] = [];
  for (let i = Math.max(0, lowerBound(t, view.min) - 1); i < to; i++) {
    const flag = flags[i]!;
    if (flag === "OK") continue;
    const end = t[i + 1] ?? t[i]!;
    const open = spans[spans.length - 1];
    if (open && open.flag === flag && t[i]! - open.to <= column) open.to = end;
    else spans.push({ from: t[i]!, to: end, flag });
  }
  return spans;
}
