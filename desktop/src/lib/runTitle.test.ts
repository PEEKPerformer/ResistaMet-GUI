import { test } from "node:test";
import assert from "node:assert/strict";
import { runTitle, runView } from "./runTitle.ts";

const standard = { id: "standard_check", title: "Standard check", version: 1 };
const VIEWS = [{ id: "standard_check" }, { id: "resistance" }] as const;

test("a run of a named test goes by the test's name, any other by its mode's", () => {
  assert.equal(runTitle({ mode: "resistance", test: standard }), "Standard check");
  assert.equal(runTitle({ mode: "resistance", test: null }), "Resistance");
});

test("the mark is on the test that runs, or on its mode where the test has no view", () => {
  assert.equal(runView({ mode: "resistance", test: standard }, VIEWS), "standard_check");
  assert.equal(runView({ mode: "resistance", test: null }, VIEWS), "resistance");
  assert.equal(runView({ mode: "resistance", test: { ...standard, id: "saved_1" } }, VIEWS), "resistance");
  assert.equal(runView({ mode: "vdp", test: null }, VIEWS), null);
});
