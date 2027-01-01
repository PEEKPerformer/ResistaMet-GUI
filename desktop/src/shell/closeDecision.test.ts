import { test } from "node:test";
import assert from "node:assert/strict";
import { decideClose, heldOn } from "./closeDecision.ts";
import type { SessionStatus } from "../generated/session.ts";

function status(state: SessionStatus["state"], mode: SessionStatus["mode"] = null): SessionStatus {
  return { instrument: null, instrument_state: null, last_seq: 0, mode, path: null, pending_prompt: null, run_id: null, started_by: null, state, test: null, simulated: false, practice: false };
}

test("an idle session closes without asking", () => {
  assert.deepEqual(decideClose(status("idle")), { kind: "close" });
  // The mode of the last run lingers on an idle session; it is still idle.
  assert.deepEqual(decideClose(status("idle", "sweep")), { kind: "close" });
  // The window's own question when it opens is no run to be stopped.
  assert.deepEqual(decideClose(status("identifying", "sweep")), { kind: "close" });
  // The mode is that of the run before it.
  assert.deepEqual(decideClose(status("self_testing", "sweep")), { kind: "ask-self-test" });
});

test("every state that holds the instrument asks, naming the mode", () => {
  for (const state of ["nulling", "running", "paused", "awaiting_prompt", "stopping"] as const) {
    assert.deepEqual(decideClose(status(state, "four_point")), { kind: "ask", mode: "four_point" });
  }
});

test("a backend that did not answer is not taken for an idle one", () => {
  assert.deepEqual(decideClose(null), { kind: "ask-unknown" });
});

test("the question says what holds the output on for as long as it does", () => {
  const now = 1_798_000_000_000;
  const said = (mode: SessionStatus["mode"], seconds: number | null) =>
    heldOn({ ...status("running", mode), reading_ends_at: seconds === null ? null : now / 1000 + seconds }, now);
  assert.equal(said("sweep", 56), "This leg cannot be interrupted: the output stays on until it ends, in about 56\u00a0s. The app closes when it is off.");
  // The instrument takes longer than the timing model thought.
  assert.equal(said("sweep", -12), "This leg cannot be interrupted: the output stays on until it ends, any moment now. The app closes when it is off.");
  assert.match(said("source_v", 20)!, /^This reading cannot be interrupted/);
  assert.equal(said("sweep", null), null);
  assert.equal(heldOn(null, now), null);
});
