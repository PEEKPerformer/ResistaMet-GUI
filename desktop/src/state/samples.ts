// The live sample buffers the plots draw from.
//
// Deliberately outside React. At 50 Hz a re-render per sample would spend the
// UI's whole budget on reconciliation; instead samples are appended to plain
// arrays here and the plot component pulls them on its own frame timer.
// Anything a panel needs at low rate — the latest reading, the count — is
// exposed through a small versioned snapshot that only React-visible changes
// bump.
//
// The arrays are bounded (lib/thinSeries.ts): the newest samples are kept as
// they came, and older ones are thinned to a min/max envelope, so a run of
// any length fits in the webview. The backend's file is the full record.

import { useEffect, useState, useSyncExternalStore } from "react";
import type { Event } from "../generated/events";
import { atMost } from "../lib/atMost.ts";
import { plottable, sampleFlag } from "../lib/reading.ts";
import { newThinning, thin, type Thinning } from "../lib/thinSeries.ts";

/** Who measured what, and when: what run_started announced. */
export interface RunOrigin {
  sample: string | null;
  operator: string | null;
  startedAt: Date | null;
}

export interface SampleSeries {
  /** Which mode produced these samples; a view for another mode shows none. */
  mode: string | null;
  runId: string | null;
  /** All null for a run whose start was not seen. */
  origin: RunOrigin;
  /** Elapsed seconds since run start, one per row: one per sample in the
   *  tail, fewer in the thinned history before it. */
  t: number[];
  /** Per-key value arrays, same length as t. NaN where there is no reading:
   *  missing, or the instrument's overflow. */
  values: Record<string, number[]>;
  /** Per row: "OK", the compliance word, or why there is no reading
   *  (lib/reading.ts). */
  flags: string[];
  marks: { t: number; label: string }[];
  /** Samples received, which the row count stops matching once thinned. */
  received: number;
  thinning: Thinning;
}

export interface LatestSample {
  mode: string | null;
  elapsedS: number;
  values: Record<string, unknown>;
  compliance: string;
  derived: Record<string, unknown> | null;
  count: number;
  /** When it came (ms). */
  receivedAt: number;
  /** The older part of the plot is a min/max envelope, not every sample. */
  thinned: boolean;
}

const UNKNOWN_ORIGIN: RunOrigin = { sample: null, operator: null, startedAt: null };

function emptySeries(mode: string | null, runId: string | null, origin = UNKNOWN_ORIGIN): SampleSeries {
  return { mode, runId, origin, t: [], values: {}, flags: [], marks: [], received: 0, thinning: newThinning() };
}

let series: SampleSeries = emptySeries(null, null);
let latest: LatestSample | null = null;
let version = 0;

const listeners = new Set<() => void>();

function notify(): void {
  version += 1;
  for (const listener of listeners) listener();
}

/** Plots read this directly; it is mutated in place between renders. */
export function getSeries(): SampleSeries {
  return series;
}

/** Where a run's results came from, for the picture made of them. */
export function originOf(runId: string | null): RunOrigin {
  return runId !== null && series.runId === runId ? series.origin : UNKNOWN_ORIGIN;
}

export function getLatest(): LatestSample | null {
  return latest;
}

export function resetSamples(mode: string | null = null, runId: string | null = null, origin?: RunOrigin): void {
  series = emptySeries(mode, runId, origin);
  latest = null;
  notify();
}

/** The columns the instrument itself answers with. Without one of them the
 *  sample is a gap; without anything else (an uncertainty, an auxiliary
 *  channel, a source's V/I at no current) it is still a sample. */
const measuredIn = (mode: string | null): string[] => (mode === "resistance" ? ["voltage", "current", "resistance"] : ["voltage", "current"]);

export function applySample(event: Event<"sample">): void {
  const { payload } = event;
  const n = series.t.length;
  const compliance = payload.compliance ?? "OK";
  const received = payload.values ?? {};
  const flag = sampleFlag(measuredIn(series.mode).filter((key) => key in received).map((key) => received[key]), compliance);
  series.t.push(payload.elapsed_s);
  series.flags.push(flag);
  // An overflow must not reach the readout as a number either.
  const values: Record<string, unknown> = Object.fromEntries(
    Object.entries(received).map(([key, raw]) => [key, typeof raw === "number" ? plottable(raw) : raw]),
  );
  // Derived 4PP quantities join the columns under a derived_ prefix so the
  // plot can treat them like any other trace. In compliance they are worked
  // out from the limit, not the sample: the readout says so, a trace cannot.
  if (payload.derived) {
    for (const [key, raw] of Object.entries(payload.derived)) {
      if (typeof raw === "number") values[`derived_${key}`] = flag === "OK" ? plottable(raw) : NaN;
    }
  }
  for (const [key, raw] of Object.entries(values)) {
    const value = plottable(raw);
    let column = series.values[key];
    if (!column) {
      // A key that appears late (aux fault text becoming numeric, say) gets
      // NaN for the samples before it so every column stays aligned with t.
      column = new Array<number>(n).fill(NaN);
      series.values[key] = column;
    }
    column.push(value);
  }
  for (const [key, column] of Object.entries(series.values)) {
    if (!(key in values)) column.push(NaN);
  }
  if (payload.event_marker) {
    series.marks.push({ t: payload.elapsed_s, label: payload.event_marker });
  }
  series.received += 1;
  series.thinning = thin(series, series.thinning);
  latest = {
    mode: series.mode,
    elapsedS: payload.elapsed_s,
    values,
    compliance,
    derived: (payload.derived as Record<string, unknown> | null | undefined) ?? null,
    count: series.received,
    receivedAt: Date.now(),
    thinned: series.thinning.level > 0,
  };
  // Panels showing the readout are throttled by their own timers; this
  // notification is cheap (a counter bump) and lets them know there is news.
  notify();
}

/** Low-rate view for readouts: re-renders when a sample arrives, at most as
 *  often as React schedules. Components that must not render at 50 Hz should
 *  sample this on a timer instead. */
export function useLatestSample(): LatestSample | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => latest,
    () => latest,
  );
}

/** Digits that change faster than this cannot be read. */
const READABLE_MS = 250;

/** The latest sample, renewed at a rate a person can read. The first of a run
 *  is shown at once, and so is there being none; the last is not missed. */
export function useReadableSample(): LatestSample | null {
  const [shown, setShown] = useState(getLatest);
  useEffect(() => {
    const look = atMost(READABLE_MS, () => setShown(latest));
    const onNews = () => (latest === null || latest.count === 1 ? look.now() : look.call());
    listeners.add(onNews);
    look.now();
    return () => {
      listeners.delete(onNews);
      look.stop();
    };
  }, []);
  return shown;
}

export function getSamplesVersion(): number {
  return version;
}
