import { test } from "node:test";
import assert from "node:assert/strict";
import { getRefused, holdingStart, setRefused } from "./refusedText.ts";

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

test("Start is off until what a run goes by is over, also when it fails", async () => {
  const over: ((refusal?: Error) => void)[] = [];
  const work = () => new Promise<void>((resolve, reject) => over.push((refusal) => (refusal ? reject(refusal) : resolve())));
  const both = [holdingStart("Settings", "being stored", work), holdingStart("Settings", "being stored", work)];
  over[0]!();
  await both[0];
  assert.deepEqual(getRefused("run").map(({ label, reason }) => `${label}: ${reason}`), ["Settings: being stored"]);
  over[1]!(new Error("The disk is full."));
  await assert.rejects(both[1]!, /disk is full/);
  assert.deepEqual(getRefused("run"), []);
});
