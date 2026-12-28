import { test } from "node:test";
import assert from "node:assert/strict";
import { canSelect, outputAt, terminalsOf } from "./terminals.ts";

test("a side that is not in sight, or not the last one, is named before Start", () => {
  assert.equal(outputAt("rear", undefined), "Output at the rear terminals.");
  assert.equal(outputAt("rear", "rear"), "Output at the rear terminals.");
  assert.equal(outputAt("front", "rear"), "Output at the front terminals.");
  assert.equal(outputAt("front", "front"), null);
  // Not chosen: the key on the instrument decides, and nothing is known of it.
  assert.equal(outputAt(undefined, "rear"), null);
});

test("a profile from before this has no side for any mode", () => {
  assert.deepEqual(terminalsOf({ nplc: 1 }), {});
  assert.deepEqual(terminalsOf(null), {});
});

test("a model that is left as it is has no side to choose", () => {
  assert.equal(canSelect({ model: "2420" }), true);
  assert.equal(canSelect(null), true);
  assert.equal(canSelect({ model: "2450" }), false);
  assert.equal(canSelect({ model: null }), false);
});
