import { test } from "node:test";
import assert from "node:assert/strict";
import type { AnyEvent, InstrumentStatePayload, ReportedState } from "../generated/events.ts";
import { applyRunFacts, applyStatusState, getRunFacts } from "./runFacts.ts";

const FOUR: ReportedState = { sense: "4-wire", source: "current", measure: ["voltage"], filter: true, terminals: "front" };
const ASKED: InstrumentStatePayload["asked"] = { sense: "4-wire", source: "current", measure: "voltage" };
const said = (runId: string, payload: Partial<InstrumentStatePayload>): AnyEvent =>
  ({ type: "instrument_state", seq: 5, t: 0, run_id: runId, v: 1, payload: { asked: ASKED, ...payload } }) as unknown as AnyEvent;

test("a window that missed the event has the run's state from the status", () => {
  applyStatusState("run-1", { asked: ASKED, reported: FOUR });
  assert.equal(getRunFacts("run-1").report?.sense, "4-wire");
  // Of that run and no other, and nothing for a run that has not said.
  assert.equal(getRunFacts("run-2").report, null);
  applyStatusState("run-2", null);
  assert.equal(getRunFacts("run-2").report, null);
});

test("a status that was on its way does not take back what the stream has said since", () => {
  applyRunFacts(said("run-3", { reported: { ...FOUR, sense: "2-wire" } }));
  applyStatusState("run-3", { asked: ASKED, reported: FOUR });
  assert.equal(getRunFacts("run-3").report?.sense, "2-wire");
});

test("why there is no report is kept, and gone once there is one", () => {
  applyRunFacts(said("run-4", { reported: null, unverified_because: "unreadable" }));
  assert.deepEqual([getRunFacts("run-4").report, getRunFacts("run-4").unverified], [null, "unreadable"]);
  applyRunFacts(said("run-4", { reported: FOUR }));
  assert.equal(getRunFacts("run-4").unverified, null);
});

test("a new run has reported nothing, even under the id of an earlier one", () => {
  // Run ids start again with the backend.
  applyRunFacts(said("run-1", { reported: FOUR }));
  applyRunFacts({ type: "run_started", seq: 1, t: 9, run_id: "run-1", v: 1, payload: {} } as unknown as AnyEvent);
  assert.deepEqual([getRunFacts("run-1").report, getRunFacts("run-1").asked], [null, null]);
});
