import { test } from "node:test";
import assert from "node:assert/strict";
import { asStored, restoreUi, withOperator } from "./uiState.ts";

test("a new launch asks for the operator, knowing who was last, with no sample name", () => {
  const before = { ...withOperator(restoreUi(null, null), "ada"), sampleName: "film 3", view: "sweep" as const };
  const { lasting } = asStored(before);
  const next = restoreUi(lasting, null);
  assert.equal(next.username, null);
  assert.equal(next.lastUsername, "ada");
  assert.equal(next.sampleName, "");
  assert.equal(next.view, "sweep");
});

test("a reload is not a launch: operator and sample stay", () => {
  const before = { ...withOperator(restoreUi(null, null), "ada"), sampleName: "film 3" };
  const { lasting, launch } = asStored(before);
  assert.deepEqual(restoreUi(lasting, launch), before);
});

test("the sample is the operator's: another operator starts without its name", () => {
  const ada = { ...withOperator(restoreUi(null, null), "ada"), sampleName: "film 3" };
  assert.equal(withOperator(ada, "grace").sampleName, "");
  assert.equal(withOperator(ada, "grace").username, "grace");
  // Choosing the same name again is no change.
  assert.equal(withOperator(ada, "ada").sampleName, "film 3");
});

test("what an earlier version stored names the last operator and nothing more", () => {
  const next = restoreUi(JSON.stringify({ username: "ada", sampleName: "film 3", theme: "light" }), null);
  assert.deepEqual([next.username, next.lastUsername, next.sampleName, next.theme], [null, "ada", "", "light"]);
});

test("unreadable storage is a first launch", () => {
  assert.deepEqual(restoreUi("{", "7"), restoreUi(null, null));
});
