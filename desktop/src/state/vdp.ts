// The van der Pauw run as it unfolds: what each wiring read, which one is
// asked for or being measured, and the F76 result. All of it comes from the
// run's events, so a window that was reloaded has it again from their history.

import { useSyncExternalStore } from "react";
import type { AnyEvent, VdpGeometryCompletePayload, VdpResultPayload } from "../generated/events";
import { askOf, type VdpAsk } from "../lib/vdpAsk.ts";

export type VdpReading = VdpGeometryCompletePayload;

export interface VdpState {
  runId: string | null;
  /** Every reading, in the order of the file's rows. */
  readings: readonly VdpReading[];
  /** The question asked last, until its wiring has been measured. */
  ask: VdpAsk | null;
  /** How many wirings have been asked for since the last reading. */
  asked: number;
  /** The wiring being measured. */
  measuring: number | null;
  result: VdpResultPayload | null;
}

export const NO_VDP_RUN: VdpState = { runId: null, readings: [], ask: null, asked: 0, measuring: null, result: null };

/** Events belong to the run that run_started announced. A replay after a
 *  reconnect can carry the previous run's readings and result; those must
 *  not land on top of the run in progress. (Bench: an aborted run showed the
 *  previous run's complete result badged Done.) */
export function vdpAfter(state: VdpState, event: AnyEvent): VdpState {
  const runId = event.run_id ?? null;
  if (state.runId !== null && runId !== null && runId !== state.runId) return state;
  const on = { ...state, runId: runId ?? state.runId };
  switch (event.type) {
    case "prompt": {
      const ask = askOf(event.payload);
      return ask === null ? state : { ...on, ask, asked: state.asked + 1, measuring: null };
    }
    case "prompt_resolved":
      if (state.ask === null || event.payload.prompt_id !== state.ask.promptId || event.payload.choice !== "proceed") return state;
      return { ...on, measuring: state.ask.index };
    case "vdp_geometry_complete":
      return { ...on, readings: [...state.readings, event.payload], ask: null, asked: 0, measuring: null };
    case "vdp_result":
      return { ...on, result: event.payload };
    case "run_ended":
      return { ...on, ask: null, measuring: null };
    default:
      return state;
  }
}

/** The reading that counts at each wiring: its last one. */
export function inForce(readings: readonly VdpReading[], wirings = 4): (VdpReading | null)[] {
  return Array.from({ length: wirings }, (_, index) => readings.filter((reading) => reading.index === index).at(-1) ?? null);
}

/** The wiring the leads are on; null when nobody can say. They are where the
 *  last reading was taken until the next wiring is asked for. Once a person
 *  has been sent to another one instead, they may be on either. */
export function leadsOn({ readings, asked }: Pick<VdpState, "readings" | "asked">): number | null {
  return asked > 1 ? null : (readings.at(-1)?.index ?? null);
}

let state = NO_VDP_RUN;
const listeners = new Set<() => void>();

function publish(next: VdpState): void {
  if (next === state) return;
  state = next;
  for (const listener of listeners) listener();
}

export const getVdp = (): VdpState => state;

export function useVdp(): VdpState {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    getVdp,
    getVdp,
  );
}

export const resetVdp = (runId: string | null): void => publish({ ...NO_VDP_RUN, runId });
export const applyVdp = (event: AnyEvent): void => publish(vdpAfter(state, event));
