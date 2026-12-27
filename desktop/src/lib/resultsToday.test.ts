import { test } from "node:test";
import assert from "node:assert/strict";
import { clock, startOfDay, todaysList } from "./resultsToday.ts";
import type { RunEntry, RunFigure } from "../generated/results.ts";

const figure = (over: Partial<RunFigure>): RunFigure => ({
  name: "Resistance", value: 100, u: 0.06, u_is: "", unit: "Ω", quantity: "r", sd: 0.1, n: 10, worked_out: false, ...over,
});

const run = (id: string, over: Partial<RunEntry> = {}): RunEntry => ({
  id, name: id, folder: "Ada", size: 1, modified: 0, sample: id, operator: "Ada", mode: "resistance", test: null,
  started_at: 0, duration_s: 1, state: "finished", end_reason: "completed", error: null, figure: figure({}), doubts: [], spot: null, spots: [], ...over,
});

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
  const film = run("film", { spots: [run("/d/1.csv"), run("/d/2.csv")] });
  assert.equal(todaysList([run("/d/9.csv"), film], "four_point", "/d/2.csv").current, "film");
  assert.equal(todaysList([film], "four_point", "/d/3.csv").current, undefined);
});

test("only values of one unit share the scale", () => {
  const { samples, unit } = todaysList([run("a", { figure: figure({ unit: "", quantity: null, value: 2.3 }) }), run("b")], "resistance", null);
  assert.equal(unit, "");
  assert.deepEqual(samples.map((s) => s.value), [2.3, null]);
});

test("a day begins at midnight where the bench is", () => {
  const now = new Date(2026, 11, 27, 14, 7, 30);
  assert.equal(startOfDay(now), new Date(2026, 11, 27, 0, 0, 0).getTime() / 1000);
  assert.equal(clock(now.getTime() / 1000), "14:07");
});
