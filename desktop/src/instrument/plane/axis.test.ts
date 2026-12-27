import assert from "node:assert/strict";
import { test } from "node:test";
import { atDecades, decadeExponents, decades, LINEAR_I, LINEAR_V, linearTicks } from "./axis.ts";

const near = (actual: number, expected: number, tolerance = 1e-9): void =>
  assert.ok(Math.abs(actual - expected) <= tolerance * Math.max(1, Math.abs(expected)), `${actual} is not ${expected}`);

test("equal steps of voltage are equal distances near zero", () => {
  const step = decades(0.25e-6, LINEAR_V);
  for (const k of [2, 3, 4]) near(decades(k * 0.25e-6, LINEAR_V), k * step);
  assert.equal(decades(0, LINEAR_V), 0);
});

test("a factor of ten is one decade everywhere beyond the linear part", () => {
  for (const amps of [1e-9, 3e-8, 1e-3, 0.3]) near(decades(10 * amps, LINEAR_I) - decades(amps, LINEAR_I), 1);
});

test("the two parts meet without a kink", () => {
  const h = 1e-10;
  const inside = decades(LINEAR_V, LINEAR_V) - decades(LINEAR_V - h, LINEAR_V);
  const outside = decades(LINEAR_V + h, LINEAR_V) - decades(LINEAR_V, LINEAR_V);
  near(inside / outside, 1, 1e-3);
});

test("the axis is the same on both sides of zero and can be read back", () => {
  for (const volts of [1e-9, 0.7e-6, 1e-6, 2e-6, 0.1, 210, 1100]) {
    assert.equal(decades(-volts, LINEAR_V), -decades(volts, LINEAR_V));
    near(atDecades(decades(volts, LINEAR_V), LINEAR_V) / volts, 1);
    near(atDecades(decades(-volts, LINEAR_V), LINEAR_V) / -volts, 1);
  }
});

test("the decades stop at the model's maximum", () => {
  assert.deepEqual(decadeExponents(LINEAR_V, 63), [-5, -4, -3, -2, -1, 0, 1]);
  assert.deepEqual(decadeExponents(LINEAR_V, 210).at(-1), 2);
  assert.deepEqual(decadeExponents(LINEAR_I, 1), [-8, -7, -6, -5, -4, -3, -2, -1, 0]);
});

test("ticks are round, cover the range and include a plain zero", () => {
  assert.deepEqual(
    linearTicks(-1, 1, 10).map((x) => Number(x.toFixed(9))),
    [-1, -0.8, -0.6, -0.4, -0.2, 0, 0.2, 0.4, 0.6, 0.8, 1],
  );
  assert.ok(linearTicks(-1, 1, 10).every((x) => !Object.is(x, -0)));
  assert.deepEqual(linearTicks(0, 0, 5), []);
});
