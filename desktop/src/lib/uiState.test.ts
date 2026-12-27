import { test } from "node:test";
import assert from "node:assert/strict";
import { asStored, nameOn, restoreUi, withListed, withOperator, withResult, withSample, withStart, type UiState, type View } from "./uiState.ts";

test("a new launch asks for the operator, knowing who was last, with no sample name", () => {
  const before = { ...withOperator(restoreUi(null, null), "ada"), sample: "film 3", view: "sweep" as const };
  const { lasting } = asStored(before);
  const next = restoreUi(lasting, null);
  assert.equal(next.username, null);
  assert.equal(next.lastUsername, "ada");
  assert.equal(next.sample, "");
  assert.equal(next.view, "sweep");
});

test("a reload is not a launch: operator and sample stay", () => {
  const before = { ...withOperator(restoreUi(null, null), "ada"), sample: "film 3" };
  const { lasting, launch } = asStored(before);
  assert.deepEqual(restoreUi(lasting, launch), before);
});

test("the sample is the operator's: another operator starts without its name", () => {
  const ada = { ...withOperator(restoreUi(null, null), "ada"), sample: "film 3" };
  assert.equal(withOperator(ada, "grace").sample, "");
  assert.equal(withOperator(ada, "grace").username, "grace");
  // Choosing the same name again is no change.
  assert.equal(withOperator(ada, "ada").sample, "film 3");
});

test("what an earlier version stored names the last operator and nothing more", () => {
  const next = restoreUi(JSON.stringify({ username: "ada", sampleName: "film 3", theme: "light" }), null);
  assert.deepEqual([next.username, next.lastUsername, next.sample, next.theme], [null, "ada", "", "light"]);
});

test("unreadable storage is a first launch", () => {
  assert.deepEqual(restoreUi("{", "7"), restoreUi(null, null));
});

// What the screens offer, by the steps that a person takes.
let runs = 0;
const named = (sample: string): UiState => withSample(withOperator(restoreUi(null, null), "ada"), sample);
const start = (state: UiState, on: View): UiState => withStart(state, `run-${(runs += 1)}`, on, nameOn(state, on));
const end = (state: UiState): UiState => withResult(state, state.started?.runId ?? null, state.sample);
const measure = (state: UiState, ...on: View[]): UiState => on.reduce((now, view) => end(start(now, view)), state);
const offered = (state: UiState): string[] => (["resistance", "sweep", "vdp"] as const).map((view) => nameOn(state, view).replace("film ", ""));
const reloaded = (state: UiState): UiState => {
  const { lasting, launch } = asStored(state);
  return restoreUi(lasting, launch);
};

test("a sample keeps its name until a screen has measured it, and is not offered there again", () => {
  let now = measure(named("film 1"), "resistance");
  assert.deepEqual(offered(now), ["2", "1", "1"]);
  now = measure(now, "sweep");
  assert.deepEqual(offered(now), ["2", "2", "1"]);
  now = measure(now, "vdp");
  assert.deepEqual(offered(now), ["2", "2", "2"]);
  now = measure(now, "resistance");
  assert.deepEqual(offered(now), ["3", "2", "2"]);
  // Two more on one screen: the others go on with the last.
  assert.deepEqual(offered(measure(now, "resistance", "resistance")), ["5", "4", "4"]);
});

test("three films on one screen and then on another leave the fourth for both", () => {
  const first = measure(named("film 1"), "resistance", "resistance", "resistance");
  const then = measure(withSample(first, "film 1"), "sweep", "sweep", "sweep");
  assert.deepEqual(offered(then), ["4", "4", "3"]);
});

test("a run that failed, had no result or was refused leaves every name as it was", () => {
  const one = measure(named("film 1"), "resistance");
  // Refused: film 1 is still the one to be swept.
  assert.deepEqual(offered(one), ["2", "1", "1"]);
  const without = start(one, "resistance");
  assert.deepEqual(offered(without), ["2", "2", "2"]);
  assert.deepEqual(offered(measure(without, "resistance")), ["3", "2", "2"]);
  // Another window's run, and one of an earlier backend with the same id.
  assert.deepEqual(offered(withResult(without, "run-0", "film 2")), ["2", "2", "2"]);
  assert.deepEqual(offered(withResult(without, without.started!.runId, "wafer")), ["2", "2", "2"]);
});

test("a name typed since Start, the same one too, is left alone", () => {
  const going = start(named("film 3"), "resistance");
  for (const typed of ["film 3", "film 9"]) assert.equal(nameOn(withResult(withSample(going, typed), going.started!.runId, "film 3"), "resistance"), typed);
  // Typed before the run's start was answered.
  assert.equal(nameOn(end(withStart(named("film 9"), "run-x", "resistance", "film 3")), "resistance"), "film 9");
});

test("a sample measured again on purpose keeps its name on every screen, and then goes on past what is there", () => {
  const twice = measure(named("film 1"), "resistance", "sweep", "resistance", "sweep");
  const again = withSample(twice, "film 1");
  assert.deepEqual(offered(again), ["1", "1", "1"]);
  assert.deepEqual(offered(measure(again, "resistance")), ["3", "1", "1"]);
});

test("names from before this launch are passed over, however late the list of them, and a typed one is not", () => {
  const typed = named("film 1");
  assert.equal(withListed(typed, ["film 1", "film 2"]), typed);
  const one = measure(typed, "resistance");
  const listed = withListed(one, ["film 1", "film 2"]);
  assert.deepEqual(offered(listed), ["3", "1", "1"]);
  assert.equal(withListed(listed, ["film 1", "film 2"]), listed);
});

test("a reload in the middle of a run, or after it, changes no name", () => {
  const going = reloaded(start(named("film 1"), "resistance"));
  assert.deepEqual(offered(withResult(going, going.started!.runId, null)), ["2", "1", "1"]);
  assert.deepEqual(offered(reloaded(end(going))), ["2", "1", "1"]);
});

test("what one operator has measured is nothing to the next", () => {
  const grace = withSample(withOperator(measure(named("film 1"), "resistance"), "grace"), "film 1");
  assert.deepEqual(offered(grace), ["1", "1", "1"]);
  assert.deepEqual(offered(end(withOperator(start(named("film 1"), "resistance"), "grace"))), ["", "", ""]);
});
