// Corners from each model's specifications, "SOURCE/SINK LIMITS": 2400/2401
// SPEC-2400 Rev. K, 2410 Rev. D, 2420 Rev. D, 2425 Rev. C, 2440 Rev. C. The
// user's manual draws the same steps in figures 6-8 and 6-11.

import assert from "node:assert/strict";
import { test } from "node:test";
import {
  currentAt,
  envelopeOf,
  exitPoint,
  outline,
  voltageAt,
  type Envelope,
  type InstrumentLimits,
} from "./envelope.ts";

const limits = (model: string, v: number, i: number, w: number, corners?: [number, number][]): InstrumentLimits => ({
  model,
  max_source_v: v,
  max_source_i: i,
  max_power_w: w,
  source_limits: corners,
});
const of = (value: InstrumentLimits): Envelope => {
  const envelope = envelopeOf(value);
  assert.ok(envelope);
  return envelope;
};
const M2400 = of(
  limits("2400", 210, 1.05, 22, [
    [21, 1.05],
    [210, 0.105],
  ]),
);
const M2410 = of(
  limits("2410", 1100, 1.05, 22, [
    [21, 1.05],
    [1100, 0.021],
  ]),
);
const M2420 = of(
  limits("2420", 63, 3.15, 66, [
    [21, 3.15],
    [63, 1.05],
  ]),
);

const near = (actual: number, expected: number): void =>
  assert.ok(Math.abs(actual - expected) <= 1e-9 * Math.abs(expected), `${actual} is not ${expected}`);

test("the outline of a 2400 is the two steps of the manual's figure 6-8", () => {
  assert.deepEqual(outline(M2400), [
    { v: 0, i: 1.05 },
    { v: 21, i: 1.05 },
    { v: 21, i: 0.105 },
    { v: 210, i: 0.105 },
    { v: 210, i: 0 },
  ]);
});

test("a 2401 has one corner", () => {
  assert.deepEqual(outline(of(limits("2401", 21, 1.05, 22, [[21, 1.05]]))), [
    { v: 0, i: 1.05 },
    { v: 21, i: 1.05 },
    { v: 21, i: 0 },
  ]);
});

test("the most a model gives at a level is its step there", () => {
  assert.equal(currentAt(M2400, 21), 1.05);
  assert.equal(currentAt(M2400, -21.1), 0.105);
  assert.equal(currentAt(M2400, 211), 0);
  assert.equal(voltageAt(M2410, 0.021), 1100);
  assert.equal(voltageAt(M2410, 0.05), 21);
  assert.equal(voltageAt(M2420, -2), 21);
  assert.equal(voltageAt(M2420, 3.2), 0);
});

// By hand: V = I x R against each corner, the larger box wins.
const EXITS: [string, Envelope, number, number, number, "top" | "side"][] = [
  ["2400, 10 ohm: 1.05 A drives 10.5 V", M2400, 10, 10.5, 1.05, "top"],
  ["2400, 50 ohm: 21 V drives 420 mA", M2400, 50, 21, 0.42, "side"],
  ["2400, 1 kohm: 105 mA drives 105 V", M2400, 1e3, 105, 0.105, "top"],
  ["2400, 1 Mohm: 210 V drives 210 uA", M2400, 1e6, 210, 210e-6, "side"],
  ["2410, 100 ohm: 21 V drives 210 mA, inside 22 W but on the step", M2410, 100, 21, 0.21, "side"],
  ["2410, 1 Gohm: 1100 V drives 1.1 uA", M2410, 1e9, 1100, 1.1e-6, "side"],
  ["2420, 10 mohm: 3.15 A drives 31.5 mV", M2420, 0.01, 0.0315, 3.15, "top"],
  ["2420, 30 ohm: 1.05 A drives 31.5 V", M2420, 30, 31.5, 1.05, "top"],
];
for (const [name, envelope, ohms, v, i, edge] of EXITS) {
  test(`load line of a ${name}`, () => {
    const exit = exitPoint(envelope, ohms);
    near(exit.v, v);
    near(exit.i, i);
    assert.equal(exit.edge, edge);
  });
}

test("the resistance scale runs from the current axis to the voltage axis", () => {
  assert.deepEqual(exitPoint(M2400, 0), { v: 0, i: 1.05, edge: "top" });
  assert.deepEqual(exitPoint(M2400, Infinity), { v: 210, i: 0, edge: "side" });
});

test("without corners the power joins the two maxima", () => {
  const bound = of(limits("2420", 63, 3.15, 66));
  near(currentAt(bound, 33), 2);
  near(voltageAt(bound, 2), 33);
  assert.equal(currentAt(bound, 5), 3.15);
  assert.equal(currentAt(bound, 64), 0);
  // 10 ohm at 66 W: V = sqrt(660).
  near(exitPoint(bound, 10).v, Math.sqrt(660));
  assert.equal(outline(bound).length, 4);
});

test("corners arrive in any order, and one inside another adds nothing", () => {
  const messy = of(
    limits("2400", 210, 1.05, 22, [
      [210, 0.105],
      [21, 1.05],
      [20, 1],
      [0, 3],
      [21, 0.5],
    ]),
  );
  assert.deepEqual(messy.corners, M2400.corners);
});

test("an unknown model has no outline", () => {
  assert.equal(envelopeOf(null), null);
  assert.equal(envelopeOf({ model: null, max_source_v: null, max_source_i: null, max_power_w: null }), null);
  assert.equal(envelopeOf({ model: "2400", max_source_v: 0, max_source_i: 1, max_power_w: 22 }), null);
});
