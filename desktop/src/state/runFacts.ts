// What a run has said of itself beside its samples: the statistics so far,
// what the instrument reports it is doing, and the sensor logged with it.
//
// Each belongs to one run. A reader names the run it shows and gets nothing
// of another.

import { useSyncExternalStore } from "react";
import type { AnyEvent, AskedState, InstrumentStatePayload, ReportedState, StatisticsPayload, TestResultPayload } from "../generated/events";

export interface AuxChannel {
  /** Its column in the samples. */
  column: string;
  label: string;
  unit: string;
}

export interface RunFacts {
  runId: string | null;
  statistics: StatisticsPayload | null;
  /** What the run asks of the instrument, from its first reading on. */
  asked: AskedState | null;
  /** What the instrument last said of itself; null while it has not, and once
   *  it could not be read. */
  report: ReportedState | null;
  /** Why there is no report: this model's is not known to the app, or the
   *  last one could not be read. */
  unverified: InstrumentStatePayload["unverified_because"];
  aux: AuxChannel[];
  /** What its test comes to: so far while it goes, then as in the file. */
  testResult: TestResultPayload | null;
}

const NOTHING: RunFacts = { runId: null, statistics: null, asked: null, report: null, unverified: null, aux: [], testResult: null };

let facts = NOTHING;
const listeners = new Set<() => void>();

const stateOf = ({ asked, reported = null, unverified_because: unverified = null }: InstrumentStatePayload): Pick<RunFacts, "asked" | "report" | "unverified"> => ({
  asked,
  report: reported,
  unverified,
});

function told(event: AnyEvent): Partial<RunFacts> | null {
  // Run ids start again with the backend: this one has said nothing yet.
  if (event.type === "run_started") return { ...NOTHING, runId: event.run_id ?? null };
  if (event.type === "instrument_state") return stateOf(event.payload);
  if (event.type === "statistics") return { statistics: event.payload };
  if (event.type === "test_result") return { testResult: event.payload };
  if (event.type === "aux_connected") {
    const channels = (event.payload.channels ?? []) as { key: string; label: string; unit: string }[];
    return { aux: channels.map(({ key, label, unit }) => ({ column: `aux_${key}`, label, unit })) };
  }
  return null;
}

export function applyRunFacts(event: AnyEvent): void {
  const news = told(event);
  if (news !== null) take(event.run_id ?? null, news);
}

function take(runId: string | null, news: Partial<RunFacts>): void {
  facts = { ...(facts.runId === runId ? facts : { ...NOTHING, runId }), ...news };
  for (const listener of listeners) listener();
}

/** The status has the run's newest state too, for a window that came too late
 *  for the event. It only fills a gap: the stream is ahead of any status that
 *  was on its way. */
export function applyStatusState(runId: string | null, state: InstrumentStatePayload | null): void {
  if (runId === null || state === null) return;
  if (getRunFacts(runId).asked === null) take(runId, stateOf(state));
}

export function getRunFacts(runId: string | null): RunFacts {
  return runId !== null && facts.runId === runId ? facts : NOTHING;
}

export function useRunFacts(runId: string | null): RunFacts {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => getRunFacts(runId),
  );
}
