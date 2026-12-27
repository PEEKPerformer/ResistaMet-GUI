import { test } from "node:test";
import assert from "node:assert/strict";
import { runFailure, type EndedRun } from "./runFailure.ts";

const ended = (over: Partial<EndedRun>): EndedRun => ({
  reason: "read_error", ok: false, path: "measurement_data/ada/17_film_3.csv", samples: 412, error: null, diagnosis: null, outputOff: true, ...over,
});

test("a run that ended as it should, or as somebody chose, is no failure", () => {
  for (const reason of ["completed", "target_samples", "duration", "user_stop"]) assert.equal(runFailure(ended({ reason, ok: true })), null);
  for (const reason of ["aborted", "cancelled"]) assert.equal(runFailure(ended({ reason })), null);
});

test("a diagnosis is the title and the next step, with what else is on the bus", () => {
  const diagnosis = { code: "no_answer", title: "No answer at GPIB0::24::INSTR", next_step: "Check that it is on.", on_bus: ["GPIB0::22::INSTR"] } as const;
  const failure = runFailure(ended({ reason: "connect_failed", path: null, samples: 0, error: "one long line", diagnosis: { ...diagnosis, on_bus: [...diagnosis.on_bus] }, outputOff: false }))!;
  assert.equal(failure.what, "No answer at GPIB0::24::INSTR");
  assert.equal(failure.check, "Check that it is on. On the bus: GPIB0::22::INSTR.");
  // Nothing answered, so nobody can say that the output is off.
  assert.equal(failure.kept, "Nothing was measured, and no file was made.");
});

test("what is kept is counted, and an incomplete file is not called complete", () => {
  assert.match(runFailure(ended({ samples: 1260 }))!.kept, /^Output is off\. 1.260 rows are in 17_film_3\.csv\.$/);
  assert.equal(runFailure(ended({ samples: 1 }))!.kept, "Output is off. 1 row is in 17_film_3.csv.");
  assert.equal(runFailure(ended({ samples: 0 }))!.kept, "Output is off. 17_film_3.csv has no rows.");
  assert.doesNotMatch(runFailure(ended({ reason: "write_error" }))!.kept, /412/);
});

test("a mismatch that cut the run short is said in the backend's words and offers the start that sets it right", () => {
  const error = "Stopped: the instrument reports 2-wire. This run asked for 4-wire. Lead and contact resistance is in the number.";
  const failure = runFailure(ended({ reason: "state_mismatch", error }))!;
  assert.equal(failure.what, "Stopped: the instrument reports 2-wire");
  assert.equal(failure.check, "This run asked for 4-wire. Lead and contact resistance is in the number.");
  assert.equal(failure.again, true);
  assert.equal(runFailure(ended({}))!.again, false);
});

test("a report that is not confirmed is called that, and starting again is not offered as the cure", () => {
  const doubt = "Not confirmed: the instrument reports 2-wire. This run asked for 4-wire. If it is right, lead resistance is in the number. First at row 1 (6 of 6 readings).";
  const mismatch = runFailure(ended({ reason: "state_mismatch", error: doubt }))!;
  assert.equal(mismatch.what, "Not confirmed: the instrument reports 2-wire");
  assert.equal(mismatch.again, false);
  const unread = runFailure(ended({ reason: "state_unverified", error: "The state of the instrument was not verified: none of its 6 status words could be read. The V and I of the rows are kept as read." }))!;
  assert.equal(unread.what, "The state of the instrument was not verified: none of its 6 status words could be read");
  assert.equal(unread.check, "The V and I of the rows are kept as read.");
});

test("a reason nobody here has heard of is still said in words", () => {
  assert.equal(runFailure(ended({ reason: "lamp_burnt_out" }))!.what, "The run ended: lamp burnt out");
});
