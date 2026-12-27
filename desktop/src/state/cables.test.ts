import assert from "node:assert/strict";
import { test } from "node:test";
import { readCables, storedCables, withCable } from "./cables.ts";

test("the bench's cables are the same after a restart", () => {
  const bench = withCable(withCable({}, "forceHi", "red"), "senseLo", "blue");
  assert.deepEqual(readCables(storedCables(bench)), bench);
  assert.equal(bench.forceHi?.name, "red");
});

test("no colour is assumed for a lead nobody set", () => {
  assert.deepEqual(readCables(null), {});
  assert.deepEqual(Object.keys(withCable({}, "forceHi", "red")), ["forceHi"]);
});

test("a colour can be taken off again", () => {
  assert.deepEqual(withCable(withCable({}, "forceHi", "red"), "forceHi", null), {});
});

test("what cannot be read is not set, and the rest stands", () => {
  assert.deepEqual(readCables("not json"), {});
  assert.deepEqual(Object.keys(readCables('{"forceHi":"plaid","forceLo":"black","tip":"red"}')), ["forceLo"]);
});
