import { test } from "node:test";
import assert from "node:assert/strict";
import { sampleScale, type Sample } from "./sampleScale.ts";

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`);

test("equal differences are equal distances, and the ends are round", () => {
  const scale = sampleScale([{ value: 126.31 }, { value: 128.12 }, { value: 129.92 }])!;
  assert.deepEqual(scale.ends, [126, 130]);
  assert.equal(scale.log, false);
  near(scale.place(126), 0);
  near(scale.place(128), 0.5);
  near(scale.place(130), 1);
});

test("every sample is on the scale with its uncertainty", () => {
  const sets: Sample[][] = [
    [{ value: 5, u: 3 }, { value: 6, u: 0.1 }],
    [{ value: -4e-6, u: 1e-6 }, { value: 2e-6 }],
    [{ value: 0 }],
    [{ value: 102.4, u: 0.06 }],
    [{ value: 7 }, { value: 7 }],
  ];
  for (const samples of sets) {
    const { ends } = sampleScale(samples)!;
    for (const { value, u } of samples) {
      assert.ok(ends[0] <= value - (u ?? 0) && value + (u ?? 0) <= ends[1], `${value} is off ${ends}`);
    }
  }
});

test("samples decades apart are placed by their ratio", () => {
  const scale = sampleScale([{ value: 0.8 }, { value: 100 }, { value: 48000 }])!;
  assert.equal(scale.log, true);
  near(scale.place(100) - scale.place(10), scale.place(1000) - scale.place(100));
  assert.ok(scale.place(0.8) > 0 && scale.place(48000) < 1);
});

test("a sample of zero keeps the scale linear", () => {
  const scale = sampleScale([{ value: 0 }, { value: 5 }])!;
  assert.equal(scale.log, false);
  near(scale.place(0), 0);
});

test("an uncertainty down to zero does not leave a log scale", () => {
  const scale = sampleScale([{ value: 1, u: 2 }, { value: 1000 }])!;
  assert.equal(scale.place(-1), 0);
  assert.ok(Number.isFinite(scale.ends[0]));
});

test("no samples, no scale", () => {
  assert.equal(sampleScale([]), null);
});
