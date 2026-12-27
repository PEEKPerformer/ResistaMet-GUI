import assert from "node:assert/strict";
import { test } from "node:test";
import type { AnyEvent } from "../generated/events";
import { inForce, leadsOn, NO_VDP_RUN, vdpAfter, type VdpState } from "./vdp.ts";

let seq = 0;
const event = (type: string, payload: object, run_id = "run-2") => ({ type, payload, run_id, seq: ++seq, t: seq }) as unknown as AnyEvent;
const asks = (n: number, index: number, options = ["proceed", "abort"]) =>
  event("prompt", { prompt_id: `p${n}`, kind: "vdp_geometry", options, requires_human: true, detail: { index, problem: "" } });
const answered = (n: number, choice: string | null) => event("prompt_resolved", { prompt_id: `p${n}`, choice });
const read = (index: number, ohm: number, run?: string) => event("vdp_geometry_complete", { index, resistance_ohm: ohm }, run);
const after = (...events: AnyEvent[]): VdpState => events.reduce(vdpAfter, { ...NO_VDP_RUN, runId: "run-2" });

const TWO = [asks(1, 0), answered(1, "proceed"), read(0, 12.4), asks(2, 1), answered(2, "proceed"), read(1, 17.3)];

test("the leads are where the last reading was taken when the next is asked for", () => {
  assert.equal(leadsOn(after(asks(1, 0))), null);
  assert.equal(leadsOn(after(...TWO, asks(3, 2))), 1);
});

test("nobody can say where the leads are once another wiring was asked for instead", () => {
  // Asked for wiring 3, the person may have moved the leads before pressing Retake.
  assert.equal(leadsOn(after(...TWO, asks(3, 2), answered(3, "retake_1"), asks(4, 0))), null);
  // Kept as it was, the run goes back to wiring 3; the leads are no better known.
  assert.equal(leadsOn(after(...TWO, asks(3, 2), answered(3, "retake_1"), asks(4, 0), answered(4, "keep"), asks(5, 2))), null);
  // Measured, they are on it.
  assert.equal(leadsOn(after(...TWO, asks(3, 2), answered(3, "retake_1"), asks(4, 0), answered(4, "proceed"), read(0, 12.5), asks(5, 2))), 0);
});

test("a wiring is being measured from the answer to its reading, and only after proceed", () => {
  assert.equal(after(...TWO, asks(3, 2)).measuring, null);
  assert.equal(after(...TWO, asks(3, 2), answered(3, "proceed")).measuring, 2);
  assert.equal(after(...TWO, asks(3, 2), answered(3, "retake_1")).measuring, null);
  assert.equal(after(...TWO, asks(3, 2), answered(3, "proceed"), read(2, 12.4)).measuring, null);
  // Stopped while it was being read.
  assert.equal(after(asks(1, 0), answered(1, "proceed"), event("run_ended", { reason: "user_stop" })).measuring, null);
});

test("the last reading of a wiring is the one that counts, and the others are kept", () => {
  const { readings } = after(...TWO, read(0, 12.9));
  assert.deepEqual(inForce(readings).map((r) => r?.resistance_ohm ?? null), [12.9, 17.3, null, null]);
  assert.equal(readings.length, 3);
});

test("another run's events change nothing", () => {
  const state = after(...TWO);
  assert.equal(vdpAfter(state, read(2, 99, "run-1")), state);
  assert.equal(vdpAfter(state, event("vdp_result", { sheet_resistance: 1 }, "run-1")), state);
});
