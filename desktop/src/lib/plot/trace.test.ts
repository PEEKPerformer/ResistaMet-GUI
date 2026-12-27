import { test } from "node:test";
import assert from "node:assert/strict";
import { extent, flagSpans, measuredRuns, nearestInTime, timeRuns, type TimeSeries } from "./trace.ts";

/** One sample a second, all of them raw unless told otherwise. */
function series(n: number, flags: Record<number, string> = {}, historyRows = 0): TimeSeries {
  return { t: Array.from({ length: n }, (_, i) => i), flags: Array.from({ length: n }, (_, i) => flags[i] ?? "OK"), historyRows };
}

const all = (n: number) => ({ min: 0, max: n - 1 });

test("a missing reading is a gap: no line joins its neighbours", () => {
  const runs = timeRuns(series(5), [1, 2, NaN, 4, 5], all(5), 100);
  assert.deepEqual(runs, [{ x: [0, 1], y: [1, 2] }, { x: [3, 4], y: [4, 5] }]);
});

test("a run that starts with missing readings still has its range", () => {
  const runs = timeRuns(series(4), [NaN, NaN, 7, 9], all(4), 100);
  assert.deepEqual(extent(runs, "y", false), { min: 7, max: 9 });
  assert.equal(extent(timeRuns(series(2), [NaN, NaN], all(2), 100), "y", false), null);
});

test("a reading between two gaps is kept as a point", () => {
  const runs = timeRuns(series(3), [NaN, 6, NaN], all(3), 100);
  assert.deepEqual(runs, [{ x: [1], y: [6] }]);
});

test("one missing sample in a hundred thousand still breaks the line there", () => {
  const n = 100_000;
  const values = Array.from({ length: n }, (_, i) => Math.sin(i / 500));
  assert.equal(timeRuns(series(n), values, all(n), 800).length, 1);
  values[41_234] = NaN;
  const runs = timeRuns(series(n), values, all(n), 800);
  assert.equal(runs.length, 2);
  // The break is within a column of where the sample is missing.
  assert.ok(Math.abs(runs[0]!.x.at(-1)! - 41_234) <= n / 800);
  assert.ok(Math.abs(runs[1]!.x[0]! - 41_234) <= n / 800);
});

test("a one-sample spike and dip survive a view with many samples to a column", () => {
  const n = 100_000;
  const values = new Array<number>(n).fill(5);
  values[60_001] = 80;
  values[60_002] = -30;
  const runs = timeRuns(series(n), values, all(n), 800);
  assert.deepEqual(extent(runs, "y", false), { min: -30, max: 80 });
  const points = runs.reduce((sum, r) => sum + r.x.length, 0);
  assert.ok(points <= 4 * 802, `${points} points for 800 columns`);
  for (const r of runs) for (let i = 1; i < r.x.length; i++) assert.ok(r.x[i]! >= r.x[i - 1]!);
});

test("a gap thinned away to a flag still breaks the line, in the history only", () => {
  const values = [1, 2, 3, 4, 5, 6];
  const flags = { 2: "MISSING", 3: "MISSING" };
  // Raw rows: the flag is about another quantity of the sample; this one is there.
  assert.equal(timeRuns(series(6, flags), values, all(6), 100).length, 1);
  assert.deepEqual(timeRuns(series(6, flags, 4), values, all(6), 100), [
    { x: [0, 1], y: [1, 2] },
    { x: [2], y: [3] },
    { x: [3], y: [4] },
    { x: [4, 5], y: [5, 6] },
  ]);
});

test("a view shows its own samples and one either side", () => {
  const runs = timeRuns(series(100), Array.from({ length: 100 }, (_, i) => i), { min: 10.5, max: 12.5 }, 100);
  assert.deepEqual(runs, [{ x: [10, 11, 12, 13], y: [10, 11, 12, 13] }]);
  // The ones outside do not set the scale.
  assert.deepEqual(extent(runs, "y", false, { min: 10.5, max: 12.5 }), { min: 11, max: 12 });
});

test("zero has no place on a log axis; a negative value keeps its magnitude", () => {
  const runs = timeRuns(series(4), [-10, 0, 1, 5], all(4), 100, true);
  assert.equal(runs.length, 2);
  assert.deepEqual(extent(runs, "y", true), { min: 1, max: 10 });
  // The same with many samples to a column: the dip towards zero is kept.
  const n = 10_000;
  const values: number[] = Array.from({ length: n }, (_, i) => (i % 2 ? 8 : -8));
  values[5_001] = 0.002;
  assert.deepEqual(extent(timeRuns(series(n), values, all(n), 100, true), "y", true), { min: 0.002, max: 8 });
});

const finite = (x: number, y: number) => Number.isFinite(x) && Number.isFinite(y);

test("a curve that folds back is drawn through every point in measured order", () => {
  // Snapback, current driven: the voltage climbs, collapses, climbs again.
  const v = [0, 1, 2, 3, 1.5, 1.2, 1.5, 2];
  const i = [0, 1, 2, 3, 4, 5, 6, 7];
  assert.deepEqual(measuredRuns(v, i, finite), [{ x: v, y: i }]);
});

test("points taken in compliance keep their place though they share a voltage", () => {
  const v = [0, 1, 2, 2, 2, 2];
  const i = [0, 0.1, 0.2, 0.2, 0.21, 0.2];
  assert.deepEqual(measuredRuns(v, i, finite), [{ x: v, y: i }]);
});

test("a point that is not there breaks the curve", () => {
  assert.deepEqual(measuredRuns([0, 1, NaN, 3], [0, 1, 2, 3], finite), [{ x: [0, 1], y: [0, 1] }, { x: [3], y: [3] }]);
});

test("flagged stretches end at the first good sample, and near ones are joined", () => {
  const flags = { 2: "V_COMP", 3: "V_COMP", 6: "OVERFLOW" };
  assert.deepEqual(flagSpans(series(8, flags), all(8), 100), [
    { from: 2, to: 4, flag: "V_COMP" },
    { from: 6, to: 7, flag: "OVERFLOW" },
  ]);
  const chatter = Object.fromEntries(Array.from({ length: 5000 }, (_, k) => [2 * k, "V_COMP"]));
  assert.equal(flagSpans(series(10_000, chatter), all(10_000), 500).length, 1);
});

test("the cursor finds the nearest sample in time", () => {
  assert.equal(nearestInTime([], 3), -1);
  assert.equal(nearestInTime([0, 1, 4], -5), 0);
  assert.equal(nearestInTime([0, 1, 4], 2.4), 1);
  assert.equal(nearestInTime([0, 1, 4], 2.6), 2);
  assert.equal(nearestInTime([0, 1, 4], 99), 2);
});
