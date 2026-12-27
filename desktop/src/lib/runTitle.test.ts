import { test } from "node:test";
import assert from "node:assert/strict";
import { runTitle, runView } from "./runTitle.ts";

const standard = { id: "standard_check", title: "Standard check", version: 1 };

test("a run of a named test goes by the test's name, any other by its mode's", () => {
  assert.equal(runTitle({ mode: "resistance", test: standard }), "Standard check");
  assert.equal(runTitle({ mode: "resistance", test: null }), "Resistance");
});

test("a test's run is on the test's screen, also when the test is called as its mode is", () => {
  assert.equal(runView({ mode: "resistance", test: { ...standard, id: "resistance" } }), "test:resistance");
  assert.equal(runView({ mode: "resistance", test: null }), "resistance");
  assert.equal(runView({ mode: null, test: null }), null);
});
