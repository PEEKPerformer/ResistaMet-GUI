import { test } from "node:test";
import assert from "node:assert/strict";
import { dialledIn } from "./dialledIn.ts";

const ALL = {
  Ada: {
    resistance: { values: { sampling_rate: 5, res_test_current: 1e-3 }, edited: ["sampling_rate"] },
    source_v: { values: { sampling_rate: 10 }, edited: [] },
    four_point: { values: { sampling_rate: 4 }, edited: ["sampling_rate"] },
  },
  Grace: { resistance: { values: { sampling_rate: 50 }, edited: ["sampling_rate"] } },
};

test("each screen with a value of its own is named with it, and only the operator's", () => {
  assert.deepEqual(dialledIn(ALL, "Ada", "sampling_rate", 10), [
    { mode: "resistance", value: 5 },
    { mode: "four_point", value: 4 },
  ]);
});

test("a screen that follows the profile, or agrees with it, is not named", () => {
  // It will show the new default by itself; or it already says the same.
  assert.deepEqual(dialledIn(ALL, "Ada", "sampling_rate", 5), [{ mode: "four_point", value: 4 }]);
  assert.deepEqual(dialledIn(ALL, "Ada", "res_test_current", 2e-3), []);
});
