// The I-V sweep on screen: its legs as the instrument returns them, what the
// backend made of them, and the clock of a sweep that is going. Small and
// low-rate, so a plain React-visible store.
//
// Today a leg arrives whole, in one `sweep_segment`. A sweep that is stepped
// from here would send its points as they come: they would grow the last of
// `legs`, and everything that draws one already draws a part of one.

import { useSyncExternalStore } from "react";
import type { AnyEvent, SweepResultPayload } from "../generated/events";
import type { Leg } from "../instrument/plane/ivGeometry";

export interface Sweep {
  runId: string | null;
  legs: readonly Leg[];
  /** The backend's figures; null until the run has ended, and for one that
   *  measured nothing. */
  result: SweepResultPayload | null;
  /** When the instrument was told to start each leg, Unix seconds. */
  startedAt: number | null;
  backAt: number | null;
}

const nothing = (runId: string | null): Sweep => ({ runId, legs: [], result: null, startedAt: null, backAt: null });

let sweep: Sweep = nothing(null);
const listeners = new Set<() => void>();

function publish(next: Sweep): void {
  sweep = next;
  for (const listener of listeners) listener();
}

export function getSweep(): Sweep {
  return sweep;
}

export function useSweep(): Sweep {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getSweep,
    getSweep,
  );
}

export function resetSweep(runId: string | null): void {
  publish(nothing(runId));
}

/** Any event; what is not about a sweep changes nothing. */
export function applySweep(event: AnyEvent): void {
  // A replayed event of an earlier run must not join this run's curve.
  if (sweep.runId !== null && event.run_id && event.run_id !== sweep.runId) return;
  const now: Sweep = { ...sweep, runId: event.run_id ?? null };
  switch (event.type) {
    case "sweep_segment": {
      const { direction = "forward", voltages = [], currents = [], compliance = [] } = event.payload;
      return publish({ ...now, legs: [...sweep.legs, { direction, voltages, currents, compliance }] });
    }
    case "sweep_result":
      return publish({ ...now, result: event.payload });
    case "log":
      if (event.payload.code === "sweep_started") publish({ ...now, startedAt: event.t });
      if (event.payload.code === "sweep_reverse") publish({ ...now, backAt: event.t });
  }
}
