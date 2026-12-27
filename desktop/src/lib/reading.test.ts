import { test } from "node:test";
import assert from "node:assert/strict";
import { flagText, isGapFlag, isLimitFlag, sampleFlag } from "./reading.ts";

test("only the operator's own limit is called compliance", () => {
  for (const flag of ["V_COMP", "I_COMP", "COMP"]) assert.match(flagText(flag), /compliance/);
  for (const flag of ["RANGE_COMP", "OVP", "OVERRANGE", "NO_STATUS", "STATE_MISMATCH"]) {
    assert.notEqual(flagText(flag), flag);
    assert.doesNotMatch(flagText(flag), /compliance/);
  }
});

test("a reading in the wrong state, or of an unknown one, is not a reading at a limit", () => {
  assert.ok(isLimitFlag("RANGE_COMP") && isLimitFlag("V_COMP"));
  assert.ok(!isLimitFlag("STATE_MISMATCH") && !isLimitFlag("NO_STATUS") && !isLimitFlag("OK"));
});

test("past the range there is a gap, and it says why", () => {
  // null is how a NaN arrives.
  assert.equal(sampleFlag([null, 1e-3], "OVERRANGE"), "OVERRANGE");
  assert.ok(isGapFlag("OVERRANGE"));
  assert.equal(sampleFlag([null, 1e-3], "OK"), "MISSING");
  assert.equal(sampleFlag([0.21, 1e-3], "RANGE_COMP"), "RANGE_COMP");
});
