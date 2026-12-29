import { test } from "node:test";
import assert from "node:assert/strict";
import { autoRange, clockTime, project, quantityTicks, type Scale, timeTicks, unproject } from "./axis.ts";

const close = (actual: number, expected: number) =>
  assert.ok(Math.abs(actual - expected) <= 1e-9 * Math.max(1, Math.abs(expected)), `${actual} is not ${expected}`);

test("the axis is scaled to the data, not to zero", () => {
  // A 100 ohm trace drifting by 0.2: most of the height must be the drift.
  const { min, max } = autoRange({ min: 100.1, max: 100.3 });
  assert.ok(min > 99.9 && min <= 100.1, `min ${min}`);
  assert.ok(max < 100.5 && max >= 100.3, `max ${max}`);
  for (const data of [{ min: 0, max: 1 }, { min: -3, max: 47 }, { min: 1.2e-6, max: 9.9e-6 }]) {
    const scale = autoRange(data);
    const filled = (data.max - data.min) / (scale.max - scale.min);
    assert.ok(filled > 0.75, `the data fills ${filled} of the axis`);
  }
});

test("zero is kept on the axis when asked for, and ends it", () => {
  assert.equal(autoRange({ min: 100.1, max: 100.3 }, { zero: true }).min, 0);
  assert.equal(autoRange({ min: -3, max: -2 }, { zero: true }).max, 0);
  const both = autoRange({ min: -3, max: 2 }, { zero: true });
  assert.ok(both.min <= -3 && both.max >= 2);
});

test("the axis stays where it is while new data lies inside it", () => {
  const before = autoRange({ min: 1.02, max: 1.31 });
  const after = autoRange({ min: 1.02, max: 1.312 });
  assert.deepEqual(after, before);
});

test("a flat trace, a zero trace and no trace all have an axis", () => {
  for (const data of [{ min: 5, max: 5 }, { min: -5, max: -5 }, { min: 0, max: 0 }, null]) {
    for (const log of [false, true]) {
      if (log && data !== null && data.min <= 0) continue; // magnitudes only
      const { min, max } = autoRange(data, { log });
      assert.ok(Number.isFinite(min) && Number.isFinite(max) && min < max, `${JSON.stringify(data)} -> ${min}, ${max}`);
    }
  }
});

test("rounding in the last digit is not blown up to fill the plot", () => {
  const { min, max } = autoRange({ min: 1, max: 1 + 1e-12 });
  assert.ok(max - min >= 1e-6, `span ${max - min}`);
});

test("a pixel and its value are each other's inverse", () => {
  const linear: Scale = { min: -2, max: 6, log: false };
  const log: Scale = { min: 1e-9, max: 1e-3, log: true };
  for (const [scale, value] of [[linear, 3.7], [linear, -2], [log, 4.2e-6]] as const) {
    close(unproject(project(value, scale, 300, 20), scale, 300, 20) / value, 1);
  }
  close(project(1e-6, log, 0, 100), 50); // three decades of six
});

test("a log axis places the magnitude and has no place for zero", () => {
  const log: Scale = { min: 1e-6, max: 1, log: true };
  assert.equal(project(-1e-3, log, 0, 90), project(1e-3, log, 0, 90));
  assert.ok(Number.isNaN(project(0, log, 0, 90)));
  assert.ok(Number.isNaN(project(NaN, log, 0, 90)));
});

test("linear ticks share one prefix, named once", () => {
  const ticks = quantityTicks({ min: 0, max: 0.02, log: false }, "V", 4);
  assert.deepEqual(ticks, { at: [0, 0.005, 0.01, 0.015, 0.02], labels: ["0", "5", "10", "15", "20"], unit: "mV" });
  assert.equal(quantityTicks({ min: 0, max: 40, log: false }, "Ω/sq", 4).unit, "Ω/sq");
});

test("a flat trace has more than one tick to be read against", () => {
  for (const level of [1, 0.01, 0.1, 5, 37]) {
    const scale = autoRange({ min: level, max: level });
    assert.ok(quantityTicks(scale, "V", 2).at.length >= 2, `${level}: ${quantityTicks(scale, "V", 2).at}`);
  }
});

test("log ticks fall on decades, thinned when there are many", () => {
  assert.deepEqual(quantityTicks({ min: 5e-10, max: 2e-3, log: true }, "A", 8).labels, [
    "1 n", "10 n", "100 n", "1 µ", "10 µ", "100 µ", "1 m",
  ]);
  const many = quantityTicks({ min: 1e-12, max: 1, log: true }, "A", 4).at;
  assert.ok(many.length <= 5 && many.length >= 3, `${many}`);
  const few = quantityTicks({ min: 0.9, max: 110, log: true }, "V", 9).labels;
  assert.deepEqual(few, ["1", "2", "5", "10", "20", "50", "100"]);
  // Under a decade there is no 1-10-100 to show.
  assert.ok(quantityTicks({ min: 2, max: 3, log: true }, "V", 4).at.length >= 3);
});

test("elapsed time is ticked as a clock is read", () => {
  assert.deepEqual(timeTicks({ min: 0, max: 30 }, 6), { at: [0, 5, 10, 15, 20, 25, 30], labels: ["0", "5", "10", "15", "20", "25", "30"], unit: "s" });
  assert.deepEqual(timeTicks({ min: 0, max: 300 }, 5).labels, ["0:00", "1:00", "2:00", "3:00", "4:00", "5:00"]);
  assert.deepEqual(timeTicks({ min: 3600, max: 7200 }, 4), { at: [3600, 4500, 5400, 6300, 7200], labels: ["1:00", "1:15", "1:30", "1:45", "2:00"], unit: "h:min" });
  assert.deepEqual(timeTicks({ min: 0, max: 172800 }, 4).labels, ["0", "12", "24", "36", "48"]);
  // Zoomed in on half a second, an hour into the run.
  assert.deepEqual(timeTicks({ min: 3725, max: 3725.4 }, 2).labels, ["1:02:05.0", "1:02:05.2", "1:02:05.4"]);
});

test("a reading a few milliseconds before the minute is not at sixty seconds", () => {
  assert.deepEqual([59.994, 59.996, 119.997, 3599.996].map(clockTime), ["59.99 s", "1:00.00", "2:00.00", "1:00:00.00"]);
  assert.equal(clockTime(6 * 86400 + 3 * 3600 + 5.5), "147:00:05.50");
});
