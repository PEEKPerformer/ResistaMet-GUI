import assert from "node:assert/strict";
import { test } from "node:test";
import { directions, isSymmetric, planWords, pointsOneWay, rangeEdit, sweepPlan, sweepValues, sweptField, type SweepValues } from "./plan.ts";

const volts = (start: number, stop: number, step: number): SweepValues => ({ source: "voltage", start, stop, step, direction: "up" });
const plain = (text: string): string => text.replace(/\u00a0/g, " ");

/** The backend's answer about a sweep; sweep_points counts every leg. */
const answer = (measurement: Record<string, unknown>, points: number, seconds?: number) => ({
  settings: { measurement: { sweep_source: "voltage", ...measurement } },
  derived: { sweep_points: points, ...(seconds === undefined ? {} : { sweep_duration_s: seconds }) },
});

test("points typed in become the step that gives them", () => {
  // 41 points over 2 V are 40 steps.
  assert.deepEqual(rangeEdit(volts(-1, 1, 0.1), { points: 41 }, "points"), { step: 0.05 });
  assert.equal(pointsOneWay(volts(-1, 1, 0.05)), 41);
});

test("a new range keeps what was typed last: the step, or the number of points", () => {
  const now = volts(0, 1, 0.1);
  assert.deepEqual(rangeEdit(now, { stop: 2 }, "step"), { stop: 2 });
  assert.deepEqual(rangeEdit(now, { stop: 2 }, "points"), { stop: 2, step: 0.2 });
});

test("± sets both ends", () => {
  const next = { ...volts(0, 1, 0.1), ...rangeEdit(volts(0, 1, 0.1), { reach: 0.5 }, "step") };
  assert.deepEqual([next.start, next.stop, next.step], [-0.5, 0.5, 0.1]);
  assert.ok(isSymmetric(next));
  assert.ok(!isSymmetric(volts(1, -1, 0.1)), "downwards is not what ± means");
  assert.ok(!isSymmetric(volts(0, 0, 0.1)));
});

test("a range of nothing does not turn points into a step of infinity", () => {
  assert.deepEqual(rangeEdit(volts(1, 1, 0.1), { points: 11 }, "points"), {});
  assert.deepEqual(rangeEdit(volts(0, 1, 0.1), { stop: 0 }, "points"), { stop: 0 });
});

test("a step that does not divide the span is said with the one the instrument will take", () => {
  // Four points over 1 V: 0, 1/3, 2/3 and 1 V.
  const plan = sweepPlan(answer({ sweep_start: 0, sweep_stop: 1, sweep_step: 0.3 }, 4))!;
  assert.equal(plan.points, 4);
  assert.equal(plain(planWords(plan, "voltage")), "333.3 mV steps: 300 mV does not divide the span.");
});

test("a step that divides the span to within rounding is not called uneven", () => {
  // 1 / 0.1 and 3 * 0.1 are not exact to a computer.
  const plan = sweepPlan(answer({ sweep_start: 0.1, sweep_stop: 0.4, sweep_step: 0.1, sweep_direction: "up_down" }, 8, 9.4))!;
  assert.equal(plain(planWords(plan, "voltage")), "100 mV steps, \u2248 9 s.");
});

test("no plan without the backend's count", () => {
  assert.equal(sweepPlan(null), null);
  assert.equal(sweepPlan({ settings: { measurement: {} }, derived: {} }), null);
});

test("the direction is the way the quantity will go, whichever end is called start", () => {
  const up = (values: SweepValues) => directions(values).find(({ label }) => label === "Up")!.value;
  // The backend runs "up" from start to stop and "down" from stop to start.
  assert.equal(up(volts(-1, 1, 0.1)), "up");
  assert.equal(up(volts(1, -1, 0.1)), "down");
});

test("settings read as the strip shows them", () => {
  assert.deepEqual(sweepValues({ sweep_source: "current", sweep_start: 0, sweep_stop: 1e-3, sweep_step: 1e-4, sweep_direction: "up_down" }), {
    source: "current",
    start: 0,
    stop: 1e-3,
    step: 1e-4,
    direction: "up_down",
  });
});

test("in Settings a sweep's fields are in the unit of what is swept", () => {
  const said = (key: string, source: string) => {
    const { label, unit } = sweptField({ key, label: "Limit" }, source);
    return [label, unit];
  };
  assert.deepEqual(said("sweep_compliance", "voltage"), ["Current limit", "A"]);
  assert.deepEqual(said("sweep_compliance", "current"), ["Voltage limit", "V"]);
  assert.deepEqual(said("sweep_stop", "current"), ["Limit", "A"]);
  assert.deepEqual(said("vsource_voltage", "voltage"), ["Limit", undefined]);
});
