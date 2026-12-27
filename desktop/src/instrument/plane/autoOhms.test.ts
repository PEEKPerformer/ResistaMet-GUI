import assert from "node:assert/strict";
import { test } from "node:test";
import { autoOhms } from "./autoOhms.ts";

// 2400 Series User's Manual, table 4-1; the 10 mA for 100 ohm and the 10 uA
// for 1 Mohm were also read from a 2420 (docs/sim_fidelity.md).
test("the current goes by the range the sample falls in", () => {
  const { currentFor } = autoOhms(3.15);
  assert.deepEqual([1.5, 10, 100, 1e3, 1.05e6].map(currentFor), [1, 0.1, 0.01, 1e-3, 10e-6]);
  assert.equal(currentFor(1e9), null);
});

test("a 1 A model starts at 20 ohm and goes on to 200 Mohm", () => {
  const { currentFor } = autoOhms(1.05);
  assert.deepEqual([1.5, 1.05e6, 1e8].map(currentFor), [0.1, 1e-6, 100e-9]);
});

test("a range holds up to 105 % of its full scale", () => {
  const { currentFor } = autoOhms(1.05);
  assert.deepEqual([20.9, 21.1].map(currentFor), [0.1, 0.01]);
});
