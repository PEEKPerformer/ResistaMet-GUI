import { test } from "node:test";
import assert from "node:assert/strict";
import { getRefused, setRefused } from "./refusedText.ts";

const entry = (label: string, scope: "run" | "profile" = "run") => ({ scope, label, reason: "Not a number in A" });

test("a field's refusal stands until that field takes it back", () => {
  setRefused("a", entry("Current"));
  setRefused("b", entry("Voltage"));
  assert.deepEqual(getRefused("run").map((r) => r.label), ["Current", "Voltage"]);
  setRefused("a", null);
  assert.deepEqual(getRefused("run").map((r) => r.label), ["Voltage"]);
  setRefused("b", null);
  assert.deepEqual(getRefused("run"), []);
});

test("text refused in the settings dialog is not in the way of a run, nor the other way round", () => {
  setRefused("a", entry("NPLC", "profile"));
  assert.deepEqual(getRefused("run"), []);
  assert.equal(getRefused("profile").length, 1);
  setRefused("a", null);
});
