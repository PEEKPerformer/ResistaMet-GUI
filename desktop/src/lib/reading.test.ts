import { test } from "node:test";
import assert from "node:assert/strict";
import { flagText, isGapFlag, isOwnLimit, sampleFlag } from "./reading.ts";

test("only the operator's own limit is called compliance", () => {
  for (const flag of ["V_COMP", "I_COMP", "COMP"]) assert.match(flagText(flag), /compliance/);
  for (const flag of ["RANGE_COMP", "OVP", "OVERRANGE", "NO_STATUS", "STATE_MISMATCH"]) {
    assert.notEqual(flagText(flag), flag);
    assert.doesNotMatch(flagText(flag), /compliance/);
  }
});

test("the plane puts a reading on the operator's limit only when it was that one", () => {
  for (const flag of ["V_COMP", "I_COMP", "COMP"]) assert.ok(isOwnLimit(flag));
  for (const flag of ["RANGE_COMP", "OVP", "OVERRANGE", "STATE_MISMATCH", "NO_STATUS", "OK"]) assert.ok(!isOwnLimit(flag));
});

test("past the range there is a gap, and it says why", () => {
  // null is how a NaN arrives.
  assert.equal(sampleFlag([null, 1e-3], "OVERRANGE"), "OVERRANGE");
  assert.ok(isGapFlag("OVERRANGE"));
  assert.equal(sampleFlag([null, 1e-3], "OK"), "MISSING");
  assert.equal(sampleFlag([0.21, 1e-3], "RANGE_COMP"), "RANGE_COMP");
});
