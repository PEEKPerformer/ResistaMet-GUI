import { test } from "node:test";
import assert from "node:assert/strict";
import type { Event } from "../generated/events.ts";
import { getSeries, resetSamples } from "./samples.ts";
import { operatorChanged } from "./shownRun.ts";
import { applySweepSegment, getSweep, resetSweep } from "./sweep.ts";
import { applyVdpResult, getVdp, resetVdp } from "./vdp.ts";

/** Ana's sweep and van der Pauw result, as the end of her runs left them. */
function anasRuns(): void {
  resetSamples("sweep", "run-1");
  resetSweep("run-1");
  resetVdp("run-1");
  applySweepSegment({ type: "sweep_segment", run_id: "run-1", payload: { voltages: [0, 1], currents: [0, 0.01], compliance: ["OK", "OK"] } } as unknown as Event<"sweep_segment">);
  applyVdpResult({ type: "vdp_result", run_id: "run-1", payload: { sheet_resistance: 45 } } as unknown as Event<"vdp_result">);
}

const shown = () => [getSeries().runId, getSweep().segments.length, getVdp().result !== null];

test("another operator does not see the last one's curves", () => {
  anasRuns();
  operatorChanged("Ana", "Ben", "idle");
  assert.deepEqual(shown(), [null, 0, false]);
});

test("a run that is going stays on screen, and so does one's own", () => {
  anasRuns();
  operatorChanged("Ana", "Ben", "running");
  operatorChanged("Ana", "Ana", "idle");
  operatorChanged(null, "Ana", "idle"); // the window has just learnt who it is
  assert.deepEqual(shown(), ["run-1", 1, true]);
});
