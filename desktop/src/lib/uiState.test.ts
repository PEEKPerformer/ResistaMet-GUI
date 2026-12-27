import { test } from "node:test";
import assert from "node:assert/strict";
import { asStored, restoreUi, withNextSample, withOperator, withSample, withStart, withView, type UiState } from "./uiState.ts";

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

const started = (state: UiState) => withStart(state, state.view, state.sampleName);
const named = (sampleName: string, view: UiState["view"] = "resistance"): UiState => ({ ...withOperator(restoreUi(null, null), "ada"), view, sampleName });

test("a measured sample's name counts up on its own screen; every other one still has the sample", () => {
  const next = withNextSample(started(named("film 3")), "film 4");
  assert.equal(next.sampleName, "film 4");
  const sweep = withView(next, "sweep");
  assert.equal(sweep.sampleName, "film 3");
  assert.equal(withView(withView(sweep, "vdp"), "resistance").sampleName, "film 4");
  // Swept as well: it has been counted up on both.
  assert.equal(withNextSample(started(sweep), "film 4").sampleName, "film 4");
  // A reload keeps the two apart.
  const { lasting, launch } = asStored(next);
  assert.equal(withView(restoreUi(lasting, launch), "sweep").sampleName, "film 3");
});

test("the name that is started with, or typed, is the name on every screen", () => {
  const next = withNextSample(started(named("film 3")), "film 4");
  assert.equal(withView(started(next), "sweep").sampleName, "film 4");
  assert.equal(withView(withSample(next, "film 9"), "sweep").sampleName, "film 9");
});

test("a name typed since Start, the same one too, or on another screen, is left alone", () => {
  const measuring = started(named("film 3"));
  const late = withStart(named("film 9"), "resistance", "film 3");
  assert.equal(withNextSample(late, "film 4").sampleName, "film 9");
  for (const state of [withSample(measuring, "film 3"), withView(measuring, "sweep"), named("film 3")]) assert.equal(withNextSample(state, "film 4").sampleName, "film 3");
  assert.equal(withNextSample(withView(withView(measuring, "results"), "resistance"), "film 4").sampleName, "film 4");
});
