// The van der Pauw run on this view: the wirings as the backend lists them,
// the question it waits on, and the answers.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { WiringStep } from "../../instrument/circuit/vdpMoves";
import { askOf, type VdpAsk } from "../../lib/vdpAsk";
import { useSession } from "../../state/session";
import { NO_VDP_RUN, useVdp, type VdpState } from "../../state/vdp";
import type { Run } from "../shared/useRun";

/** They do not change while the backend is the same. */
let known: WiringStep[] | null = null;

export function useWiringSteps(): WiringStep[] | null {
  const api = useApi();
  const { backendReachable } = useSession();
  const [steps, setSteps] = useState(known);
  useEffect(() => {
    // Another view may have got them since this one was drawn without.
    setSteps(known);
    if (known !== null || backendReachable === false) return;
    let current = true;
    api.schema().then(
      ({ modes }) => {
        known = modes.vdp.wiring ?? null;
        if (current) setSteps(known);
      },
      (reason: unknown) => console.error("wirings:", reason),
    );
    return () => {
      current = false;
    };
  }, [api, backendReachable]);
  return steps;
}

export interface VdpRun {
  /** What has come of the run on screen; another run's is not shown. */
  vdp: VdpState;
  ask: VdpAsk | null;
  /** The question still takes an answer. For a moment after Keep or Retake it
   *  does not, and the next one is not there yet. */
  open: boolean;
  answer: (choice: string) => void;
}

export function useVdpRun(run: Run): VdpRun {
  const api = useApi();
  const { status } = useSession();
  const store = useVdp();
  const { waiting, send } = run.commands;
  // Between Start and run_started, and after a replay, the store can still
  // hold the run before.
  const same = status === null || status.run_id === null || store.runId === null || store.runId === status.run_id;
  const vdp = same ? store : NO_VDP_RUN;
  const pending = run.running && status?.pending_prompt ? askOf(status.pending_prompt) : null;
  const ask = pending ?? (run.running && vdp.measuring === null ? vdp.ask : null);
  return {
    vdp,
    ask,
    open: pending !== null && !waiting("answer"),
    answer: (choice) => {
      if (pending) void send("answer", () => api.answerPrompt(pending.promptId, choice));
    },
  };
}
