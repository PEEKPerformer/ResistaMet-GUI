import { test } from "node:test";
import assert from "node:assert/strict";
import { clock, startOfDay, todaysList } from "./resultsToday.ts";
import type { RunEntry } from "../generated/results.ts";
import { entry, figure } from "./results/entry.fixture.ts";

const run = (id: string, over: Partial<RunEntry> = {}): RunEntry => entry({ id, name: id, sample: id, figure: figure({ value: 100 }), ...over });

test("a run without a number stands in the list and says why", () => {
  const { samples } = todaysList(
    [run("a", { figure: figure({ value: null }), doubts: ["at the limit"] }), run("b", { figure: null }), run("c")],
    "resistance",
    null,
  );
  assert.deepEqual(samples.map((s) => [s.name, s.value, s.note]), [["a", null, "at the limit"], ["b", null, "no result"], ["c", 100, undefined]]);
});

test("the run still going is on the display, not in the list", () => {
  assert.deepEqual(todaysList([run("a", { state: "going" }), run("b")], "resistance", null).samples.map((s) => s.id), ["b"]);
});

test("a spot that has just ended marks its film", () => {
  const film = run("film", { figure: figure({ unit: "Ω/sq" }), spots: [run("1_C.csv"), run("2_C.csv.gz")] });
  // The run names its file from the backend's folder, and before it was packed.
  assert.equal(todaysList([run("9_C.csv"), film], "four_point", "measurement_data/Ana/2_C.csv").current, "film");
  assert.equal(todaysList([film], "four_point", "C:\\data\\Ana\\1_C.csv").current, "film");
  assert.equal(todaysList([film], "four_point", "measurement_data/Ana/3_C.csv").current, undefined);
});

test("a run that came out at another quantity is not on this scale", () => {
  const gauge = run("a", { figure: figure({ name: "Gauge factor", unit: "", quantity: null, value: 2.3 }) });
  assert.deepEqual(todaysList([gauge, run("b")], "resistance", null).samples.map((s) => s.id), ["b"]);
  const named = todaysList([gauge], "resistance", null, "piezo_steps");
  assert.deepEqual([named.unit, named.samples.map((s) => s.value)], ["", [2.3]]);
});

test("a day begins at midnight where the bench is", () => {
  const now = new Date(2026, 11, 27, 14, 7, 30);
  assert.equal(startOfDay(now), new Date(2026, 11, 27, 0, 0, 0).getTime() / 1000);
  assert.equal(clock(now.getTime() / 1000), "14:07");
});
