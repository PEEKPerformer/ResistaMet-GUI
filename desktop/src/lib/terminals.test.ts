import { test } from "node:test";
import assert from "node:assert/strict";
import { canSelect, outputAt, sideOf, sideShown, terminalsOf } from "./terminals.ts";

test("a side that is not in sight, or not the last one, is named before Start", () => {
  assert.equal(outputAt("rear", undefined), "Output at the rear terminals.");
  assert.equal(outputAt("rear", "rear"), "Output at the rear terminals.");
  assert.equal(outputAt("front", "rear"), "Output at the front terminals.");
  assert.equal(outputAt("front", "front"), null);
  // Not chosen: the key on the instrument decides, whatever it was the last time.
  assert.match(outputAt(undefined, "rear")!, /FRONT\/REAR key/);
});

test("once a side is chosen for one mode the others are at the front", () => {
  assert.equal(sideOf({}, "resistance"), undefined);
  assert.equal(sideOf({ four_point: "rear" }, "four_point"), "rear");
  assert.equal(sideOf({ four_point: "rear" }, "resistance"), "front");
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

test("the side that was pressed is shown until the profile has been read with it", () => {
  const front = { terminals: { sweep: "front" } };
  const pressed = { side: "rear" } as const;
  // Being stored: Front has to be there to be pressed again.
  assert.equal(sideShown(pressed, front, "sweep"), "rear");
  assert.equal(sideShown({ ...pressed, storedOver: front }, front, "sweep"), "rear");
  // Read since, and another window had the last word.
  assert.equal(sideShown({ ...pressed, storedOver: front }, { ...front }, "sweep"), "front");
  // Not stored.
  assert.equal(sideShown(null, front, "sweep"), "front");
});
