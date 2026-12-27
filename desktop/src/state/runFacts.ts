// What a run has said of itself beside its samples: the statistics so far,
// what the instrument reports it is doing, and the sensor logged with it.
//
// Each belongs to one run. A reader names the run it shows and gets nothing
// of another.

import { useSyncExternalStore } from "react";
import type { AnyEvent, ReportedState, StatisticsPayload, TestResultPayload } from "../generated/events";

export interface AuxChannel {
  /** Its column in the samples. */
  column: string;
  label: string;
  unit: string;
}

export interface RunFacts {
  runId: string | null;
  statistics: StatisticsPayload | null;
  report: ReportedState | null;
  aux: AuxChannel[];
  /** What its test comes to: so far while it goes, then as in the file. */
  testResult: TestResultPayload | null;
}

const NOTHING: RunFacts = { runId: null, statistics: null, report: null, aux: [], testResult: null };

let facts = NOTHING;
const listeners = new Set<() => void>();

function told(event: AnyEvent): Partial<RunFacts> | null {
  if (event.type === "instrument_state") return { report: event.payload.reported ?? null };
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
  if (news === null) return;
  const runId = event.run_id ?? null;
  facts = { ...(facts.runId === runId ? facts : { ...NOTHING, runId }), ...news };
  for (const listener of listeners) listener();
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
