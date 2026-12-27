// The I-V sweep on screen: its legs as the instrument returns them, what the
// backend made of them, and the clock of a sweep that is going. Small and
// low-rate, so a plain React-visible store.
//
// Today a leg arrives whole, in one `sweep_segment`. A sweep that is stepped
// from here would send its points as they come: they would grow the last of
// `legs`, and everything that draws one already draws a part of one.

import type { AnyEvent, SweepResultPayload } from "../generated/events";
import type { Leg } from "../instrument/plane/ivGeometry";
import { newStore, useStore } from "./store.ts";

interface Sweep {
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

const sweep = newStore(nothing(null));
export const getSweep = sweep.get;
export const useSweep = () => useStore(sweep);
export const resetSweep = (runId: string | null): void => sweep.set(nothing(runId));

/** Any event; what is not about a sweep changes nothing. */
export function applySweep(event: AnyEvent): void {
  // A replayed event of an earlier run must not join this run's curve.
  const { runId } = sweep.get();
  if (runId !== null && event.run_id && event.run_id !== runId) return;
  const now: Sweep = { ...sweep.get(), runId: event.run_id ?? null };
  switch (event.type) {
    case "sweep_segment": {
      const { direction = "forward", voltages = [], currents = [], compliance = [] } = event.payload;
      return sweep.set({ ...now, legs: [...now.legs, { direction, voltages, currents, compliance }] });
    }
    case "sweep_result":
      return sweep.set({ ...now, result: event.payload });
    case "log":
      if (event.payload.code === "sweep_started") sweep.set({ ...now, startedAt: event.t });
      if (event.payload.code === "sweep_reverse") sweep.set({ ...now, backAt: event.t });
  }
}
