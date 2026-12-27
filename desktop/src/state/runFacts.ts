// What a run has said of itself beside its samples: the statistics so far,
// what the instrument reports it is doing, and the sensor logged with it.
//
// Each belongs to one run. A reader names the run it shows and gets nothing
// of another.

import { useSyncExternalStore } from "react";
import type { AnyEvent, StatisticsPayload } from "../generated/events";
import type { InstrumentReport } from "../lib/continuous/reported.ts";

export interface AuxChannel {
  /** Its column in the samples. */
  column: string;
  label: string;
  unit: string;
}

export interface RunFacts {
  runId: string | null;
  statistics: StatisticsPayload | null;
  report: InstrumentReport | null;
  aux: AuxChannel[];
}

const NOTHING: RunFacts = { runId: null, statistics: null, report: null, aux: [] };

let facts = NOTHING;
const listeners = new Set<() => void>();

function told(event: AnyEvent): Partial<RunFacts> | null {
  // Sent by a backend that checks the status word; not among its types yet.
  if ((event.type as string) === "instrument_state") {
    return { report: (event.payload as { reported?: InstrumentReport | null }).reported ?? null };
  }
  if (event.type === "statistics") return { statistics: event.payload };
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
